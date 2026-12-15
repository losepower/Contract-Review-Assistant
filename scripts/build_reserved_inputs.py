"""Freeze inference choices, then prepare reserved inputs without reading reference labels."""
import copy
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from build_v21_batch import ROOT, messages
from contract_review.baseline import review_pdf
from contract_review.documents import load_json, make_chunks, save_json
from contract_review.retrieval import BM25, QUERIES
from contract_review.retrieval_v2 import ContractRetrievalTool, read_pdf_v2
from contract_review.schema import CATEGORIES


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def build(output):
 output.mkdir(parents=True,exist_ok=True)
 manifest=load_json(ROOT/'data/manifest.json')
 records=[r for r in manifest['records'] if r['split']=='eval_reserved']
 dev={r['contract_id'] for r in manifest['records'] if r['split']=='dev'}
 assert len(records)==20 and all(r['official_split']=='test' for r in records) and not(dev&{r['contract_id'] for r in records})
 template=load_json(ROOT/'runs/V1-pilot/requests.json')
 for name,expected in template['code_sha256'].items():assert sha(ROOT/'contract_review'/name)==expected
 # Demonstrate the existing V2.1 prompt factory is unchanged on development inputs, before touching reserved text.
 sample=load_json(ROOT/'tools/v21-batch'/load_json(ROOT/'tools/v21-batch/batch-manifest.json')['contracts'][0]['input_file'])
 for request in sample['requests']:
  identity={'title':sample['contract_title'],'contract_id':sample['contract_id'],'first_page_excerpt':load_json(ROOT/'data/processed'/f"{sample['contract_id']}.json")['pages'][0]['text'][:1000]}
  chunks=[{k:c[k] for k in ('chunk_id','page','section','text')} for c in request['chunks']]
  assert messages(request['category'],identity,chunks)==request['messages']
 code_names=['contract_review/baseline.py','contract_review/documents.py','contract_review/retrieval.py','contract_review/retrieval_v2.py','contract_review/schema.py',
  'scripts/build_v21_batch.py','scripts/build_v2_batch.py','scripts/build_reserved_inputs.py','requirements.txt','config/policy.json']
 freeze={'freeze_version':'reserved-evaluation-v1','frozen_at_utc':datetime.now(timezone.utc).isoformat(),
  'versions':['B0','V1','V2.1'],'model':'qwen3.8-27b','temperature':0,'thinking':False,'maximum_model_attempts_per_category':2,
  'reference_file_sha256':sha(ROOT/'data/gold/eval_reserved.jsonl'),'dataset_manifest_sha256':sha(ROOT/'data/manifest.json'),
  'source_code_sha256':{name:sha(ROOT/name) for name in code_names},
  'V1_prompt_template_sha256':sha(ROOT/'runs/V1-pilot/requests.json'),
  'V1_validator_sha256':sha(output/'V1/V1-Core.ps1'),'V21_validator_sha256':sha(output/'V21/V2-Core.ps1'),
  'V21_policy_sha256':sha(output/'V21/company-rules.json'),
  'boundary':'Created before reserved PDF preprocessing and B0 execution. No reserved reference values are read by this builder. No inference tuning after test results; retain failures.',
  'comparison_scope':'Same twenty reserved official-test contracts, sixty categories per version. B0 local reports; fresh V1 and V2.1 model calls.'}
 save_json(output/'evaluation-freeze.json',freeze);save_json(ROOT/'config/final-evaluation-freeze.json',freeze)
 policy=load_json(ROOT/'config/policy.json');catalog=load_json(output/'V21/company-rules.json')
 prepared=ROOT/'runs/reserved-preparation';(prepared/'B0-reports').mkdir(parents=True,exist_ok=True)
 retrieval_b0={};stage_entries={'V1':[],'V21':[]}
 for record in records:
  cid=record['contract_id'];assert sha(ROOT/record['pdf'])==record['pdf_sha256']
  # No reference/gold object is passed to any parsing, retrieval or extraction function.
  baseline,retrieved,document=review_pdf(ROOT/record['pdf'],policy,cid)
  save_json(prepared/'B0-reports'/f'{cid}.json',baseline.model_dump(mode='json'));retrieval_b0[cid]=retrieved
  v1=copy.deepcopy(template)
  v1.update(split='evaluation_reserved',contract_id=cid,contract_title=record['title'],source_pdf=Path(record['pdf']).name,document_sha256=record['pdf_sha256'])
  index=BM25(make_chunks(document,cid))
  for q in v1['requests']:
   chunks=index.search(QUERIES[q['category']],top_k=5);q['chunks']=chunks
   prefix=q['messages'][1]['content'].split('\nCONTRACT CHUNKS:\n',1)[0]
   q['messages'][1]['content']=prefix+'\nCONTRACT CHUNKS:\n'+json.dumps(chunks,ensure_ascii=False)
  doc2=read_pdf_v2(ROOT/record['pdf']);assert doc2['document_sha256']==record['pdf_sha256']
  tool=ContractRetrievalTool(doc2,cid);requests=[];traces=[]
  for category in CATEGORIES:
   result,trace=tool.query(category);traces.append(trace)
   identity={'title':record['title'],'contract_id':cid,'first_page_excerpt':doc2['pages'][0]['text'][:1000]}
   chunks=[{k:c[k] for k in ('chunk_id','page','section','text')} for c in result['chunks']]
   requests.append({'category':category,**result,'messages':messages(category,identity,chunks)})
  v21={'version':'V2','prompt_version':'v2.1','split':'evaluation_reserved','contract_id':cid,'contract_title':record['title'],
   'source_pdf':Path(record['pdf']).name,'document_sha256':record['pdf_sha256'],'policy':catalog,'requests':requests,
   'preparation_tool_calls':traces,'parsing_latency_s':doc2['parsing_latency_s'],
   'retrieval':'Frozen V2.1 bounded retrieval. Primary top-five and generation pack remain separate.',
   'code_sha256':{n:sha(ROOT/'contract_review'/n) for n in ('retrieval_v2.py','documents.py','retrieval.py')}}
  for stage,data in [('V1',v1),('V21',v21)]:
   path=output/stage/'inputs'/f'{cid}.json';path.parent.mkdir(exist_ok=True)
   path.write_text(json.dumps(data,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
   stage_entries[stage].append({'contract_id':cid,'title':record['title'],'document_sha256':record['pdf_sha256'],'input_file':f'inputs/{cid}.json','input_sha256':sha(path)})
  print(cid,flush=True)
 save_json(prepared/'B0-retrieved.json',retrieval_b0)
 for stage in ('V1','V21'):
  names=('Run-V1.ps1','V1-Core.ps1') if stage=='V1' else ('Run-V2.ps1','V2-Core.ps1','Test-V2.ps1','company-rules.json')
  save_json(output/stage/'batch-manifest.json',{'version':'V1' if stage=='V1' else 'V2','prompt_version':'v1.0' if stage=='V1' else 'v2.1',
   'model':'qwen3.8-27b','contract_count':20,'case_count':60,'categories':list(CATEGORIES),'contracts':stage_entries[stage],
   'scope':'Reserved evaluation after the frozen configuration; no development seeds or reference labels in prompts.',
   'code_sha256':{name:sha(output/stage/name) for name in names}})
 plan={'version':'reserved-evaluation-v1','model':'qwen3.8-27b','contracts':20,'category_cases_per_version':60,'live_versions':['V1','V21'],
  'minimum_fresh_model_calls':120,'maximum_model_calls_with_repairs':240,'freeze_sha256':sha(output/'evaluation-freeze.json'),
  'stage_manifest_sha256':{s:sha(output/s/'batch-manifest.json') for s in ('V1','V21')},
  'wrapper_sha256':{p.relative_to(output).as_posix():sha(p) for p in [output/'Run-Reserved.ps1',output/'V1/Run-Batch.ps1',output/'V21/Run-Batch.ps1']},
  'B0_report_sha256':{r['contract_id']:sha(prepared/'B0-reports'/f"{r['contract_id']}.json") for r in records},
  'no_model_calls_made':True,'reserved_labels_read_by_builder':False}
 save_json(output/'evaluation-manifest.json',plan);save_json(prepared/'evaluation-manifest.json',plan)
 print('Reserved inputs and unscored B0 reports prepared after freeze. No reference values or heldout scores inspected; no model calls.')


if __name__=='__main__':build(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'tools/reserved-evaluation')
