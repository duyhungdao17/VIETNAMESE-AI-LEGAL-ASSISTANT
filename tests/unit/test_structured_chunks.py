import pytest

from legal_assistant.corpus.chunking import chunk_document, validate_chunk_coverage
from legal_assistant.corpus.normalize import LegalTable, LegalUnit, NormalizedDocument, TableCell, normalize_document


def test_quoted_scope_is_not_merged_with_body_continuation():
    doc = NormalizedDocument(document_id='d', source_url='https://example.org/d', source_hash='h', source_text='1. Intro\n12. Quoted\nContinuation', units=[
        LegalUnit(kind='clause', text='1. Intro', start=0, end=8, article='1', clause='1', citation_verified=True),
        LegalUnit(kind='text', text='12. Quoted', start=9, end=19, article='1', clause='1', citation_verified=True, scope_kind='quote', scope_id='q1', quoted_path={'clause':'12'}),
        LegalUnit(kind='text', text='Continuation', start=20, end=32, article='1', clause='1', citation_verified=True),
    ])
    chunks = chunk_document(doc)
    assert len(chunks) == 3
    quote = chunks[1]
    assert quote.scope_kind == 'quote' and quote.scope_id == 'q1'
    assert quote.quoted_path == {'clause': '12'}
    assert quote.article == '1' and quote.clause == '1'
    assert 'quote' in quote.embed_text
    validate_chunk_coverage(doc, chunks)


def test_table_chunk_preserves_cells_and_embeds_header_value_pairs():
    values = ['Năm', '1995', 'Mức điều chỉnh', '4,78']
    text = '\n'.join(values); units = []; cells = []; offset = 0
    for i, value in enumerate(values):
        units.append(LegalUnit(kind='text', text=value, start=offset, end=offset+len(value), article='2', clause='1', citation_verified=True, scope_kind='table', scope_id='table:1', table_id='table:1'))
        cells.append(TableCell(row=i//2, column=i%2, text=value, start=offset, end=offset+len(value), is_header=i<2 or i==2))
        offset += len(value)+1
    doc = NormalizedDocument(document_id='d', source_url='https://example.org/d', source_hash='h', source_text=text, units=units, tables=[LegalTable(table_id='table:1', start=0, end=len(text), kind='data', article='2', clause='1', citation_verified=True, cells=cells, facts=[{'key':'1995','value':'4,78'}])])
    chunks = chunk_document(doc)
    assert len(chunks) == 1 and chunks[0].content == text
    assert chunks[0].table_kind == 'data'
    assert chunks[0].table_facts == [{'key':'1995','value':'4,78'}]
    assert '1995 -> 4,78' in chunks[0].embed_text
    validate_chunk_coverage(doc, chunks)
    small = chunk_document(doc, max_chars=4)
    assert any(c.content == '4,78' for c in small)
    assert any('oversized_table_cell' in c.warnings for c in small)
    assert [c.chunk_part for c in small] == list(range(1,len(small)+1))
    validate_chunk_coverage(doc, small)
    chunks[0].table_facts = [{'key':'1995','value':'999'}]
    with pytest.raises(ValueError, match='table metadata mismatch'):
        validate_chunk_coverage(doc, chunks)


def test_captioned_table_keeps_caption_and_all_cells():
    doc=normalize_document('d','https://example.org/d','h',{'documentContent':{'content':'<table><caption>Rates</caption><tr><td>A</td><td>=</td><td>B</td><td>x</td><td>C</td></tr></table>'}})
    chunks=chunk_document(doc)
    assert any('Rates' in c.content for c in chunks)
    validate_chunk_coverage(doc,chunks)
    validate_chunk_coverage(doc,chunk_document(doc,max_chars=4))
