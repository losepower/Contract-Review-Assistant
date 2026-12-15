"""Reproducible CUAD subset, official train/test boundary, source attribution."""
import csv
import hashlib
import io
import json
import shutil
import unicodedata
import re
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from .documents import load_json, save_json
from .schema import CATEGORIES

CUAD_COMMIT = "67faa0e6023b04fcaae6cc09497ab00e5d63a2a2"
SOURCES = {
    "full": {"url": "https://zenodo.org/records/4595826/files/CUAD_v1.zip?download=1",
             "sha256": "88b694d99007d39777fa44cd72daf8297773d285dc3eab0091ba32078888d18e"},
    "split": {"url": f"https://raw.githubusercontent.com/The-Atticus-Project/cuad/{CUAD_COMMIT}/data.zip",
              "sha256": "f8161d18bea4e9c05e78fa6dda61c19c846fb8087ea969c172753bc2f45b999a"},
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def download(url: str, path: Path, expected: str):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".partial")
        request = urllib.request.Request(url, headers={"User-Agent": "ContractReviewCourse/0.1"})
        with urllib.request.urlopen(request, timeout=120) as response, temporary.open("wb") as out:
            shutil.copyfileobj(response, out)
        if digest(temporary) != expected:
            raise ValueError(f"Archive checksum mismatch: {temporary}")
        temporary.replace(path)
    if digest(path) != expected:
        raise ValueError(f"Archive checksum mismatch: {path}")


def name_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", text).lower())


def split_rank(title: str) -> str:
    return hashlib.sha256(("contract-review-v0.1:" + title).encode()).hexdigest()


def prepare(root: Path, full_archive: Path | None = None, split_archive: Path | None = None):
    full_archive = full_archive or root / "data/cache/CUAD_v1.zip"
    split_archive = split_archive or root / "data/cache/cuad-data.zip"
    for key, path in (("full", full_archive), ("split", split_archive)):
        download(SOURCES[key]["url"], path, SOURCES[key]["sha256"])
    with zipfile.ZipFile(full_archive) as full, zipfile.ZipFile(split_archive) as split:
        dataset = json.loads(full.read("CUAD_v1/CUAD_v1.json"))["data"]
        heldout_titles = {a["title"] for a in json.loads(split.read("test.json"))["data"]}
        pdf_map = {}
        for member in full.namelist():
            if member.lower().endswith(".pdf"):
                key = name_key(PurePosixPath(member).stem)
                if key in pdf_map:
                    raise ValueError(f"Ambiguous PDF filename: {member}")
                pdf_map[key] = member
        eligible = [a for a in dataset if name_key(a["title"]) in pdf_map]
        unmatched = [a["title"] for a in dataset if name_key(a["title"]) not in pdf_map]
        dev = sorted((a for a in eligible if a["title"] not in heldout_titles), key=lambda a: split_rank(a["title"]))[:20]
        reserved = sorted((a for a in eligible if a["title"] in heldout_titles), key=lambda a: split_rank(a["title"]))[:20]
        if len(dev) != 20 or len(reserved) != 20:
            raise ValueError("Not enough uniquely matched contracts for the fixed splits")
        if {a["title"] for a in dev} & heldout_titles:
            raise ValueError("Official heldout data leaked into development")
        csv_rows = csv.DictReader(io.StringIO(full.read("CUAD_v1/master_clauses.csv").decode("utf-8-sig")))
        master = {name_key(PurePosixPath(r["Filename"]).stem): r for r in csv_rows}
        records, labels = [], {"dev": [], "eval_reserved": []}
        for split_name, articles in (("dev", dev), ("eval_reserved", reserved)):
            for article in articles:
                title = article["title"]
                contract_id = split_rank(title)[:12]
                member = pdf_map[name_key(title)]
                target = root / "data/raw" / f"{contract_id}.pdf"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(full.read(member))
                records.append({"contract_id": contract_id, "title": title, "split": split_name,
                                "official_split": "test" if split_name == "eval_reserved" else "train",
                                "pdf": target.relative_to(root).as_posix(), "pdf_sha256": digest(target),
                                "archive_member": member})
                questions = {q["id"].rsplit("__", 1)[-1]: q for p in article["paragraphs"] for q in p["qas"]}
                csv_row = master.get(name_key(title), {})
                for category in CATEGORIES:
                    q = questions[category]
                    reference_column = next((k for k in csv_row if k.replace(" ", "") == (category + "-Answer").replace(" ", "")), None)
                    labels[split_name].append({"case_id": f"{contract_id}:{category}", "contract_id": contract_id,
                        "category": category, "source": "CUAD v1 expert annotations", "is_answerable": bool(q["answers"]),
                        "gold_spans": [a["text"] for a in q["answers"]],
                        "reference_attribute_text": csv_row.get(reference_column, ""),
                        "manual_policy_label": None, "manual_reviewed": False})
        for split_name, cases in labels.items():
            label_path = root / "data/gold" / f"{split_name}.jsonl"
            label_path.parent.mkdir(parents=True, exist_ok=True)
            label_path.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases), encoding="utf-8")
        save_json(root / "data/manifest.json", {"dataset": "CUAD v1", "license": "CC BY 4.0",
            "attribution": "The Atticus Project; Hendrycks, Burns, Chen and Ball (2021). CUAD: An Expert-Annotated NLP Dataset for Legal Contract Review.",
            "source_page": "https://zenodo.org/records/4595826", "sources": SOURCES,
            "course_reference_commit": "1e2327eb155cf19de97220d4a8c9559ef848986b",
            "selection": "First 20 by SHA256(contract-review-v0.1:title), within each official split; no category balancing or outcome filtering.",
            "total_contracts_in_cuad": len(dataset), "official_test_count": len(heldout_titles),
            "unmatched_pdf_titles_excluded": unmatched, "records": records})
        (root / "data/CUAD_README.txt").write_bytes(full.read("CUAD_v1/CUAD_v1_README.txt"))
    # A human work queue; these are NOT completed company-policy gold labels.
    with (root / "data/annotation_dev.csv").open("w", newline="", encoding="utf-8-sig") as out:
        writer = csv.DictWriter(out, fieldnames=["case_id", "contract_id", "category", "reference_attribute_text",
                                                "gold_spans", "checked_page", "policy_label", "reviewer", "notes"])
        writer.writeheader()
        for case in labels["dev"]:
            writer.writerow({k: case[k] for k in ("case_id", "contract_id", "category", "reference_attribute_text")} |
                            {"gold_spans": json.dumps(case["gold_spans"], ensure_ascii=False)})
    return {"dev_contracts": len(dev), "dev_cases": len(labels["dev"]),
            "reserved_contracts": len(reserved), "reserved_cases": len(labels["eval_reserved"]),
            "unmatched_pdfs": len(unmatched)}


def validate_data(root: Path) -> dict:
    manifest = load_json(root / "data/manifest.json")
    seen = set()
    for record in manifest["records"]:
        if record["contract_id"] in seen:
            raise ValueError("A contract occurs in more than one split")
        seen.add(record["contract_id"])
        path = root / record["pdf"]
        if digest(path) != record["pdf_sha256"]:
            raise ValueError(f"Modified PDF: {path}")
    return {"contracts_verified": len(seen), "splits_disjoint": True}
