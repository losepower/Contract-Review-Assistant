"""Versioned V2 document context and bounded retrieval tool; no reference labels."""
import re
import time
from pathlib import Path

from pypdf import PdfReader

from .documents import make_chunks, normalize, read_pdf
from .retrieval import BM25

QUERIES_V2 = {
    'Governing Law': 'governing governed construed interpreted laws law jurisdiction state province',
    'Renewal Term': 'term renewal renew renewed extension extended successive additional periods continue thereafter until terminated',
    'Notice Period To Terminate Renewal': 'notice nonrenewal renewal extension expiry expiration prior days months continue thereafter until terminated',
}
TERM_QUERY = 'term duration initial renewal extended continue thereafter until terminated notice expiration'


def numbered_sections(raw: str) -> list[dict]:
    sections = []
    # A separator is required after a plain integer, so street addresses are not headings.
    pattern = r'(?m)^[ \t]*((?:\d+(?:\.\d+)+\.?|\d+[.)])\s+[A-Z][^\n]{1,70})[ \t]*$'
    for match in re.finditer(pattern, raw):
        prefix = normalize(raw[:match.start()])
        sections.append({'start': len(prefix) + bool(prefix), 'label': normalize(match.group(1))})
    for match in re.finditer(r'(?m)^[ \t]*(ARTICLE\s+[IVXLC\d]+[^\n]{0,65})[ \t]*$', raw):
        prefix = normalize(raw[:match.start()])
        sections.append({'start': len(prefix) + bool(prefix), 'label': normalize(match.group(1))})
    return sorted(sections, key=lambda s: s['start'])


def read_pdf_v2(path: Path) -> dict:
    start = time.perf_counter()
    document = read_pdf(path)
    reader = PdfReader(path, strict=False)
    for page, original in zip(document['pages'], reader.pages):
        page['sections'] = numbered_sections(original.extract_text() or '')
    document['parsing_latency_s'] = time.perf_counter() - start
    return document


def topic_bonus(category: str, text: str) -> float:
    value = text.lower()
    if category == 'Governing Law':
        return 4.0 * bool(re.search(r'govern(?:ed|ing)|construed.*laws', value))
    score = 3.0 * bool(re.search(r'renew|extend|extension', value))
    score += 4.0 * bool(re.search(r'continue.{0,70}thereafter.{0,60}until terminated', value))
    score += 2.0 * bool(re.search(r'(?:term|duration).{0,35}(?:agreement|renewal)|article\s+ii\s+term', value))
    if category == 'Notice Period To Terminate Renewal':
        score += 4.0 * bool(re.search(r'notice', value) and re.search(r'expir|renew|terminat|extend', value))
    if re.search(r'contract year.{0,30}shall mean', value) and not re.search(r'thereafter until terminated|renew', value):
        score -= 2.0
    return score


class ContractRetrievalTool:
    """Read-only: query one document, return bounded source chunks and a trace."""
    def __init__(self, document: dict, contract_id: str):
        self.document = document
        self.contract_id = contract_id
        self.chunks = make_chunks(document, contract_id, size=1800, overlap=350)
        page_sections = {p['page']: p.get('sections', []) for p in document['pages']}
        for chunk in self.chunks:
            chunk['chunk_id'] = chunk['chunk_id'].replace(':p', ':v2:p', 1)
            chunk['section_markers'] = page_sections[chunk['page']]
        self.index = BM25(self.chunks)

    def rank(self, category: str) -> list[dict]:
        hits = self.index.search(QUERIES_V2[category], top_k=max(1, len(self.chunks)))
        scored = [{**c, 'v2_score': c['score'] + topic_bonus(category, c['text'])} for c in hits]
        return sorted(scored, key=lambda c: (-c['v2_score'], c['page'], c['start']))

    def query(self, category: str, top_k: int = 5, include_neighbors: bool = True) -> tuple[dict, dict]:
        if category not in QUERIES_V2 or not isinstance(top_k, int) or not 1 <= top_k <= 5:
            raise ValueError('INVALID_TOOL_INPUT: unknown category or invalid top_k')
        start = time.perf_counter()
        ranked = self.rank(category)
        primary = ranked[:top_k]
        selected = {c['chunk_id']: c for c in primary}
        positions = {c['chunk_id']: i for i, c in enumerate(self.chunks)}

        def add(chunk):
            if chunk['chunk_id'] not in selected and len(selected) < 10 and sum(len(c['text']) for c in selected.values()) + len(chunk['text']) <= 12000:
                selected[chunk['chunk_id']] = chunk

        if category != 'Governing Law':
            term = self.index.search(TERM_QUERY, top_k=4)
            term = sorted(term, key=lambda c: -(c['score'] + topic_bonus('Renewal Term', c['text'])))
            for c in term[:2]:
                add(c)
            other = 'Renewal Term' if category == 'Notice Period To Terminate Renewal' else 'Notice Period To Terminate Renewal'
            for c in self.rank(other)[:2]:
                add(c)
        if include_neighbors:
            for seed in primary[:2]:
                i = positions[seed['chunk_id']]
                for neighbor in (i - 1, i + 1):
                    if 0 <= neighbor < len(self.chunks):
                        add(self.chunks[neighbor])
        context = sorted(selected.values(), key=lambda c: (c['page'], c['start']))
        result = {'retrieval_top5': primary, 'chunks': context}
        trace = {'tool': 'retrieve_contract', 'tool_version': '2.0', 'stage': 'offline_preparation',
                 'input': {'contract_id': self.contract_id, 'document_sha256': self.document['document_sha256'],
                           'category': category, 'top_k': top_k, 'include_neighbors': include_neighbors},
                 'output': {'primary_chunk_ids': [c['chunk_id'] for c in primary], 'context_chunk_ids': [c['chunk_id'] for c in context],
                            'context_characters': sum(len(c['text']) for c in context)},
                 'error': None, 'latency_s': time.perf_counter() - start}
        return result, trace
