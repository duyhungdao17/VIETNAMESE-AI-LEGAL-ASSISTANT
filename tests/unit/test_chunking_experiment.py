import json
from hashlib import sha256
from pathlib import Path

import pytest

from legal_assistant.corpus.experiment import run_comparison
from legal_assistant.corpus.normalize import normalize_document
from legal_assistant.corpus.chunking import chunk_document
from legal_assistant.cli import main


def make_pilot(tmp_path: Path):
    raw = tmp_path / 'raw'; raw.mkdir(); (raw / 'artifacts').mkdir()
    html = '<p>Điều 1. Scope</p><p>1. Apples are allowed.</p>'
    refs = []
    for kind, suffix, payload in [('document_html','html',html.encode()),('document_json','json',json.dumps({'data':{'id':42,'documentContent':{'content':html}}}).encode())]:
        digest = sha256(payload).hexdigest(); name = f'artifacts/{digest}.{suffix}'; (raw/name).write_bytes(payload)
        refs.append(dict(artifact_id='sha256:'+digest,kind=kind,source_id='vbpl:42',source_url='https://example.org/42',fetched_at='2026-01-01T00:00:00Z',sha256=digest,relative_path=name,http_status=200))
    doc = normalize_document('vbpl:42','https://example.org/42',refs[0]['sha256'],{'documentContent':{'content':html}},source_identifier='example',fetched_at=refs[0]['fetched_at'])
    p = tmp_path/'pilot'; p.mkdir()
    (p/'documents.jsonl').write_text(doc.model_dump_json()+'\n',encoding='utf-8')
    (p/'chunks.jsonl').write_text(''.join(c.model_dump_json()+'\n' for c in chunk_document(doc)),encoding='utf-8')
    (p/'discovery_chunks.jsonl').write_text('',encoding='utf-8')
    index={'records':[dict(source_id='vbpl:42',root=str(raw),source_identifier='example',source_base_url='https://example.org',record=dict(source_id='vbpl:42',canonical_url='https://example.org/42',artifacts=refs))]}
    (p/'verified-index.json').write_text(json.dumps(index),encoding='utf-8')
    manifest={'parser_version':'fixture-v1','max_chars':1800,'document_ids':['vbpl:42'],'input_manifest_sha256':'fixture','output_sha256':{n:sha256((p/n).read_bytes()).hexdigest() for n in ['documents.jsonl','chunks.jsonl','discovery_chunks.jsonl','verified-index.json']}}
    (p/'pilot_manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
    reference={'schema_version':'source-reference-v1','annotation_origin':'agent_source_audited','human_reviewed':False,'baseline_manifest_sha256':sha256((p/'pilot_manifest.json').read_bytes()).hexdigest(),'documents':[{'document_id':doc.document_id,'source_hash':doc.source_hash,'source_text_sha256':sha256(doc.source_text.encode()).hexdigest(),'units':[dict(start=u.start,end=u.end,kind=u.kind,label=u.label,article=u.article,clause=u.clause,point=u.point,scope_kind='body') for u in doc.units],'tables':[]}],'queries':[{'query_id':'q1','query':'Which fruit is allowed?','document_id':doc.document_id,'evidence':[dict(start=doc.units[1].start,end=doc.units[1].end,article='1',clause='1',point=None)]}]}
    ref=tmp_path/'reference.json';ref.write_text(json.dumps(reference),encoding='utf-8')
    return p,ref


def test_comparison_records_both_measurements_without_changing_baseline(tmp_path):
    p,ref=make_pilot(tmp_path); original={f.name:f.read_bytes() for f in p.iterdir()};out=tmp_path/'run'
    result=run_comparison(p,ref,out)
    assert result['status']=='complete'
    assert result['reference']['human_reviewed'] is False
    assert result['before']['structure']['aggregate']['host_hierarchy']['value']==1
    assert result['after']['structure']['aggregate']['host_hierarchy']['value']==1
    assert result['before']['retrieval']['case_count']==1
    assert result['timing']['baseline_measured_at'] <= result['timing']['enhanced_started_at']
    assert (out/'report.md').is_file() and (out/'enhanced-pilot/review.html').is_file()
    assert all((p/name).read_bytes()==data for name,data in original.items())
    with pytest.raises(FileExistsError):run_comparison(p,ref,out)


def test_comparison_rejects_changed_reference_binding_before_output(tmp_path):
    p,ref=make_pilot(tmp_path);r=json.loads(ref.read_text());r['baseline_manifest_sha256']='wrong';ref.write_text(json.dumps(r))
    with pytest.raises(ValueError,match='reference.*manifest'):
        run_comparison(p,ref,tmp_path/'run')
    assert not (tmp_path/'run').exists()


def test_comparison_rejects_baseline_hash_tampering(tmp_path):
    p,ref=make_pilot(tmp_path);(p/'chunks.jsonl').write_text('[]')
    with pytest.raises(ValueError,match='baseline.*hash'):
        run_comparison(p,ref,tmp_path/'run')


def test_comparison_cli_writes_report(tmp_path):
    p,ref=make_pilot(tmp_path);out=tmp_path/'cli-run'
    assert main(['compare-chunking','--baseline-pilot',str(p),'--reference',str(ref),'--output',str(out)])==0
    assert json.loads((out/'report.json').read_text(encoding='utf-8'))['status']=='complete'
