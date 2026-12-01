import csv
import json
from hashlib import sha256

import pytest

from legal_assistant.corpus.golden import freeze_golden, score_golden
from legal_assistant.corpus.normalize import LegalUnit, NormalizedDocument
from legal_assistant.corpus.chunking import LegalChunk
from legal_assistant.corpus.review import review_config_sha256


def pilot(root, *, split=False, wrong_path=False, missing=False, safe_discovery=False):
    root.mkdir()
    doc = NormalizedDocument(document_id='doc', source_url='https://example.test/1', source_hash='source',
        source_text='abcdefghij', normalization_coverage_complete=True,
        units=[LegalUnit(kind='text', text='abcdefghij', start=0, end=10, article='2' if wrong_path else '1', citation_verified=True)])
    spans = [(0, 3), (3, 6), (6, 10)] if split else [(0, 6), (6, 10)]
    chunks = [LegalChunk(chunk_id=str(i), document_id=doc.document_id, source_url=doc.source_url,
        source_hash=doc.source_hash, source_start=a, source_end=b, content=doc.source_text[a:b],
        embed_text=doc.source_text[a:b], article='2' if wrong_path else '1', citation_verified=True) for i, (a,b) in enumerate(spans)]
    if safe_discovery:
        doc.units=[LegalUnit(kind='text',text='abcdef',start=0,end=6,article='1',citation_verified=True),
                   LegalUnit(kind='text',text='ghij',start=6,end=10)]
        for c in chunks:
            if c.source_start>=6:c.article=None;c.citation_verified=False
    files = {'documents.jsonl': [] if missing else [doc], 'chunks.jsonl': [] if missing else chunks,
             'discovery_chunks.jsonl': []}
    for name, records in files.items():
        (root/name).write_text(''.join(r.model_dump_json()+'\n' for r in records), encoding='utf8')
    (root/'verified-index.json').write_text('{}', encoding='utf8')
    manifest = dict(document_ids=[] if missing else ['doc'], parser_sha256='parser', max_chars=1800,
        output_sha256={name:sha256((root/name).read_bytes()).hexdigest() for name in [*files,'verified-index.json']})
    (root/'pilot_manifest.json').write_text(json.dumps(manifest), encoding='utf8')
    fields = ['chunk_id','document_id','source_hash','source_start','source_end','article','clause','point',
              'citation_verified','review_config_sha256','decision','reviewer','notes']
    with (root/'review.csv').open('w',encoding='utf-8-sig',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=fields);writer.writeheader()
        for i,c in enumerate(chunks):
            row={k:str(getattr(c,k)) if getattr(c,k) is not None else '' for k in fields[:9]}
            row.update(review_config_sha256=review_config_sha256(manifest), decision='accept' if i==0 else 'discovery', reviewer='Hung',notes='')
            writer.writerow(row)
    return root


def freeze(tmp_path):
    baseline=pilot(tmp_path/'baseline')
    golden=tmp_path/'golden'
    freeze_golden(baseline,baseline/'review.csv',golden)
    return baseline,golden


def test_freeze_preserves_review_and_self_score_exposes_existing_discovery_leak(tmp_path):
    baseline,golden=freeze(tmp_path)
    assert (baseline/'review.csv').read_bytes()==(golden/'review.csv').read_bytes()
    r=score_golden(golden,baseline)
    assert r['metrics']['accepted_content_recall']==1
    assert r['metrics']['approved_path_agreement']==1
    assert r['metrics']['accepted_boundary_f1']==1
    assert r['metrics']['discovery_citation_leakage']==1
    assert r['regression_pass'] is False
    assert r['human_legal_citation_gold'] is False


def test_new_chunk_ids_and_splits_retain_content_but_change_boundaries(tmp_path):
    _,golden=freeze(tmp_path)
    candidate=pilot(tmp_path/'candidate',split=True)
    r=score_golden(golden,candidate)
    assert r['metrics']['accepted_content_recall']==1
    assert r['metrics']['approved_path_agreement']==1
    assert r['metrics']['accepted_boundary_f1']<1


def test_wrong_parent_is_detected_even_when_source_content_is_unchanged(tmp_path):
    _,golden=freeze(tmp_path)
    r=score_golden(golden,pilot(tmp_path/'candidate',wrong_path=True))
    assert r['metrics']['accepted_content_recall']==1
    assert r['metrics']['approved_path_agreement']==0


def test_missing_document_counts_as_zero_not_dropped_from_denominator(tmp_path):
    _,golden=freeze(tmp_path)
    r=score_golden(golden,pilot(tmp_path/'empty',missing=True))
    assert r['missing_document_ids']==['doc']
    assert r['metrics']['accepted_content_recall']==0
    assert r['regression_pass'] is False


@pytest.mark.parametrize('mutation',['point','pending','reviewer','source'])
def test_freeze_refuses_invalid_or_incomplete_review(tmp_path,mutation):
    baseline=pilot(tmp_path/'baseline')
    path=baseline/'review.csv'
    with path.open(encoding='utf-8-sig',newline='') as handle:
        reader=csv.DictReader(handle);fields=reader.fieldnames;rows=list(reader)
    key,value={'point':('point','d'),'pending':('decision','pending'),'reviewer':('reviewer',''),'source':('source_hash','changed')}[mutation]
    rows[0][key]=value
    with path.open('w',encoding='utf-8-sig',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=fields);writer.writeheader();writer.writerows(rows)
    with pytest.raises(ValueError):freeze_golden(baseline,path,tmp_path/'golden')
    assert not (tmp_path/'golden').exists()


def test_tampering_golden_refuses_scoring_and_overwrite(tmp_path):
    baseline,golden=freeze(tmp_path)
    with pytest.raises(FileExistsError):freeze_golden(baseline,baseline/'review.csv',golden)
    (golden/'golden.json').write_text('{}',encoding='utf8')
    with pytest.raises(ValueError,match='hash'):score_golden(golden,baseline)


@pytest.mark.parametrize('mutation',['source_changed','retention_failed'])
def test_incompatible_source_refuses_score_and_retention_failure_scores_zero(tmp_path,mutation):
    _,golden=freeze(tmp_path)
    candidate=pilot(tmp_path/'candidate')
    doc=json.loads((candidate/'documents.jsonl').read_text(encoding='utf8'))
    if mutation=='retention_failed':
        doc['normalization_coverage_complete']=False
    else:
        doc['source_hash']='new-source'
        rows=[json.loads(line) for line in (candidate/'chunks.jsonl').read_text().splitlines()]
        for row in rows:row['source_hash']='new-source'
        (candidate/'chunks.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf8')
    (candidate/'documents.jsonl').write_text(json.dumps(doc)+'\n',encoding='utf8')
    path=candidate/'pilot_manifest.json'
    manifest=json.loads(path.read_text())
    manifest['output_sha256']={name:sha256((candidate/name).read_bytes()).hexdigest() for name in manifest['output_sha256']}
    path.write_text(json.dumps(manifest),encoding='utf8')
    result=score_golden(golden,candidate)
    assert result['regression_pass'] is False
    if mutation=='source_changed':
        assert result['status']=='source_changed_not_comparable' and result['metrics'] is None
    else:
        assert result['invalid_document_ids']==['doc']
        assert result['metrics']['accepted_content_recall']==0


def test_golden_cli_writes_reproducible_report_and_returns_failing_gate(tmp_path,capsys):
    from legal_assistant.cli import main
    baseline=pilot(tmp_path/'baseline')
    golden=tmp_path/'golden'
    assert main(['freeze-chunking-golden','--pilot-dir',str(baseline),'--review-csv',str(baseline/'review.csv'),
                 '--output',str(golden)])==0
    report=tmp_path/'report.json'
    assert main(['score-chunking-golden','--golden-dir',str(golden),'--candidate-pilot',str(baseline),
                 '--report-out',str(report)])==1
    assert json.loads(report.read_text(encoding='utf8'))['metrics']['discovery_citation_leakage']==1


def test_safe_baseline_self_scores_perfectly_without_promoting_discovery(tmp_path):
    baseline=pilot(tmp_path/'baseline',safe_discovery=True)
    golden=tmp_path/'golden'
    freeze_golden(baseline,baseline/'review.csv',golden)
    r=score_golden(golden,baseline)
    assert r['regression_pass'] is True
    assert r['metrics']['accepted_content_recall']==r['metrics']['accepted_boundary_f1']==r['metrics']['approved_path_agreement']==1
    assert r['metrics']['discovery_citation_leakage']==0
