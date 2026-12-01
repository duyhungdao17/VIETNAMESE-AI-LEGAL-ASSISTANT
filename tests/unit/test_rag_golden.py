import csv
import json
from hashlib import sha256

import pytest

from legal_assistant.corpus.rag_golden import build_rag_golden, finalize_rag_golden, RagQACase
from legal_assistant.corpus.normalize import NormalizedDocument, LegalUnit
from legal_assistant.corpus.chunking import LegalChunk
from legal_assistant.corpus.review import review_config_sha256


@pytest.fixture
def inputs(tmp_path):
    pilot=tmp_path/'pilot';pilot.mkdir()
    raw=tmp_path/'raw';raw.mkdir()
    html='<p>Điều 1. Quy định</p><p>1. Tuổi là 60.</p>'
    digest=sha256(html.encode()).hexdigest()
    (raw/'source.html').write_text(html,encoding='utf8')
    (raw/'source.json').write_text(json.dumps({'data':{'id':'1','documentContent':{'content':html}}}),encoding='utf8')
    doc=NormalizedDocument(document_id='vbpl:1',source_url='https://vbpl.vn/van-ban/chi-tiet/1',source_hash=digest,
        source_text='1. Tuổi là 60.',normalization_coverage_complete=True,
        units=[LegalUnit(kind='clause',text='1. Tuổi là 60.',start=0,end=14,article='1',clause='1',citation_verified=True)])
    # Unicode offsets count Python characters, including spaces and punctuation.
    doc.units[0].end=len(doc.source_text)
    chunk=LegalChunk(chunk_id='old-id',document_id=doc.document_id,source_url=doc.source_url,source_hash=digest,
        source_start=0,source_end=len(doc.source_text),content=doc.source_text,embed_text=doc.source_text,
        article='1',clause='1',citation_verified=True)
    for name,rows in [('documents.jsonl',[doc]),('chunks.jsonl',[chunk]),('discovery_chunks.jsonl',[])]:
        (pilot/name).write_text(''.join(r.model_dump_json()+'\n' for r in rows),encoding='utf8')
    ref=dict(source_id='vbpl:1',root=str(raw),record=dict(canonical_url=doc.source_url,artifacts=[
        dict(kind='document_html',relative_path='source.html',sha256=digest),
        dict(kind='document_json',relative_path='source.json',sha256=sha256((raw/'source.json').read_bytes()).hexdigest())]))
    (pilot/'verified-index.json').write_text(json.dumps({'records':[ref]}),encoding='utf8')
    manifest=dict(document_ids=['vbpl:1'],parser_sha256='parser',max_chars=1800,
        output_sha256={name:sha256((pilot/name).read_bytes()).hexdigest() for name in ['documents.jsonl','chunks.jsonl','discovery_chunks.jsonl','verified-index.json']})
    (pilot/'pilot_manifest.json').write_text(json.dumps(manifest),encoding='utf8')
    fields=['chunk_id','document_id','source_hash','source_start','source_end','article','clause','point','citation_verified','review_config_sha256','decision','reviewer','notes']
    row={k:str(getattr(chunk,k)) if getattr(chunk,k) is not None else '' for k in fields[:9]}
    row.update(review_config_sha256=review_config_sha256(manifest),decision='accept',reviewer='Hung',notes='')
    with (pilot/'review.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerow(row)
    case=dict(case_id='RAG-001',query='Theo bản nguồn, tuổi là bao nhiêu?',reference_answer='Tuổi là 60.',
        expected_behavior='answer',answerable=True,question_type='lookup',family_id='age',as_of_date=None,
        anchors=[dict(document_id='vbpl:1',start=0,end=len(doc.source_text),article='1',clause='1',point=None)],
        claims=[dict(text='Tuổi là 60.',anchor_indexes=[0])],rationale='Explicit source statement.')
    seed=tmp_path/'seed.json';seed.write_text(json.dumps({'schema_version':'rag-qa-seed-v1','cases':[case]}),encoding='utf8')
    return pilot,seed,tmp_path/'draft'


def test_build_binds_exact_evidence_without_inheriting_chunk_review(inputs):
    pilot,seed,out=inputs
    manifest=build_rag_golden(pilot,seed,out)
    cases=[RagQACase.model_validate_json(l) for l in (out/'cases.jsonl').read_text(encoding='utf8').splitlines()]
    c=cases[0]
    assert manifest['case_count']==1 and manifest['status']=='pending_human_qa_review'
    assert c.review_status=='pending' and c.reviewer is None
    assert c.evidence[0].quote=='1. Tuổi là 60.' and not c.evidence[0].human_reviewed
    assert c.expected_claims[0].evidence_ids==[c.evidence[0].evidence_id]
    assert (out/'review.html').is_file() and (out/'review.csv').read_bytes().startswith(b'\xef\xbb\xbf')
    assert 'chunk_id' not in c.evidence[0].model_dump()


@pytest.mark.parametrize('mutation',['path','offset','claim_index','empty_answer','false_positive'])
def test_build_rejects_bad_source_or_case_contract(inputs,mutation):
    pilot,seed,out=inputs
    data=json.loads(seed.read_text(encoding='utf8'));c=data['cases'][0]
    if mutation=='path':c['anchors'][0]['point']='d'
    elif mutation=='offset':c['anchors'][0]['end']=999
    elif mutation=='claim_index':c['claims'][0]['anchor_indexes']=[3]
    elif mutation=='empty_answer':c['reference_answer']=''
    else:c['answerable']=False
    seed.write_text(json.dumps(data),encoding='utf8')
    with pytest.raises(ValueError):build_rag_golden(pilot,seed,out)
    assert not out.exists()


def test_raw_source_tampering_is_not_accepted(inputs):
    pilot,seed,out=inputs
    index=json.loads((pilot/'verified-index.json').read_text())
    from pathlib import Path
    (Path(index['records'][0]['root'])/'source.html').write_text('changed',encoding='utf8')
    with pytest.raises(ValueError,match='raw source'):build_rag_golden(pilot,seed,out)


def test_finalize_requires_explicit_qa_review_and_preserves_source(inputs,tmp_path):
    pilot,seed,out=inputs
    build_rag_golden(pilot,seed,out)
    approved=tmp_path/'approved'
    with pytest.raises(ValueError,match='review'):finalize_rag_golden(out,out/'review.csv',approved)
    with (out/'review.csv').open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f);fields=reader.fieldnames;rows=list(reader)
    rows[0].update(decision='accept',reviewer='Hung')
    with (out/'review.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    manifest=finalize_rag_golden(out,out/'review.csv',approved)
    c=RagQACase.model_validate_json((approved/'golden.jsonl').read_text(encoding='utf8').strip())
    assert manifest['status']=='human_reviewed' and c.review_status=='accepted'
    assert c.evidence[0].human_reviewed and c.reviewer=='Hung'
    assert (approved/'retrieval-gold.jsonl').is_file()


def test_finalize_rejects_changed_question_or_frozen_artifact(inputs,tmp_path):
    pilot,seed,out=inputs
    build_rag_golden(pilot,seed,out)
    with (out/'review.csv').open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f);fields=reader.fieldnames;rows=list(reader)
    rows[0].update(query='Different question',decision='accept',reviewer='Hung')
    with (out/'review.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    with pytest.raises(ValueError,match='changed'):finalize_rag_golden(out,out/'review.csv',tmp_path/'approved')
    (out/'cases.jsonl').write_text('',encoding='utf8')
    with pytest.raises(ValueError,match='hash'):finalize_rag_golden(out,out/'review.csv',tmp_path/'approved2')


def test_rag_dataset_cli_builds_draft_without_claiming_human_review(inputs,capsys):
    from legal_assistant.cli import main
    pilot,seed,out=inputs
    assert main(['build-rag-golden','--pilot-dir',str(pilot),'--seed-file',str(seed),'--output',str(out)])==0
    assert 'pending_human_qa_review' in capsys.readouterr().out


def test_finalize_rejects_missing_required_hash_binding(inputs,tmp_path):
    pilot,seed,out=inputs
    build_rag_golden(pilot,seed,out)
    path=out/'manifest.json';manifest=json.loads(path.read_text(encoding='utf8'))
    del manifest['output_sha256']['cases.jsonl']
    path.write_text(json.dumps(manifest),encoding='utf8')
    with pytest.raises(ValueError,match='hash'):finalize_rag_golden(out,out/'review.csv',tmp_path/'approved')
