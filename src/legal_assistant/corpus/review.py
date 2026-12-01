from __future__ import annotations

import csv
import json
from collections import Counter
from hashlib import sha256
from html import escape
from pathlib import Path
from statistics import mean, median
from urllib.parse import urlsplit

from .chunking import LegalChunk, validate_chunk_coverage
from .normalize import NormalizedDocument


_PATH_LABELS = {'part': 'Phần', 'chapter': 'Chương', 'section': 'Mục', 'article': 'Điều', 'clause': 'Khoản', 'point': 'Điểm'}
_REFERENCES = [
    'https://www.trychroma.com/research/evaluating-chunking',
    'https://aclanthology.org/2025.vlsp-1.18/',
]
_DEFINITIONS = {
    'normalization_coverage': 'Visible source whitespace tokens equal normalized source tokens in order; this is text retention, not legal correctness.',
    'source_offsets': 'Zero-based Python Unicode character offsets in normalized source text; end is exclusive. Not raw HTML byte offsets.',
    'chunk_coverage': 'All non-heading legal units must be covered by exact, nonoverlapping source spans; structural heading characters are deliberately excluded.',
    'quarantine_ratio': 'Unverified discovery chunks / all chunks; parser citation_verified is a prediction, not human acceptance.',
    'size_stats': 'Unicode character counts, not embedding model tokens; content and embed_text measured separately.',
    'retrieval_scores': 'Not measured. Recall@k, Hit Rate, MRR, NDCG and token precision/recall/IoU require independently reviewed source evidence and a frozen baseline comparison.',
    'hierarchy_accuracy': 'Not measured until predicted article/clause/point paths are compared with independent human source labels.',
    'boundary_precision_recall_f1': 'Not measured until predicted legal-unit source boundaries are compared with independent human source labels.',
}


def review_config_sha256(manifest: dict) -> str:
    keys = ('input_manifest_sha256', 'parser_sha256', 'max_chars', 'document_ids', 'document_splits', 'selection_version')
    configuration = {key: manifest.get(key) for key in keys}
    return sha256(json.dumps(configuration, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')).hexdigest()


def _size_stats(values: list[int]) -> dict:
    return {'count': len(values), 'min': min(values, default=0), 'max': max(values, default=0),
            'mean': mean(values) if values else 0, 'median': median(values) if values else 0}


def _path(value: object) -> str:
    return ' / '.join(f'{label} {getattr(value, key)}' for key, label in _PATH_LABELS.items() if getattr(value, key, None)) or 'Chưa xác minh đường dẫn'


def _safe_link(url: str) -> str:
    try:
        parsed = urlsplit(url)
        allowed = parsed.scheme in {'http', 'https'} and bool(parsed.hostname) and not any(ord(char) < 32 for char in url)
    except ValueError:
        allowed = False
    text = escape(url)
    return f'<a href="{escape(url, quote=True)}" rel="noopener noreferrer">{text}</a>' if allowed else text


def _tree(doc: NormalizedDocument) -> str:
    root: dict = {}
    for unit in doc.units:
        branch = root
        for key, label in _PATH_LABELS.items():
            value = getattr(unit, key)
            if value is not None:
                branch = branch.setdefault(f'{label} {value}', {})
        if unit.scope_kind == 'quote':
            branch = branch.setdefault(f'Phần được trích ({unit.scope_id}) — đích chưa xác minh', {})
            for key, value in unit.quoted_path.items():
                branch = branch.setdefault(f'{_PATH_LABELS[key]} {value}', {})

    def render(branch: dict) -> str:
        return '<ul>' + ''.join(f'<li>{escape(label)}{render(children) if children else ""}</li>' for label, children in branch.items()) + '</ul>'

    return render(root) if root else '<p>Chưa xác minh đường dẫn.</p>'


def write_review_bundle(
    output: Path,
    documents: list[NormalizedDocument],
    chunks_by_document: dict[str, list[LegalChunk]],
    manifest: dict,
    document_groups: dict[str, str],
) -> dict:
    """Write structural evidence for human review, without accepting labels or scoring retrieval."""
    for doc in documents:
        validate_chunk_coverage(doc, chunks_by_document.get(doc.document_id, []))
        if not doc.source_text.strip():
            raise ValueError(f'cannot draft evidence for empty document: {doc.document_id}')
    sources = output / 'sources'
    sources.mkdir(exist_ok=True)
    chunks = [chunk for doc in documents for chunk in chunks_by_document.get(doc.document_id, [])]
    discovery_count = sum(not chunk.citation_verified for chunk in chunks)
    doc_reports = []
    pages = []
    drafts = []
    config_hash = review_config_sha256(manifest)
    fields = ['chunk_id', 'document_id', 'source_hash', 'source_start', 'source_end', 'article', 'clause', 'point', 'citation_verified', 'review_config_sha256', 'decision', 'reviewer', 'notes']
    with (output / 'review.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for chunk in chunks:
            row = {field: getattr(chunk, field) for field in fields[:9]}
            row.update(review_config_sha256=config_hash, decision='pending', reviewer='', notes='')
            # Spreadsheet readers must not execute source-controlled identifiers as formulas.
            row = {key: "'" + value if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r', '\n')) else value for key, value in row.items()}
            writer.writerow(row)
    for index, doc in enumerate(documents, 1):
        document_chunks = chunks_by_document.get(doc.document_id, [])
        source_file = f'sources/{index:02}.txt'
        (output / source_file).write_text(doc.source_text, encoding='utf-8', newline='')
        heading_chars = sum(unit.end - unit.start for unit in doc.units if unit.kind in {'part', 'chapter', 'section'})
        doc_report = {
            'document_id': doc.document_id, 'source_hash': doc.source_hash, 'source_identifier': doc.source_identifier,
            'source_url': doc.source_url, 'source_text_file': source_file,
            'group': document_groups.get(doc.document_id, 'unspecified'),
            'normalization_coverage_complete': doc.normalization_coverage_complete,
            'normalization_visible_tokens': doc.normalization_visible_tokens,
            'normalization_source_tokens': doc.normalization_source_tokens,
            'source_chars': len(doc.source_text), 'heading_chars_excluded': heading_chars,
            'unit_chars_expected': sum(unit.end - unit.start for unit in doc.units if unit.kind not in {'part', 'chapter', 'section'}),
            'chunk_chars': sum(len(chunk.content) for chunk in document_chunks),
            'coverage_validated': True,
            'chunk_count': len(document_chunks), 'discovery_chunk_count': sum(not chunk.citation_verified for chunk in document_chunks),
            'parser_warnings': doc.warnings,
            'chunk_warnings': {chunk.chunk_id: chunk.warnings for chunk in document_chunks if chunk.warnings},
            'content_size_chars': _size_stats([len(chunk.content) for chunk in document_chunks]),
            'embed_size_chars': _size_stats([len(chunk.embed_text) for chunk in document_chunks]),
        }
        doc_reports.append(doc_report)
        eligible = [unit for unit in doc.units if unit.citation_verified and unit.kind in {'article', 'clause', 'point'}]
        if not eligible:
            eligible = [unit for unit in doc.units if unit.text.strip()]
        # shortcut: short sources may repeat candidates; independent reviewers must replace these drafts.
        for position in range(3):
            unit = eligible[round(position * (len(eligible) - 1) / 2)] if eligible else None
            start, end = (unit.start, unit.end) if unit else (0, len(doc.source_text))
            evidence = {'document_id': doc.document_id, 'start': start, 'end': end,
                        'article': unit.article if unit and unit.citation_verified else None,
                        'clause': unit.clause if unit and unit.citation_verified else None,
                        'point': unit.point if unit and unit.citation_verified else None,
                        'human_reviewed': False, 'source_hash': doc.source_hash}
            drafts.append({'query': f'[CHƯA DUYỆT {position + 1}] Nội dung {_path(unit)} trong {doc.document_number or doc.document_id}: {doc.source_text[start:end][:160]}?',
                           'split': manifest.get('document_splits', {}).get(doc.document_id, 'dev'),
                           'evidence': [evidence], 'answerable': True})
        metadata = {
            'Mã nguồn': doc.source_identifier, 'Mã văn bản': doc.document_id, 'Số hiệu': doc.document_number,
            'Băm nguồn': doc.source_hash, 'Thời điểm thu thập': doc.fetched_at,
            'Trạng thái tại nguồn': doc.source_status_label, 'Hiệu lực': doc.effective_status,
            'Hiệu lực từ': doc.effective_from, 'Hiệu lực đến': doc.effective_to,
            'Nhóm': document_groups.get(doc.document_id),
        }
        details = ''.join(f'<dt>{escape(key)}</dt><dd>{escape(str(value)) if value is not None else "Chưa có"}</dd>' for key, value in metadata.items())
        chunk_sections = []
        for chunk in document_chunks:
            chunk_sections.append(
                f'<details><summary>{escape(_path(chunk))} — {chunk.source_start}:{chunk.source_end} — '
                f'{"Ứng viên trích dẫn" if chunk.citation_verified else "Chỉ khám phá"}</summary>'
                f'<p>Mã đoạn: <code>{escape(chunk.chunk_id)}</code>; phần {chunk.chunk_part}; '
                f'citation_verified={str(chunk.citation_verified).lower()}; quyết định: pending.</p>'
                f'<p>Phạm vi: {escape(chunk.scope_kind)}; mã phạm vi: {escape(chunk.scope_id or "—")}. '
                f'Đường dẫn trong phần trích: {escape(json.dumps(chunk.quoted_path, ensure_ascii=False))}; '
                f'tham chiếu đích: {escape(chunk.target_ref or "—")}.</p>'
                f'<p>Cảnh báo: {escape("; ".join(chunk.warnings) or "Không có")}</p>'
                f'<h4>Nội dung</h4><pre>{escape(chunk.content)}</pre>'
                f'<h4>Văn bản nhúng (embed_text)</h4><pre>{escape(chunk.embed_text)}</pre></details>'
            )
        table_sections = []
        for table in doc.tables:
            table_rows = []
            for row in sorted({cell.row for cell in table.cells}):
                cells = sorted((cell for cell in table.cells if cell.row == row), key=lambda cell: cell.column)
                table_rows.append('<tr>' + ''.join(
                    f'<td rowspan="{cell.rowspan}" colspan="{cell.colspan}">{escape(cell.text)}</td>'
                    for cell in cells) + '</tr>')
            table_sections.append(f'<details><summary>Bảng nguồn {escape(table.table_id)} — {escape(table.kind)} — {escape(_path(table))}</summary>'
                f'<p>Vị trí nguồn: {table.start}:{table.end}. Đường dẫn trên là nguồn chứa bảng; không suy ra văn bản hợp nhất.</p>'
                f'<table aria-label="Bảng nguồn {escape(table.table_id, quote=True)}"><tbody>{"".join(table_rows)}</tbody></table>'
                f'<p>Cặp nhãn–giá trị giữ từ nguồn: {escape(json.dumps(table.facts, ensure_ascii=False))}</p></details>')
        pages.append(
            f'<section id="doc-{index}"><h2>{index}. {escape(doc.title or doc.document_id)}</h2><dl>{details}</dl>'
            f'<p>Nguồn: {_safe_link(doc.source_url)}</p><p><a href="{source_file}">Tải toàn văn chuẩn hóa UTF-8</a></p>'
            f'<p>Cảnh báo bộ phân tích: {escape("; ".join(doc.warnings) or "Không có")}</p>'
            f'<p>Giữ đủ văn bản khi chuẩn hóa: {str(doc.normalization_coverage_complete).lower()}; '
            f'ký tự tiêu đề cấu trúc chủ động loại khỏi đoạn: {heading_chars}.</p>'
            f'<h3>Đường dẫn dự đoán — cần đối chiếu nguồn</h3>{_tree(doc)}'
            f'<details><summary>Toàn văn chuẩn hóa để đối chiếu vị trí</summary><pre>{escape(doc.source_text)}</pre></details>'
            f'<h3>Bảng và công thức ({len(doc.tables)})</h3>{"".join(table_sections)}'
            f'<h3>Các đoạn ({len(document_chunks)})</h3>{"".join(chunk_sections)}</section>'
        )
    report = {
        'status': 'awaiting_human_review', 'gold_status': 'draft_unreviewed', 'retrieval_scores': None,
        'hierarchy_accuracy': None, 'boundary_precision_recall_f1': None,
        'processing_elapsed_seconds': manifest.get('elapsed_seconds'),
        'review_config_sha256': config_hash,
        'document_count': len(documents), 'chunk_count': len(chunks),
        'verified_chunk_count': len(chunks) - discovery_count, 'discovery_chunk_count': discovery_count,
        'quarantine_ratio': discovery_count / len(chunks) if chunks else 0,
        'parser_warning_count': sum(len(doc.warnings) for doc in documents),
        'normalization_coverage_complete': all(doc.normalization_coverage_complete for doc in documents),
        'heading_chars_excluded': sum(row['heading_chars_excluded'] for row in doc_reports),
        'content_size_chars': _size_stats([len(chunk.content) for chunk in chunks]),
        'embed_size_chars': _size_stats([len(chunk.embed_text) for chunk in chunks]),
        'group_counts': dict(Counter(document_groups.get(doc.document_id, 'unspecified') for doc in documents)),
        'draft_case_count': len(drafts), 'document_splits': manifest.get('document_splits', {}),
        'dataset_version': manifest.get('dataset_version'), 'parser_version': manifest.get('parser_version'),
        'metric_definitions': _DEFINITIONS, 'references': _REFERENCES, 'documents': doc_reports,
        'human_review_requirement': 'Independently inspect source text/official source, correct predicted hierarchy and write query/evidence labels before marking human_reviewed=true. Drafts are not accepted gold and must not be evaluated or used for tuning.',
    }
    (output / 'gold-draft.jsonl').write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in drafts), encoding='utf-8')
    (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    report_lines = [
        '# Báo cáo cấu trúc — chờ người duyệt', '',
        f'{len(documents)} văn bản; {len(chunks)} đoạn; {discovery_count} đoạn chỉ khám phá ({report["quarantine_ratio"]:.1%}).',
        f'Cảnh báo bộ phân tích: {report["parser_warning_count"]}; ký tự tiêu đề cấu trúc chủ động loại: {report["heading_chars_excluded"]}.',
        f'Kiểm tra giữ đủ văn bản chuẩn hóa: {report["normalization_coverage_complete"]}.', '',
        f'Thời gian xử lý theo manifest (giây): {report["processing_elapsed_seconds"]}.', '',
        '**Chưa đo chất lượng truy hồi.** gold-draft.jsonl chỉ gồm ứng viên CHƯA DUYỆT; không dùng làm gold hoặc đánh giá.',
        'Người duyệt phải tự kiểm tra nguồn độc lập, sửa câu hỏi và bằng chứng, xác nhận source_hash và vị trí trước khi đánh dấu human_reviewed=true.',
        'Trong review.csv: decision=pending ban đầu; điền accept hoặc discovery, reviewer và notes sau đối chiếu nguồn. citation_verified chỉ là dự đoán của bộ phân tích.', '',
    ]
    for row in doc_reports:
        report_lines.extend([f'## {row["document_id"]}', '',
            f'- Nguồn: {row["source_url"]}', f'- Văn bản chuẩn hóa: {row["source_text_file"]}',
            f'- Giữ đủ văn bản chuẩn hóa: {row["normalization_coverage_complete"]}',
            f'- Đoạn: {row["chunk_count"]}; chỉ khám phá: {row["discovery_chunk_count"]}',
            f'- Ký tự nguồn: {row["source_chars"]}; tiêu đề loại có chủ đích: {row["heading_chars_excluded"]}; ký tự đoạn: {row["chunk_chars"]}',
            f'- Cảnh báo: {json.dumps(row["parser_warnings"], ensure_ascii=False)}',
            f'- Kích thước nội dung: {json.dumps(row["content_size_chars"])}',
            f'- Kích thước embed_text: {json.dumps(row["embed_size_chars"])}', ''])
    report_lines.extend(['## Metric definitions', ''] + [f'- {key}: {value}' for key, value in _DEFINITIONS.items()] + ['', '## References', ''] + _REFERENCES)
    (output / 'report.md').write_text('\n'.join(report_lines) + '\n', encoding='utf-8')
    page = (
        '<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
        '<title>Duyệt thí điểm cấu trúc văn bản pháp luật</title><style>'
        'body{font:1rem/1.6 system-ui,sans-serif;max-width:1100px;margin:auto;padding:1.5rem;color:#17202a;background:#fff}'
        'a{color:#0645ad}a:focus,summary:focus{outline:3px solid #005fcc}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f4f6f7;padding:1rem}'
        'dd,code{overflow-wrap:anywhere}dt{font-weight:bold}section{border-top:2px solid #85929e;margin-top:2rem}details{margin:.75rem 0}summary{cursor:pointer}'
        'table{border-collapse:collapse;display:block;max-width:100%;overflow:auto}td{border:1px solid #85929e;padding:.4rem;white-space:pre-wrap}'
        '</style></head><body><a href="#documents">Đến các văn bản</a><main><h1>Duyệt cấu trúc văn bản pháp luật</h1>'
        '<p>Đây là tài liệu nghiên cứu, không phải tư vấn pháp luật. Mọi đường dẫn và nhãn đều là dự đoán cần người kiểm tra.</p>'
        '<p>Đối chiếu nguồn chính thức và toàn văn. Trong <a href="review.csv">review.csv</a>, đổi pending thành accept hoặc discovery; '
        'ghi reviewer và notes. Trang tĩnh này không lưu quyết định. accept chỉ xác nhận đoạn sau kiểm tra, không tự tạo gold.</p>'
        '<p>Vị trí dùng chỉ số ký tự Unicode, bắt đầu từ 0, không gồm vị trí kết thúc, trong toàn văn chuẩn hóa; không phải vị trí byte HTML.</p>'
        '<p><a href="report.md">Báo cáo cấu trúc</a> · <a href="report.json">Báo cáo JSON</a> · <a href="pilot_manifest.json">Manifest</a> · '
        '<a href="gold-draft.jsonl">Ứng viên câu hỏi CHƯA DUYỆT</a></p>'
        '<p>Chưa có điểm truy hồi hoặc gold đã chấp nhận. Người duyệt phải tự kiểm tra nguồn độc lập và sửa câu hỏi/bằng chứng trước khi tạo gold; '
        'không đánh giá hoặc tinh chỉnh từ bản nháp này.</p>'
        '<nav aria-label="Các văn bản"><ol>' + ''.join(f'<li><a href="#doc-{index}">{escape(doc.title or doc.document_id)}</a></li>' for index, doc in enumerate(documents, 1)) + '</ol></nav>'
        '<div id="documents">' + ''.join(pages) + '</div></main></body></html>'
    )
    (output / 'review.html').write_text(page, encoding='utf-8')
    return report
