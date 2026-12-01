"""Before/after development experiment on immutable pilot artifacts."""
from __future__ import annotations

import csv
import io
import json
import math
import platform
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter

from .audit import _safe_path
from .chunking import LegalChunk, chunk_document, validate_chunk_coverage
from .evaluation import BM25Index, GoldEvidence, _budget_context, _covered, _exact_citation, _ndcg_from_ranks, _token_positions
from .normalize import NormalizedDocument
from .pilot import PARSER_VERSION
from .review import write_review_bundle
from .structural_metrics import measure_structure
from .verified import _digest, load_verified_document, parser_fingerprint


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write(path: Path, value: object) -> None:
    with path.open('x', encoding='utf-8') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)


def _load_pilot(root: Path) -> tuple[dict, list[NormalizedDocument], dict[str, list[LegalChunk]]]:
    manifest = json.loads((root/'pilot_manifest.json').read_text(encoding='utf-8'))
    required = {'documents.jsonl','chunks.jsonl','discovery_chunks.jsonl','verified-index.json'}
    hashes = manifest.get('output_sha256', {})
    if not required <= hashes.keys():
        raise ValueError('baseline output hashes are incomplete')
    for name in required:
        if _digest(root/name) != hashes[name]:
            raise ValueError(f'baseline output hash mismatch: {name}')
    docs = [NormalizedDocument.model_validate_json(l) for l in (root/'documents.jsonl').open(encoding='utf-8') if l.strip()]
    if [d.document_id for d in docs] != manifest['document_ids']:
        raise ValueError('baseline document order/identity mismatch')
    chunks: dict[str,list[LegalChunk]] = {d.document_id:[] for d in docs}
    for name in ('chunks.jsonl','discovery_chunks.jsonl'):
        for line in (root/name).open(encoding='utf-8'):
            if line.strip():
                chunk = LegalChunk.model_validate_json(line)
                if chunk.document_id not in chunks:
                    raise ValueError('unknown baseline chunk document')
                chunks[chunk.document_id].append(chunk)
    for doc in docs:
        validate_chunk_coverage(doc,chunks[doc.document_id])
    return manifest,docs,chunks


def _retrieval(docs: list[NormalizedDocument], chunks: dict[str,list[LegalChunk]], reference: dict) -> dict:
    """Controlled BM25 comparison; agent-authored evidence is never promoted to human gold."""
    documents = {d.document_id:d for d in docs}
    index_chunks = [c for group in chunks.values() for c in group if c.citation_verified]
    index = BM25Index(index_chunks)
    rows = []; latencies = []
    for case in reference.get('queries', []):
        document_id = case['document_id']
        if document_id not in documents or not isinstance(case['query'],str) or not case['query'].strip():
            raise ValueError('invalid development query')
        evidence = [GoldEvidence(document_id=document_id,**e) for e in case['evidence']]
        if not evidence or any(e.end > len(documents[document_id].source_text) for e in evidence):
            raise ValueError('invalid development evidence')
        for _ in range(3):
            started=perf_counter();ranking=index.search(case['query'],len(index_chunks));latencies.append((perf_counter()-started)*1000)
        row={'query_id':case['query_id'],'query':case['query'],'document_id':document_id,'ranked_chunk_ids':[c.chunk_id for c in ranking[:20]]}
        for k in (1,5,10,20):
            row[f'recall_at_{k}']=sum(_covered(e,ranking[:k]) for e in evidence)/len(evidence)
            row[f'hit_rate_at_{k}']=float(any(_covered(e,ranking[:k]) for e in evidence))
            row[f'exact_citation_at_{k}']=float(any(_exact_citation(e,c) for e in evidence for c in ranking[:k]))
        first=next((i for i in range(1,min(20,len(ranking))+1) if any(_covered(e,ranking[:i]) for e in evidence)),None)
        row['reciprocal_rank']=1/first if first else 0
        relevant={c.chunk_id for c in index_chunks if any(c.document_id==e.document_id and min(c.source_end,e.end)-max(c.source_start,e.start)>=.5*(e.end-e.start) for e in evidence)}
        row['ndcg_at_10']=_ndcg_from_ranks([i for i,c in enumerate(ranking[:10],1) if c.chunk_id in relevant],len(relevant),10)
        spans,used=_budget_context(ranking,2000)
        retrieved=_token_positions(documents,spans)
        gold=_token_positions(documents,[(e.document_id,e.start,e.end) for e in evidence])
        overlap=len(retrieved & gold)
        row.update(token_precision=overlap/len(retrieved) if retrieved else 0,token_recall=overlap/len(gold) if gold else 0,token_iou=overlap/len(retrieved|gold) if retrieved|gold else 0,budget_tokens_used=used)
        rows.append(row)
    names=[f'{m}_at_{k}' for k in (1,5,10,20) for m in ('recall','hit_rate','exact_citation')]+['reciprocal_rank','ndcg_at_10','token_precision','token_recall','token_iou']
    return dict(case_count=len(rows),indexed_chunk_count=len(index_chunks),metrics={name:sum(r[name] for r in rows)/len(rows) if rows else None for name in names},
        latency_ms={'p50':median(latencies) if latencies else None,'p95':sorted(latencies)[min(len(latencies)-1,math.ceil(.95*len(latencies))-1)] if latencies else None,'samples':len(latencies)},per_query=rows,
        protocol={'retriever':'bm25-local-v1','embedding':None,'reranker':None,'generator':None,'split':'development','annotation_origin':reference['annotation_origin'],'human_reviewed':False,'context_budget':2000,'tokenizer':r'Unicode word regex \w+, not model tokenizer','index_policy':'citation-eligible chunks only; all legal statuses retained','search_repeats':3,'timing':'query search only, excludes index building and metrics','evidence_coverage_threshold':.8,'token_metric_policy':'source content positions; extra embed metadata charged to budget but not credited as retrieved source spans','query_origin':'agent-authored from frozen source, not human-verified'} )


def _human_review(pilot: Path) -> dict:
    path=pilot/'review.csv'
    if not path.is_file():
        return {'available':False}
    payload=path.read_bytes();encoding='utf-8-sig'
    try:text=payload.decode(encoding)
    except UnicodeDecodeError:
        encoding='cp1252';text=payload.decode(encoding)
    rows=list(csv.DictReader(io.StringIO(text)))
    return dict(available=True,sha256=sha256(payload).hexdigest(),decoding_for_inspection=encoding,decisions=dict(Counter(r['decision'] for r in rows)),
        note_rows_with_question_marks=sum(bool(r.get('notes')) and '?' in r['notes'] for r in rows),meaning='content acceptance only; not source hierarchy gold',source_csv_unchanged=True,after_human_review=None)


def _value(metric: dict) -> float | None:
    return metric.get('value',metric.get('f1'))


def _markdown(report: dict) -> str:
    before=report['before'];after=report['after']
    labels={'heading_boundaries':'F1 ranh giới điều/khoản/điểm ngoài','quote_heading_boundaries':'F1 ranh giới trong phần trích','host_hierarchy':'Đúng toàn đường dẫn nguồn theo block','quote_scope':'Nhận đúng phạm vi được trích','quoted_hierarchy':'Đúng đường dẫn cục bộ trong phần trích','table_parent':'Bảng có đúng phạm vi, kiểu và cha','table_facts':'F1 cặp năm–hệ số','legal_character_coverage':'Giữ ký tự nội dung pháp lý','source_integrity':'Nội dung chunk khớp nguồn','discovery_only_share':'Tỷ lệ ký tự ở discovery (mô tả)'}
    def fmt(v):return 'N/A' if v is None else f'{v*100:.2f}%'
    lines=['# Đo trước/sau tăng cường chunking — cùng 6 văn bản pilot','',
        '**Đây là đo development trên bộ tham chiếu agent đối chiếu nguồn, chưa phải gold được người duyệt xác nhận. Các văn bản đã được dùng để tìm và sửa lỗi; không phải held-out test.**','',
        '## Kết quả cấu trúc','', '| Thang đo | Trước | Sau | Thay đổi (điểm %) |','|---|---:|---:|---:|']
    for key,label in labels.items():
        b=_value(before['structure']['aggregate'][key]);a=_value(after['structure']['aggregate'][key]);delta='N/A' if a is None or b is None else f'{(a-b)*100:+.2f}'
        lines.append(f'| {label} | {fmt(b)} | {fmt(a)} | {delta} |')
    lines += ['', 'Đường dẫn theo block tính cả các ô bảng. Chỉ số này có thể bị chi phối bởi số ô; xem kết quả từng văn bản và loại nội dung. Discovery giảm không tự chứng minh citation đúng. Baseline không có đối tượng bảng nên số mapping/fact dự đoán là 0; không có nghĩa text bảng bị mất.','',
        '## Theo văn bản','', '| Văn bản | Block đúng cha trước | Block đúng cha sau | Chunk trước → sau |','|---|---:|---:|---:|']
    br={d['document_id']:d for d in before['structure']['per_document']}
    for d in after['structure']['per_document']:
        sid=d['document_id'];bm=br[sid]['metrics']['host_hierarchy'];am=d['metrics']['host_hierarchy']
        lines.append(f'| {sid} | {bm["numerator"]}/{bm["denominator"]} | {am["numerator"]}/{am["denominator"]} | {before["chunk_counts"][sid]} → {after["chunk_counts"][sid]} |')
    lines += ['', '## Truy hồi kiểm soát','',
        'Cùng câu hỏi, BM25, cùng top-k và ngân sách 2.000 word-token. Chỉ index các chunk đủ đường dẫn nguồn của từng phiên bản. Không phải đánh giá Qdrant/dense retrieval; không có điểm chất lượng câu trả lời LLM.','',
        '| Thang đo | Trước | Sau |','|---|---:|---:|']
    for key in ('recall_at_5','recall_at_10','exact_citation_at_5','reciprocal_rank','ndcg_at_10','token_precision','token_recall','token_iou'):
        label='MRR' if key=='reciprocal_rank' else key
        lines.append(f'| {label} | {fmt(before["retrieval"]["metrics"][key])} | {fmt(after["retrieval"]["metrics"][key])} |')
    for stage in ('before','after'):
        t=report[stage]['retrieval']['latency_ms'];lines.append(f'- {stage}: latency tìm BM25 p50={t["p50"]:.3f} ms, p95={t["p95"]:.3f} ms trên {t["samples"]} lượt tìm.')
    lines += ['', 'Các điểm số truy hồi là kết quả trên câu hỏi agent viết từ nguồn, có nguy cơ thiên lệch; không phải đánh giá độc lập của người dùng. Extra context trong embed_text được tính chi phí nhưng không được cộng vào source-span recall. Tốc độ end-to-end baseline không suy ra được từ artifact cũ, nên không so với thời gian chạy parser mới.','',
        '## Thay đổi và giới hạn','',
        '- Giữ DOM để nhận cấu trúc ngoài; phạm vi phần trích riêng, đường dẫn nguồn và đường dẫn trích tách biệt. Tham chiếu đích vẫn UNRESOLVED.',
        '- Giữ grid/cell/fact của bảng; lưu và khôi phục cha trước/sau bảng. Chunk bảng chia theo hàng/ô, không cắt đôi giá trị.',
        '- Toàn văn chuẩn hóa và hash nguồn được đối chiếu chính xác giữa hai lần; không ghi đè pilot hoặc CSV cũ.',
        f'- Bộ tham chiếu có {report["reference"]["block_count"]} block, {report["reference"]["table_count"]} bảng, {report["reference"]["fact_count"]} cặp nhãn–giá trị và {report["reference"]["query_count"]} câu hỏi. Các số đếm nằm trong report.json.',
        '- Hỗ trợ mới cần tín hiệu nguồn đồng thuận; HTML gán class sai, quote không cân bằng hoặc bảng phức tạp ngoài mẫu vẫn cần review. Cảnh báo baseline được giữ để truy vết, không diễn giải mọi cảnh báo là lỗi còn tồn tại.',
        '- Nhãn human review cũ chỉ phản ánh chấp nhận nội dung. Chưa có nhãn human review sau tăng cường; không tự báo 100% human acceptance mới.','',
        '## Nguồn thang đo','',
        '- [Chroma: token-position precision/recall/IoU](https://www.trychroma.com/research/evaluating-chunking).',
        '- [LegalBench-RAG: evidence ở span cụ thể](https://arxiv.org/abs/2408.10343).',
        '- [StrucChunk: đánh giá cấu trúc và retrieval](https://arxiv.org/abs/2610.26313).',
        '- [PubTabNet/TEDS: đo cấu trúc bảng](https://www.ecva.net/papers/eccv_2020/papers_ECCV/html/3802_ECCV_2020_paper.php). Lần chạy này dùng exact parent/cell fact, không triển khai TEDS và không gắn tên TEDS cho điểm fact F1.',
        '- [VLSP 2025: hierarchical chunking](https://aclanthology.org/2025.vlsp-1.18/). Không dùng điểm bài báo thay cho kết quả pilot.','',
        'Boundary F1 và exact hierarchy/fact được định nghĩa cụ thể trong report.json; không có một điểm duy nhất chứng minh chunking đúng cho toàn corpus.','',
        '## Artifact và tái lập','',
        '- `report.json`: cấu hình, hash, thời điểm, số đếm, kết quả từng văn bản và từng câu hỏi.',
        '- `baseline-structure.json` được ghi trước khi bắt đầu áp dụng parser mới; baseline lấy từ output cũ đã đóng băng.',
        '- `enhanced-structure.json`, `enhanced-pilot/review.html`, `enhanced-pilot/review.csv`: kết quả mới để duyệt lại.',
        '- `reference.json`: bản tham chiếu nguồn đóng băng, human_reviewed=false.', '',
        '- `run-manifest.json`: SHA-256 của toàn bộ artifact đầu ra; không bao gồm chính manifest.', '',
        f'Baseline manifest SHA-256: `{report["baseline"]["manifest_sha256"]}`',
        f'Reference SHA-256: `{report["reference"]["sha256"]}`',
        f'Enhanced parser fingerprint: `{report["after"]["parser_sha256"]}`', '',
        'Chưa chạy toàn bộ dataset hoặc đưa kết quả vào Qdrant. Cần người dùng xem lại mẫu khó và một tập test độc lập trước khi dùng rộng.']
    return '\n'.join(lines)+'\n'


def run_comparison(baseline: Path, reference_path: Path, output: Path) -> dict:
    if output.exists():
        raise FileExistsError(output)
    reference_bytes=reference_path.read_bytes();reference=json.loads(reference_bytes)
    manifest_bytes=(baseline/'pilot_manifest.json').read_bytes()
    if reference.get('baseline_manifest_sha256') != sha256(manifest_bytes).hexdigest():
        raise ValueError('reference baseline manifest binding mismatch')
    manifest,old_docs,old_chunks=_load_pilot(baseline)
    baseline_structure=measure_structure(old_docs,old_chunks,reference)
    baseline_measured_at=_now()
    output.mkdir(parents=True)
    _write(output/'baseline-structure.json',baseline_structure)
    (output/'reference.json').write_bytes(reference_bytes)
    before=dict(structure=baseline_structure,retrieval=_retrieval(old_docs,old_chunks,reference),chunk_counts={k:len(v) for k,v in old_chunks.items()},parser_version=manifest['parser_version'])
    enhanced_started_at=_now();started=perf_counter()
    index=json.loads((baseline/'verified-index.json').read_text(encoding='utf-8'));refs={r['source_id']:r for r in index['records']}
    new_docs=[];new_chunks={}
    for old in old_docs:
        doc=load_verified_document(refs[old.document_id])
        if doc.source_hash != old.source_hash or doc.source_text != old.source_text:
            raise ValueError('enhanced normalization changed frozen source coordinates')
        if not doc.normalization_coverage_complete:
            raise ValueError('enhanced normalization lost source text')
        chunks=chunk_document(doc,max_chars=manifest['max_chars']);validate_chunk_coverage(doc,chunks)
        if chunks != chunk_document(doc,max_chars=manifest['max_chars']):
            raise ValueError('enhanced chunk output is not stable')
        new_docs.append(doc);new_chunks[doc.document_id]=chunks
    enhanced_elapsed=perf_counter()-started
    after=dict(structure=measure_structure(new_docs,new_chunks,reference),retrieval=_retrieval(new_docs,new_chunks,reference),chunk_counts={k:len(v) for k,v in new_chunks.items()},parser_version=PARSER_VERSION,parser_sha256=parser_fingerprint())
    ep=output/'enhanced-pilot';ep.mkdir()
    pm=dict(dataset_version='same-six-source-enhanced',input_manifest_sha256=manifest['input_manifest_sha256'],parser_version=PARSER_VERSION,parser_sha256=after['parser_sha256'],max_chars=manifest['max_chars'],document_ids=manifest['document_ids'],document_splits={d.document_id:'dev' for d in new_docs},selection_version='frozen-baseline-document-ids',elapsed_seconds=enhanced_elapsed,comparison_only=True)
    (ep/'documents.jsonl').write_text(''.join(d.model_dump_json()+'\n' for d in new_docs),encoding='utf-8')
    for name,eligible in (('chunks.jsonl',True),('discovery_chunks.jsonl',False)):
        (ep/name).write_text(''.join(c.model_dump_json()+'\n' for group in new_chunks.values() for c in group if c.citation_verified==eligible),encoding='utf-8')
    pm['output_sha256']={name:_digest(ep/name) for name in ('documents.jsonl','chunks.jsonl','discovery_chunks.jsonl')}
    _write(ep/'pilot_manifest.json',pm)
    groups={d['document_id']:d['stratum'] for d in after['structure']['per_document']}
    write_review_bundle(ep,new_docs,new_chunks,pm,groups)
    _write(output/'enhanced-structure.json',after['structure'])
    sources={name:_digest(Path(__file__).with_name(name)) for name in ('normalize.py','structure.py','chunking.py','structural_metrics.py','experiment.py','evaluation.py','review.py','verified.py','pilot.py')}
    reference_info={'path':str(reference_path.resolve()),'sha256':sha256(reference_bytes).hexdigest(),'annotation_origin':reference['annotation_origin'],'human_reviewed':reference['human_reviewed'],'block_count':sum(len(d['units']) for d in reference['documents']),'table_count':sum(len(d.get('tables',[])) for d in reference['documents']),'fact_count':sum(len(t.get('facts',[])) for d in reference['documents'] for t in d.get('tables',[])),'query_count':len(reference.get('queries',[]))}
    if _digest(baseline/'pilot_manifest.json')!=sha256(manifest_bytes).hexdigest() or any(_digest(baseline/name)!=digest for name,digest in manifest['output_sha256'].items()):
        raise ValueError('baseline artifacts changed during comparison')
    report=dict(schema_version='chunking-comparison-v1',status='complete',split='development',baseline={'path':str(baseline.resolve()),'manifest_sha256':sha256(manifest_bytes).hexdigest(),'output_sha256':manifest['output_sha256']},reference=reference_info,human_review=_human_review(baseline),before=before,after=after,
        timing={'baseline_measured_at':baseline_measured_at,'enhanced_started_at':enhanced_started_at,'completed_at':_now(),'enhanced_pipeline_seconds':enhanced_elapsed,'baseline_pipeline_seconds':None},runtime={'python':platform.python_version(),'dependencies':{name:version(name) for name in ('pydantic','beautifulsoup4','lxml')},'dependency_lock_sha256':_digest(Path(__file__).resolve().parents[3]/'uv.lock') if (Path(__file__).resolve().parents[3]/'uv.lock').exists() else None,'source_code_sha256':sources,'network_calls':0,'max_chars':manifest['max_chars'],'embedding':None,'index':'ephemeral local BM25, no Qdrant'},limitations=['Same six documents used in development, not held-out.','Reference and queries agent-source-audited, not human-verified legal gold.','No new human acceptance labels.','Baseline pipeline duration is unavailable; only retrieval search latency is compared.'])
    _write(output/'report.json',report)
    (output/'report.md').write_text(_markdown(report),encoding='utf-8')
    _write(output/'run-manifest.json',{'status':'complete','schema_version':'comparison-artifacts-v1','reference_sha256':reference_info['sha256'],'output_sha256':{str(path.relative_to(output)).replace('\\','/'):_digest(path) for path in output.rglob('*') if path.is_file()}})
    return report
