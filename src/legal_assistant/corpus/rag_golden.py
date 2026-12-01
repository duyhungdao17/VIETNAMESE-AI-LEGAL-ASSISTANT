"""Source-bound QA drafts and explicit human promotion for RAG evaluation."""
from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime, timezone
from hashlib import sha256
from html import escape
from pathlib import Path
from typing import Literal

from bs4 import BeautifulSoup
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .audit import _safe_path
from .evaluation import GoldCase, GoldEvidence
from .experiment import _load_pilot
from .normalize import NormalizedDocument
from .review import _safe_link
from .review_audit import audit_review, _intersection
from .verified import _digest, _fingerprint


class RAGEvidence(GoldEvidence):
    evidence_id: str
    source_url: str
    source_text_sha256: str
    quote: str = Field(min_length=1)


class ExpectedClaim(BaseModel):
    text: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)


class RagQACase(BaseModel):
    model_config = ConfigDict(extra='forbid')
    case_id: str
    query: str = Field(min_length=1)
    answerable: bool
    reference_answer: str = Field(min_length=1)
    expected_claims: list[ExpectedClaim]
    evidence: list[RAGEvidence]
    expected_behavior: Literal['answer','abstain','clarify']
    question_type: Literal['lookup','paraphrase','multi_evidence','unanswerable']
    family_id: str
    as_of_date: date | None = None
    corpus_scope: list[str] = Field(min_length=1)
    split: Literal['regression'] = 'regression'
    review_status: Literal['pending','accepted'] = 'pending'
    reviewer: str | None = None
    rationale: str

    @model_validator(mode='after')
    def contract(self) -> 'RagQACase':
        if not self.query.strip() or not self.reference_answer.strip():
            raise ValueError('empty query or reference answer')
        if self.answerable != (self.expected_behavior=='answer'):
            raise ValueError('answerability and expected behavior disagree')
        if self.answerable and (not self.evidence or not self.expected_claims):
            raise ValueError('answerable QA needs evidence and expected claims')
        if not self.answerable and (self.evidence or self.expected_claims):
            raise ValueError('unanswerable QA has no positive retrieval labels')
        ids={e.evidence_id for e in self.evidence}
        if len(ids)!=len(self.evidence):
            raise ValueError('duplicate evidence ID')
        used={eid for c in self.expected_claims for eid in c.evidence_ids}
        if used!=ids or any(not c.text.strip() for c in self.expected_claims):
            raise ValueError('claims must reference exactly the supplied evidence')
        if any(e.document_id not in self.corpus_scope for e in self.evidence):
            raise ValueError('evidence outside corpus scope')
        accepted=self.review_status=='accepted'
        if accepted and not (self.reviewer or '').strip():
            raise ValueError('accepted QA requires a reviewer')
        if any(e.human_reviewed != accepted for e in self.evidence):
            raise ValueError('evidence review status disagrees with QA review')
        return self


_REVIEW_FIELDS=['case_id','case_sha256','query','reference_answer','expected_behavior','decision','reviewer','notes']


def _write(path: Path, value: object) -> None:
    with path.open('x',encoding='utf8') as f:
        json.dump(value,f,ensure_ascii=False,indent=2)


def _evidence(doc: NormalizedDocument, anchor: GoldEvidence) -> RAGEvidence:
    if not 0<=anchor.start<anchor.end<=len(doc.source_text):
        raise ValueError('evidence source offset outside document')
    units=[u for u in doc.units if u.start<anchor.end and u.end>anchor.start]
    if not units or anchor.start<units[0].start or anchor.end>units[-1].end or any(
        not u.citation_verified or u.scope_kind!='body' or any(getattr(u,k)!=getattr(anchor,k)
        for k in ('article','clause','point')) for u in units):
        raise ValueError('evidence legal path is not supported by frozen source units')
    return RAGEvidence(**anchor.model_dump(exclude={'source_hash','human_reviewed'}),
        human_reviewed=False,source_hash=doc.source_hash,source_url=doc.source_url,
        source_text_sha256=sha256(doc.source_text.encode()).hexdigest(),
        evidence_id='ev-'+_fingerprint([doc.document_id,doc.source_hash,anchor.start,anchor.end])[:20],
        quote=doc.source_text[anchor.start:anchor.end])


def _raw_sources(index: dict, documents: list[NormalizedDocument]) -> tuple[list[dict],dict[str,str]]:
    refs={r['source_id']:r for r in index['records']}
    selected=[];visible={}
    for doc in documents:
        ref=refs[doc.document_id];payloads={}
        if ref['record']['canonical_url']!=doc.source_url:
            raise ValueError('raw source identity mismatch')
        for kind in ('document_html','document_json'):
            matches=[a for a in ref['record']['artifacts'] if a['kind']==kind]
            if len(matches)!=1:
                raise ValueError('raw source artifact missing or duplicated')
            a=matches[0];path=_safe_path(Path(ref['root']),a['relative_path'])
            if path is None or not path.is_file() or _digest(path)!=a['sha256']:
                raise ValueError('raw source hash mismatch')
            payloads[kind]=path.read_bytes()
        html=payloads['document_html'].decode('utf8')
        data=json.loads(payloads['document_json'])['data']
        if (sha256(payloads['document_html']).hexdigest()!=doc.source_hash or
            data['documentContent']['content']!=html or str(data['id'])!=doc.document_id.partition(':')[2]):
            raise ValueError('raw source JSON/HTML identity mismatch')
        selected.append(ref)
        visible[doc.document_id]=''.join(BeautifulSoup(html,'lxml').get_text(' ',strip=True).split())
    return selected,visible


def _page(cases: list[RagQACase]) -> str:
    cards=[]
    for c in cases:
        sources=''.join(f'<details open><summary>Bằng chứng {i+1}: Điều {escape(e.article or "?")}'
            f' / khoản {escape(e.clause or "—")} / điểm {escape(e.point or "—")}</summary>'
            f'<p>{_safe_link(e.source_url)}</p><blockquote>{escape(e.quote)}</blockquote>'
            f'<small>{escape(e.document_id)} · vị trí {e.start}:{e.end} · {escape(e.evidence_id)}</small></details>'
            for i,e in enumerate(c.evidence))
        claims=''.join(f'<li>{escape(claim.text)} <small>({escape(", ".join(claim.evidence_ids))})</small></li>' for claim in c.expected_claims)
        cards.append(f'<section id="{escape(c.case_id,quote=True)}"><h2>{escape(c.case_id)} — {escape(c.query)}</h2>'
            f'<p>Loại: {escape(c.question_type)} · Hành vi mong đợi: {escape(c.expected_behavior)}</p>'
            f'<h3>Đáp án tham chiếu chờ duyệt</h3><p>{escape(c.reference_answer)}</p>'
            f'<h3>Các ý cần có</h3><ul>{claims}</ul>{sources}'
            f'<p>Lý do chọn mẫu: {escape(c.rationale)}</p></section>')
    return '<!doctype html><html lang="vi"><meta charset="utf-8"><title>Duyệt bộ câu hỏi RAG</title><style>'\
        'body{max-width:1000px;margin:32px auto;padding:0 20px;font:17px/1.6 system-ui;color:#17202a}'\
        'section{border-top:2px solid #dde3e8;margin-top:36px;padding-top:14px}'\
        'blockquote{white-space:pre-wrap;border-left:4px solid #3498db;padding-left:16px}small{overflow-wrap:anywhere}'\
        '</style><h1>Bộ câu hỏi RAG chờ người duyệt</h1><p>Đây là bản nháp do agent soạn từ nguồn. Nhãn duyệt chunk không tự phê duyệt câu hỏi, đáp án hoặc bằng chứng. Chỉ đánh giá theo các bản văn nguồn được lưu; không khẳng định pháp luật hiện hành.</p>'\
        '<p>Trong review.csv, điền decision=accept/reject/needs_fix, reviewer và notes. Accept xác nhận cả câu hỏi, đáp án, đủ điều kiện/ngoại lệ, bằng chứng và hành vi khi thiếu nguồn. Không sửa các cột định danh hoặc nội dung; ghi đề xuất sửa trong notes để tạo phiên bản mới.</p>'+''.join(cards)+'</html>'


def build_rag_golden(pilot: Path, seed_file: Path, output: Path) -> dict:
    if output.exists():
        raise FileExistsError(output)
    manifest,documents,_=_load_pilot(pilot)
    if not documents or not all(d.normalization_coverage_complete for d in documents):
        raise ValueError('RAG draft requires nonempty source snapshots passing retention')
    docs={d.document_id:d for d in documents}
    audit=audit_review(pilot,pilot/'review.csv')
    if any(not e.startswith('CSV row ') for e in audit['errors']):
        raise ValueError('source review artifact integrity failed')
    accepted={d['document_id']:d['intervals']['accept'] for d in audit['documents']}
    index=json.loads((pilot/'verified-index.json').read_text(encoding='utf8'))
    refs,visible=_raw_sources(index,documents)
    seed_bytes=seed_file.read_bytes();seed=json.loads(seed_bytes)
    if seed.get('schema_version')!='rag-qa-seed-v1' or not seed.get('cases'):
        raise ValueError('invalid or empty QA seed')
    cases=[]
    for row in seed['cases']:
        evidence=[]
        for raw in row['anchors']:
            a=GoldEvidence.model_validate(raw)
            if a.document_id not in docs:
                raise ValueError('evidence document outside snapshot')
            e=_evidence(docs[a.document_id],a)
            if (_intersection([[e.start,e.end]],accepted[e.document_id])!=e.end-e.start or
                ''.join(e.quote.split()) not in visible[e.document_id]):
                raise ValueError('evidence not in source-bound accepted content or raw text')
            evidence.append(e)
        claims=[]
        for claim in row['claims']:
            indexes=claim['anchor_indexes']
            if not indexes or any(not isinstance(i,int) or isinstance(i,bool) or not 0<=i<len(evidence) for i in indexes):
                raise ValueError('claim evidence index invalid')
            claims.append(ExpectedClaim(text=claim['text'],evidence_ids=[evidence[i].evidence_id for i in indexes]))
        cases.append(RagQACase(**{k:row[k] for k in ('case_id','query','reference_answer','expected_behavior','answerable',
            'question_type','family_id','as_of_date','rationale')},evidence=evidence,expected_claims=claims,corpus_scope=list(docs)))
    if len({c.case_id for c in cases})!=len(cases):
        raise ValueError('duplicate QA case ID')
    output.mkdir(parents=True)
    (output/'cases.jsonl').write_text(''.join(c.model_dump_json()+'\n' for c in cases),encoding='utf8')
    (output/'source-documents.jsonl').write_text(''.join(d.model_dump_json()+'\n' for d in documents),encoding='utf8')
    (output/'seed.json').write_bytes(seed_bytes)
    _write(output/'source-references.json',refs)
    _write(output/'case.schema.json',RagQACase.model_json_schema())
    (output/'review.html').write_text(_page(cases),encoding='utf8')
    with (output/'review.csv').open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=_REVIEW_FIELDS);writer.writeheader()
        for c in cases:
            writer.writerow(dict(case_id=c.case_id,case_sha256=_fingerprint(c.model_dump(mode='json')),query=c.query,
                reference_answer=c.reference_answer,expected_behavior=c.expected_behavior,decision='pending',reviewer='',notes=''))
    result=dict(schema_version='rag-qa-dataset-v1',dataset_version=output.name,status='pending_human_qa_review',
        created_at=datetime.now(timezone.utc).isoformat(),split='regression',evaluation_only=True,
        annotation_origin='agent_source_audited_draft',case_count=len(cases),
        answerable_count=sum(c.answerable for c in cases),unanswerable_count=sum(not c.answerable for c in cases),
        document_ids=list(docs),document_count=len(docs),source_pilot=str(pilot),
        source_pilot_manifest_sha256=_digest(pilot/'pilot_manifest.json'),source_parser_sha256=manifest.get('parser_sha256'),
        source_review_sha256=audit['csv_sha256'],source_review_all_bindings_valid=audit['valid'],
        source_review_errors=audit['errors'],source_review_decisions=audit['totals']['decisions'],
        evidence_policy='Only exact raw-source-visible spans in accepted CSV rows with unchanged bindings. No chunk IDs in evidence. All evidence items are required, not alternatives.',
        scope_policy='Questions and negative labels are restricted to these three snapshots (or the manifest document_ids for another run), not the entire legal corpus. No current-law applicability claim.',
        review_policy='All cases pending; chunk acceptance never promotes QA. Human accept checks query, answer, conditions/exceptions, evidence sufficiency and expected behavior. Do not use evaluation labels for training/prompt tuning.',
        automation_checks=['schema','raw JSON/HTML hashes and identity','source offsets and exact quote','frozen body path','source-bound accepted spans','claim-to-evidence links'],
        semantic_answer_entailment_human_verified=False,initial_review_sha256=_digest(output/'review.csv'),
        output_sha256={p.name:_digest(p) for p in output.iterdir() if p.name!='review.csv'})
    _write(output/'manifest.json',result)
    return result


def finalize_rag_golden(draft: Path, review_csv: Path, output: Path) -> dict:
    if output.exists():
        raise FileExistsError(output)
    manifest=json.loads((draft/'manifest.json').read_text(encoding='utf8'))
    required={'cases.jsonl','source-documents.jsonl','source-references.json','seed.json','case.schema.json','review.html'}
    if set(manifest.get('output_sha256',{}))!=required:
        raise ValueError('draft artifact hash bindings incomplete')
    for name,digest in manifest['output_sha256'].items():
        path=_safe_path(draft,name)
        if path is None or not path.is_file() or _digest(path)!=digest:
            raise ValueError('draft artifact hash changed')
    cases=[RagQACase.model_validate_json(l) for l in (draft/'cases.jsonl').read_text(encoding='utf8').splitlines() if l.strip()]
    if not cases or len(cases)!=manifest['case_count'] or len({c.case_id for c in cases})!=len(cases):
        raise ValueError('draft case identity or count changed')
    raw=review_csv.read_bytes();reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig'),newline=''))
    if reader.fieldnames!=_REVIEW_FIELDS:
        raise ValueError('review CSV columns changed')
    rows=list(reader);by_id={r['case_id']:r for r in rows}
    if len(by_id)!=len(rows) or set(by_id)!={c.case_id for c in cases}:
        raise ValueError('review CSV IDs missing, unknown or duplicated')
    for c in cases:
        r=by_id[c.case_id]
        if (r['case_sha256']!=_fingerprint(c.model_dump(mode='json')) or any(r[k]!=getattr(c,k)
            for k in ('query','reference_answer','expected_behavior')) or None in r or any(v is None for v in r.values())):
            raise ValueError('reviewed case content changed; create and validate a new draft version')
        if r['decision']!='accept' or not r['reviewer'].strip():
            raise ValueError('QA review incomplete or rejected; resolve notes in a new draft, do not silently drop cases')
    accepted=[RagQACase.model_validate({**c.model_dump(), 'review_status':'accepted','reviewer':by_id[c.case_id]['reviewer'],
        'evidence':[{**e.model_dump(),'human_reviewed':True} for e in c.evidence]}) for c in cases]
    output.mkdir(parents=True)
    (output/'golden.jsonl').write_text(''.join(c.model_dump_json()+'\n' for c in accepted),encoding='utf8')
    # Legacy retrieval evaluator uses dev/test; this is explicitly a regression/dev adapter.
    (output/'retrieval-gold.jsonl').write_text(''.join(GoldCase(query=c.query,split='dev',answerable=c.answerable,
        evidence=c.evidence).model_dump_json()+'\n' for c in accepted),encoding='utf8')
    (output/'review.csv').write_bytes(raw)
    for name in ('source-documents.jsonl','source-references.json','case.schema.json','seed.json'):
        (output/name).write_bytes((draft/name).read_bytes())
    result={**{k:v for k,v in manifest.items() if k not in ('output_sha256','initial_review_sha256')},
        'dataset_version':output.name,'status':'human_reviewed','annotation_origin':'agent_authored_human_reviewed',
        'semantic_answer_entailment_human_verified':True,'parent_draft_manifest_sha256':_digest(draft/'manifest.json'),
        'qa_review_sha256':sha256(raw).hexdigest(),'approved_at':datetime.now(timezone.utc).isoformat(),
        'output_sha256':{p.name:_digest(p) for p in output.iterdir()}}
    _write(output/'manifest.json',result)
    return result
