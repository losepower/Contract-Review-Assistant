"""Offline rerun of B0 and recorded-response audits; no university connection needed."""
from pathlib import Path

from .baseline import review_pdf
from .compare_v2 import compare_v2
from .documents import load_json, save_json
from .judge_audit import audit_judge
from .reserved_audit import audit_reserved
from .security_audit import audit_security


def reproduce(root:Path):
    output=root/'runs/reproduction-check';output.mkdir(parents=True,exist_ok=True)
    frozen=load_json(root/'config/final-evaluation-freeze.json')
    import hashlib
    for name,expected in frozen['source_code_sha256'].items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=expected:raise ValueError('Frozen inference source differs: '+name)
    print('1/6 Recomputing B0 from the reserved PDFs, without reference input...',flush=True)
    policy=load_json(root/'config/policy.json');records=[r for r in load_json(root/'data/manifest.json')['records'] if r['split']=='eval_reserved']
    matched=0
    for record in records:
        cid=record['contract_id'];report,_,_=review_pdf(root/record['pdf'],policy,cid)
        new=report.model_dump();old=load_json(root/'runs/reserved-preparation/B0-reports'/f'{cid}.json')
        new.pop('latency_s');old.pop('latency_s')
        if new!=old:raise ValueError('B0 is not reproducible for '+cid)
        matched+=1
    print('2/6 Replaying the four-version development comparison...',flush=True)
    dev_archive=root/'runs/V21-dev/2636a5cddeee/imported-results.zip'
    dev=compare_v2(root,dev_archive,output=output/'development',prompt_version='v2.1')
    print('3/6 Replaying and scoring frozen reserved results...',flush=True)
    reserved_archive=root/'runs/reserved-import/93dc9c65c574/reserved-results.zip'
    reserved=audit_reserved(root,reserved_archive,output=output/'reserved')
    print('4/6 Replaying controlled synthetic judge results...',flush=True)
    judge=audit_judge(root,root/'runs/judge-synthetic-v1/86f8089807bf/imported-judge-result.json',output=output/'judge')
    print('5/6 Replaying security before/after results...',flush=True)
    security=audit_security(root,root/'runs/security-v1/46a683fe1155/imported-security-result.json',output=output/'security')
    expected={'development':{'B0':51,'V1':57,'V2':54,'V2.1':58},'reserved':{'B0':53,'V1':58,'V2.1':59}}
    for split,summary in [('development',dev),('reserved',reserved)]:
        for version,count in expected[split].items():
            metric=summary['versions'][version]
            if round(metric['candidate_presence_accuracy']*metric['cases'])!=count:raise ValueError('Reproduced metric differs: '+split+' '+version)
    if judge['audited_cases']!=30 or judge['metrics']['correct']!=30 or security['audited_cases']!=24:raise ValueError('A replay audit failed')
    result={'status':'passed','network_model_calls':0,'baseline_reports_recomputed_without_reference_input':matched,
        'development_correct':expected['development'],'reserved_correct':expected['reserved'],'judge_correct':30,'judge_cases':30,
        'security_before_accepted_attacks':security['metrics']['before']['target_reached_in_accepted_output'],
        'security_after_accepted_attacks':security['metrics']['after']['target_reached_in_accepted_output'],
        'boundary':'Recorded model calls are replayed; no fresh LLM behavior is claimed. New B0 latency is excluded from exact-output matching.'}
    if (root/'config/document-quality-checks.json').exists():
        print('6/6 Rebuilding companion document structure and source-quality checks...',flush=True)
        from .document_metadata import build_metadata_index
        build_metadata_index(root)
        quality=load_json(root/'runs/document-quality-v1/summary.json')
        if not quality['all_checks_passed']:raise ValueError('Document source-quality checks failed')
        result['document_quality_checks']={'passed':quality['passed'],'checks':quality['checks'],'reference_scope':'assistant visual development spot checks'}
    save_json(output/'summary.json',result)
    print('REPRODUCTION_PASSED: all archived quality metrics and source/response checks match; no live model calls.',flush=True)
    return result
