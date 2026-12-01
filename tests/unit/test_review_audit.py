import csv
import json
from hashlib import sha256
from pathlib import Path

import pytest

from legal_assistant.corpus.review import review_config_sha256
from legal_assistant.corpus.review_audit import audit_review, compare_reviews


def pilot(root: Path, *, split=False):
    root.mkdir()
    doc = dict(document_id="doc", source_hash="source", source_text="abcdefghij")
    spans = [(0, 5), (5, 10)] if split else [(0, 10)]
    chunks = [dict(chunk_id=str(i), document_id="doc", source_hash="source", source_start=a,
                   source_end=b, content=doc["source_text"][a:b], article="1", clause=None,
                   point=None, citation_verified=i == 0) for i, (a, b) in enumerate(spans)]
    for name, rows in [("documents.jsonl", [doc]), ("chunks.jsonl", chunks[:1]),
                       ("discovery_chunks.jsonl", chunks[1:])]:
        (root/name).write_text("".join(json.dumps(r)+"\n" for r in rows), encoding="utf-8")
    manifest = dict(document_ids=["doc"], parser_sha256="historical", max_chars=1800,
                    output_sha256={n: sha256((root/n).read_bytes()).hexdigest() for n in
                                   ["documents.jsonl", "chunks.jsonl", "discovery_chunks.jsonl"]})
    (root/"pilot_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    rows = [{**{k: (str(c[k]) if c[k] is not None else "") for k in
               ["chunk_id", "document_id", "source_hash", "source_start", "source_end", "article", "clause", "point", "citation_verified"]},
             "review_config_sha256": review_config_sha256(manifest), "decision": "accept",
             "reviewer": "Hung", "notes": ""} for c in chunks]
    write_rows(root/"review.csv", rows)
    return root, rows


def write_rows(path, rows, encoding="utf-8-sig"):
    with path.open("w", encoding=encoding, newline="") as f:
        writer=csv.DictWriter(f, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)


def test_audit_accepts_content_on_discovery_without_promoting_citations(tmp_path):
    p, rows=pilot(tmp_path/"pilot", split=True)
    rows[1]["citation_verified"]="FALSE"; write_rows(p/"review.csv",rows)
    before=(p/"review.csv").read_bytes()
    result=audit_review(p,p/"review.csv")
    assert result["valid"] is True
    assert result["totals"]["decisions"]["accept"] == 2
    assert result["totals"]["accepted_parser_discovery"] == 1
    assert result["documents"][0]["coverage"]["accept_chars"] == 10
    assert result["legal_citation_gold"] is False
    assert (p/"review.csv").read_bytes() == before


@pytest.mark.parametrize("mutation", ["duplicate", "missing", "unknown", "offset", "hash", "path", "prediction", "config", "reviewer", "decision", "artifact"])
def test_audit_reports_invalid_bindings_and_does_not_grade(tmp_path, mutation):
    p, rows=pilot(tmp_path/"pilot", split=True)
    if mutation == "duplicate": rows.append(dict(rows[0]))
    elif mutation == "missing": rows.pop()
    elif mutation == "artifact": (p/"chunks.jsonl").write_text("", encoding="utf-8")
    else:
        key,value={"unknown":("chunk_id","unknown"),"offset":("source_end","8"),"hash":("source_hash","other"),
                   "path":("article","2"),"prediction":("citation_verified","false"),"config":("review_config_sha256","other"),
                   "reviewer":("reviewer"," "),"decision":("decision","whatever")}[mutation]
        rows[0][key]=value
    write_rows(p/"review.csv",rows)
    result=audit_review(p,p/"review.csv")
    assert result["valid"] is False
    assert result["errors"]
    assert result["content_acceptance_rate"] is None


def test_compare_uses_source_character_intersection_instead_of_chunk_ids(tmp_path):
    old, rows=pilot(tmp_path/"old")
    rows[0]["decision"]="reject"; rows[0]["notes"]="ph\u00e2n c?p"; write_rows(old/"review.csv",rows,"cp1252")
    new,_=pilot(tmp_path/"new",split=True)
    result=compare_reviews(old,new,old/"review.csv",new/"review.csv")
    assert result["comparable"] is True
    assert result["documents"][0]["reject_to_accept_chars"] == 10
    assert result["old"]["encoding"] == "cp1252"
    assert result["old"]["notes"][0]["raw_field_base64"]
    assert result["old"]["notes_lossy"] is True


def test_compare_refuses_changed_source_coordinates(tmp_path):
    old,_=pilot(tmp_path/"old")
    new,_=pilot(tmp_path/"new")
    path=new/"documents.jsonl"
    path.write_text(path.read_text().replace("abcdefghij", "ABCDEFGHIJ"))
    manifest=json.loads((new/"pilot_manifest.json").read_text())
    manifest["output_sha256"]["documents.jsonl"]=sha256(path.read_bytes()).hexdigest()
    (new/"pilot_manifest.json").write_text(json.dumps(manifest))
    result=compare_reviews(old,new,old/"review.csv",new/"review.csv")
    assert result["comparable"] is False
    assert result["documents"] == []
