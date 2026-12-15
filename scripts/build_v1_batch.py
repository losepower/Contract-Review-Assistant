"""Freeze twenty development inputs without supplying reference annotations."""
import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from contract_review.documents import load_json, read_pdf, make_chunks, save_json
from contract_review.retrieval import BM25, QUERIES

output = ROOT.parents[1] / 'outputs/course-v1-batch'
(output / 'inputs').mkdir(parents=True, exist_ok=True)
(output / 'seed').mkdir(exist_ok=True)
template_bytes = (ROOT / 'runs/V1-pilot/requests.json').read_bytes()
template = json.loads(template_bytes)
for name, sha in template['code_sha256'].items():
    assert hashlib.sha256((ROOT / 'contract_review' / name).read_bytes()).hexdigest() == sha, 'Do not silently change the frozen V1 parser/retriever.'
records = [r for r in load_json(ROOT / 'data/manifest.json')['records'] if r['split'] == 'dev']
assert len(records) == 20 and all(r['official_split'] == 'train' for r in records)
baseline = {(r['contract_id'], r['category']): r for r in map(json.loads, (ROOT / 'runs/B0-dev/predictions.jsonl').read_text(encoding='utf-8').splitlines())}
entries = []
for record in records:
    cid = record['contract_id']
    target = output / 'inputs' / f'{cid}.json'
    if cid == template['contract_id']:
        target.write_bytes(template_bytes)
    else:
        document = read_pdf(ROOT / record['pdf'])
        assert document['document_sha256'] == record['pdf_sha256']
        index = BM25(make_chunks(document, cid))
        data = copy.deepcopy(template)
        data.update(contract_id=cid, contract_title=record['title'], source_pdf=Path(record['pdf']).name,
                    document_sha256=record['pdf_sha256'])
        for request in data['requests']:
            category = request['category']
            chunks = index.search(QUERIES[category], top_k=5)
            assert set(c['chunk_id'] for c in chunks) == set(baseline[(cid, category)]['retrieved_chunk_ids'])
            request['chunks'] = chunks
            prefix = request['messages'][1]['content'].split('\nCONTRACT CHUNKS:\n', 1)[0]
            request['messages'][1]['content'] = prefix + '\nCONTRACT CHUNKS:\n' + json.dumps(chunks, ensure_ascii=False)
        # ASCII JSON encoding preserves the decoded source exactly, including rare
        # bilingual fragments, while keeping portable Windows input files ASCII.
        target.write_text(json.dumps(data, ensure_ascii=True, indent=2) + '\n', encoding='utf-8')
    entries.append({'contract_id': cid, 'title': record['title'], 'document_sha256': record['pdf_sha256'],
                    'input_file': f'inputs/{cid}.json', 'input_sha256': hashlib.sha256(target.read_bytes()).hexdigest()})
    print(cid, flush=True)
seed_source = ROOT / 'runs/V1-pilot/v1-result.json'
seed = load_json(seed_source)
seed_entry = next(r for r in entries if r['contract_id'] == seed['report']['contract_id'])
assert seed_entry['input_sha256'] == seed['input_sha256']
shutil.copy2(seed_source, output / 'seed' / (seed['report']['contract_id'] + '.json'))
for name in ('Run-V1.ps1', 'V1-Core.ps1'):
    shutil.copy2(ROOT.parents[1] / 'outputs/course-v1-pilot' / name, output / name)
save_json(output / 'batch-manifest.json', {'version': 'V1', 'prompt_version': 'v1.0', 'model': 'qwen3.8-27b',
    'scope': 'Twenty development contracts from the official training split; reserved test contracts are untouched.',
    'categories': list(QUERIES), 'contracts': entries, 'contract_count': 20, 'case_count': 60,
    'seed_description': 'One previously validated live pilot is reused only when input/model/document checksums match.',
    'code_sha256': {n: hashlib.sha256((output / n).read_bytes()).hexdigest() for n in ('Run-V1.ps1','V1-Core.ps1')}})
print('Prepared twenty frozen development inputs; one verified live pilot seed.')
