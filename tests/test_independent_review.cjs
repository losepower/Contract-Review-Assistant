'use strict';
const assert=require('node:assert/strict'),path=require('node:path');
const R=require(path.join(__dirname,'../scripts/review_core.js'));
let checks=0;function check(value){assert.ok(value);checks++;}
const contract={contract_id:'synthetic',document_sha256:'a'.repeat(64),pages:[{page:1,text:'This agreement is governed by the laws of Delaware.'},{page:2,text:'This agreement renews for one additional period of seven months.'}]};
const meta={case_id:'synthetic:Governing Law',contract_id:'synthetic',document_sha256:contract.document_sha256,category:R.CATEGORIES[0]};
const set={review_set_id:'synthetic-only',manifest_sha256:'b'.repeat(64),rubric_version:'test',contracts:[contract],cases:[meta]};
const good={...R.blank(meta),clause_status:'present',agreement_scope:'target_agreement',extracted_value:'Delaware',physical_pages:'1',
 evidence_quote:'governed by the laws of Delaware.',notes:'Synthetic fixture only: allowlist comparison.',jurisdictions:'Delaware',
 policy_applicability:'applicable',policy_status:'no_flag',prior_exposure:'no',assistance_used:'no',peer_discussion:'no',review_complete:true};
check(R.validate(good,meta,contract).length===0);
check(!R.blank(meta).review_complete&&R.blank(meta).clause_status==='');
assert.deepEqual(R.pages('1, 2-4, 3',4),[1,2,3,4]);checks++;
for(const pages of ['0','2-1','1-5','1,,2','1.5','1;2','999999999999999999999']){assert.throws(()=>R.pages(pages,4));checks++;}
check(R.validate({...good,evidence_quote:'Invented quotation.'},meta,contract).some(x=>x.includes('does not match')));
check(R.validate({...good,physical_pages:'2'},meta,contract).some(x=>x.includes('does not match')));
check(R.validate({...good,evidence_quote:'Different PDF transcription.',manual_evidence_verified:true,manual_evidence_reason:'Checked the original PDF punctuation.'},meta,contract).length===0);
check(R.validate({...good,evidence_quote:'Different PDF transcription.',manual_evidence_verified:true,manual_evidence_reason:''},meta,contract).length>0);
check(R.validate({...good,agreement_scope:'separate_agreement'},meta,contract).length>0);
const absent={...R.blank(meta),clause_status:'absent',agreement_scope:'not_applicable',physical_pages:'1-2',full_contract_checked:true,
 notes:'Synthetic fixture: checked both pages and relevant headings.',policy_applicability:'not_applicable',policy_status:'not_applicable',prior_exposure:'no',assistance_used:'no',peer_discussion:'no',review_complete:true};
check(R.validate(absent,meta,contract).length===0);
check(R.validate({...absent,physical_pages:'1'},meta,contract).length>0);
check(R.validate({...absent,policy_status:'no_flag'},meta,contract).length>0);
check(R.validate({...absent,jurisdictions:'A stale earlier value'},meta,contract).length>0);
check(R.validate({...good,clause_status:'ambiguous',jurisdictions:'',policy_status:'no_flag'},meta,contract).length>0);
check(R.validate({...good,policy_applicability:'not_applicable'},meta,contract).length>0);
const exportData={review_set_id:set.review_set_id,manifest_sha256:set.manifest_sha256,rubric_version:set.rubric_version,reviewer_slot:'A',reviewer_id:'SYNTHETIC_TEST_ONLY',independent_work_attestation:true,annotations:[good]};
check(R.validateImport(exportData,set,'A').size===1);
for(const changed of [{...exportData,reviewer_slot:'B'},{...exportData,manifest_sha256:'wrong'},{...exportData,annotations:[{...good,document_sha256:'wrong'}]},{...exportData,annotations:[good,good]}]){assert.throws(()=>R.validateImport(changed,set,'A'));checks++;}
check(R.summarize(exportData,set).eligible_independent_cases===1);
for(const row of [{...good,prior_exposure:'yes'},{...good,prior_exposure:'not_sure'},{...good,assistance_used:'yes'},{...good,peer_discussion:'yes'},{...good,review_complete:false},{...good,evidence_quote:'Invented'}]){
 check(R.summarize({...exportData,annotations:[row]},set).eligible_independent_cases===0);
}
check(R.summarize({...exportData,independent_work_attestation:false},set).eligible_independent_cases===0);
check(R.summarize(exportData,set).independent_human_gold===false&&R.summarize(exportData,set).adjudicated===false);
const assisted=R.summarize({...exportData,review_mode:'independent'}, {...set,review_mode:'assisted'});
check(assisted.completed_cases===1&&assisted.eligible_independent_cases===0);
check(assisted.review_mode==='assisted'&&assisted.annotation_origin==='ai_assisted_shared_draft');
check(assisted.annotations[0].eligible_for_independent_agreement===false&&assisted.annotations[0].annotation_origin==='ai_assisted_shared_draft');
const nm={...meta,case_id:'synthetic:'+R.CATEGORIES[2],category:R.CATEGORIES[2]},nc={...contract,pages:[{page:1,text:'After the initial term the agreement continues until terminated on twenty-seven (27) days prior written notice.'}]};
const notice={...R.blank(nm),clause_status:'present',agreement_scope:'target_agreement',extracted_value:'Twenty-seven days to end continuation.',physical_pages:'1',evidence_quote:nc.pages[0].text,
 duration_state:'known',duration_value:'27',duration_unit:'day',notice_event:'end_indefinite_continuation',notice_relation:'exact',temporal_qualifier:'prior',
 policy_applicability:'not_applicable',policy_status:'not_applicable',notes:'Synthetic notice, outside the nonrenewal-only policy.',prior_exposure:'no',assistance_used:'no',peer_discussion:'no',review_complete:true};
check(R.validate(notice,nm,nc).length===0);
check(R.validate({...notice,duration_value:''},nm,nc).length>0);
check(R.validate({...notice,notice_event:'general_termination'},nm,nc).length>0);
check(R.validate({...notice,temporal_qualifier:'within'},nm,nc).length>0);
const rm={...meta,case_id:'synthetic:'+R.CATEGORIES[1],category:R.CATEGORIES[1]},renewal={...R.blank(rm),clause_status:'present',agreement_scope:'target_agreement',extracted_value:'One additional seven-month period.',physical_pages:'2',evidence_quote:contract.pages[1].text,
 continuation_kind:'fixed_periodic',duration_state:'known',duration_value:'7',duration_unit:'month',automatic_renewal:'unknown',renewal_limit:'one_additional',max_renewals:'1',
 policy_applicability:'applicable',policy_status:'no_flag',notes:'Synthetic fixed renewal below twelve months.',prior_exposure:'no',assistance_used:'no',peer_discussion:'no',review_complete:true};
check(R.validate(renewal,rm,contract).length===0);
check(R.validate({...renewal,max_renewals:'4'},rm,contract).length>0);
check(R.validate({...renewal,continuation_kind:'indefinite'},rm,contract).length>0);
console.log('Independent-review core: '+checks+' checks passed. Synthetic fixtures only; no human labels generated.');
