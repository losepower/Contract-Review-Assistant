"""Conservative regex extraction and a synthetic company playbook.

This is deliberately a simple, imperfect B0. It has no access to gold labels.
"""
import re
import time
from pathlib import Path

from .documents import make_chunks, normalize, read_pdf
from .retrieval import BM25, QUERIES
from .schema import CATEGORIES, Evidence, Finding, ReviewReport

SIGNALS = {
    "Governing Law": re.compile(r"govern(?:ed|ing)|construed|laws? of", re.I),
    "Renewal Term": re.compile(r"renew\w*|successive|automatic\w* extend", re.I),
    "Notice Period To Terminate Renewal": re.compile(r"\bnotice\b", re.I),
}
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
           "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12,
           "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
           "forty-five": 45, "sixty": 60, "ninety": 90}
DURATION = re.compile(r"\b(?P<n>\d+|" + "|".join(sorted(NUMBERS, key=len, reverse=True)) +
                      r")(?:\s*\(\s*(?P<digits>\d+)\s*\))?[\s-]*(?P<u>days?|months?|years?)\b", re.I)
JURISDICTION = re.compile(
    r"laws?\s+of\s+(?:the\s+)?(?:(?:state|commonwealth|province)\s+of\s+)?"
    r"(?P<law>[A-Za-z][A-Za-z .'-]{1,65}?)(?=[,;:.\n]|\s+(?:without|excluding|and|as|shall|applicable|including|except|in|regardless|with|to)\b|$)", re.I)


def durations(text: str) -> list[tuple[float, str]]:
    values = []
    for match in DURATION.finditer(text):
        word = match["n"].lower()
        value = int(word) if word.isdigit() else NUMBERS[word]
        if match["digits"] and int(match["digits"]) != value:
            continue
        if value > 0:
            values.append((float(value), match["u"].lower().rstrip("s")))
    return list(dict.fromkeys(values))


def candidate(category: str, retrieved: list[dict]) -> tuple[dict | None, str]:
    for chunk in retrieved:
        text = chunk["text"]
        for signal in SIGNALS[category].finditer(text):
            # A short source window around a signal. B0 does not resolve cross-references.
            left = max(0, text.rfind(". ", 0, signal.start()) + 2)
            if left == 1:
                left = 0
            left = max(left, signal.start() - 180)
            stop = text.find(". ", signal.end())
            right = min(len(text), signal.end() + 650) if stop == -1 else min(stop + 1, signal.end() + 650)
            quote = text[left:right].strip()
            if category == "Notice Period To Terminate Renewal":
                # A notice for breach or general termination is not necessarily nonrenewal.
                if not re.search(r"renew\w*|expir\w*", quote, re.I):
                    continue
            if quote:
                return chunk, quote
    return None, ""


def extract(category: str, quote: str) -> tuple[dict, bool]:
    if category == "Governing Law":
        matches = list(dict.fromkeys(normalize(m["law"]).strip(" .") for m in JURISDICTION.finditer(quote)))
        return {"jurisdiction": matches[0] if len(matches) == 1 else None}, len(matches) == 1
    ds = durations(quote)
    auto = bool(re.search(r"automatic\w*\s+(?:be\s+)?renew|renew\w*\s+automatic", quote, re.I))
    attrs = {"duration_value": ds[0][0] if len(ds) == 1 else None,
             "duration_unit": ds[0][1] if len(ds) == 1 else None}
    if category == "Renewal Term":
        attrs["automatic_renewal"] = True if auto else None
    return attrs, len(ds) == 1


def apply_policy(category: str, attrs: dict, policy: dict) -> tuple[str, list[str], str]:
    if category == "Governing Law":
        value = attrs.get("jurisdiction")
        if not value:
            return "unknown", [], "Jurisdiction could not be extracted unambiguously."
        # B0 only compares an extracted phrase, without jurisdiction alias resolution.
        flagged = value.casefold() not in [v.casefold() for v in policy["allowed_jurisdictions"]]
        return ("flagged", ["GOV-01"], "Outside the fictional company allowlist.") if flagged else ("no_flag", [], "Within the fictional company allowlist.")
    value, unit = attrs.get("duration_value"), attrs.get("duration_unit")
    if value is None or unit is None:
        return "unknown", [], "A single unambiguous duration was not extracted."
    if category == "Renewal Term":
        if unit not in ("month", "year"):
            return "unknown", [], "Day-based renewal needs manual interpretation."
        flagged = value * (12 if unit == "year" else 1) > policy["max_renewal_months"]
        rule = "RENEW-01"
    else:
        if unit != "day":
            return "unknown", [], "Calendar months/years are not approximated as a fixed number of days."
        flagged = value > policy["max_nonrenewal_notice_days"]
        rule = "NOTICE-01"
    return ("flagged", [rule], "Exceeds the fictional company threshold.") if flagged else ("no_flag", [], "Within the fictional company threshold.")


def review_document(document: dict, contract_id: str, source_pdf: str, policy: dict) -> tuple[ReviewReport, dict]:
    start = time.perf_counter()
    chunks = make_chunks(document, contract_id)
    index = BM25(chunks)
    findings, retrieval = [], {}
    pages = {p["page"]: p["text"] for p in document["pages"]}
    sections = {p["page"]: p.get("sections", []) for p in document["pages"]}
    for category in CATEGORIES:
        retrieved = index.search(QUERIES[category])
        retrieval[category] = retrieved
        chunk, quote = candidate(category, retrieved)
        if chunk is None:
            findings.append(Finding(category=category, status="not_found", attributes={}, evidence=[],
                                    triggered_rules=[], policy_status="unknown",
                                    reason="B0 found no supported candidate. This does not establish clause absence."))
            continue
        attributes, unambiguous = extract(category, quote)
        policy_status, rules, reason = apply_policy(category, attributes, policy)
        verified = quote in pages[chunk["page"]] and quote in chunk["text"]
        if not verified:
            raise ValueError("Citation is not a literal substring of its page and chunk")
        quote_start = chunk["start"] + chunk["text"].find(quote)
        prior_headings = [s for s in sections[chunk["page"]] if s["start"] <= quote_start]
        quote_section = prior_headings[-1]["label"] if prior_headings else None
        findings.append(Finding(category=category, status="present" if unambiguous else "ambiguous",
                                attributes=attributes, evidence=[Evidence(chunk_id=chunk["chunk_id"],
                                page=chunk["page"], section=quote_section, quote=quote, citation_verified=True)],
                                triggered_rules=rules if unambiguous else [],
                                policy_status=policy_status if unambiguous else "unknown", reason=reason))
    unresolved = any(f.status != "present" or f.policy_status == "unknown" for f in findings)
    report = ReviewReport(contract_id=contract_id, source_pdf=source_pdf,
                          document_sha256=document["document_sha256"], policy_version=policy["version"],
                          findings=findings, review_status="incomplete" if unresolved else "complete_within_scope",
                          recommendation="manual_review" if unresolved else "negotiate" if any(f.triggered_rules for f in findings) else "no_flag_within_scope",
                          latency_s=time.perf_counter() - start,
                          limitations=["B0 regex baseline, not an LLM system.",
                                       "Three categories only; no determination of enforceability.",
                                       "Citation existence is checked; semantic support needs evaluation.",
                                       "Unknown, missing or conflicting values require human review."])
    return report, retrieval


def review_pdf(path: Path, policy: dict, contract_id: str | None = None) -> tuple[ReviewReport, dict, dict]:
    start = time.perf_counter()
    document = read_pdf(path)
    contract_id = contract_id or document["document_sha256"][:12]
    report, retrieved = review_document(document, contract_id, path.name, policy)
    report.latency_s = time.perf_counter() - start
    return report, retrieved, document
