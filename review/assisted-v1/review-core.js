/* Shared browser/Node validation. No model calls, reference labels or predictions. */
(function(root) {
'use strict';
const CATEGORIES=['Governing Law','Renewal Term','Notice Period To Terminate Renewal'];
const textFields=['clause_status','agreement_scope','extracted_value','physical_pages','evidence_quote','notes',
 'jurisdictions','continuation_kind','duration_state','duration_value','duration_unit','automatic_renewal',
 'renewal_limit','max_renewals','notice_event','notice_relation','temporal_qualifier','policy_applicability','policy_status',
 'prior_exposure','assistance_used','peer_discussion','manual_evidence_reason'];
const boolFields=['full_contract_checked','manual_evidence_verified','review_complete'];
const choices={clause_status:['present','absent','ambiguous','unreadable'],
 agreement_scope:['target_agreement','attached_addendum','separate_agreement','unclear','not_applicable'],
 continuation_kind:['fixed_periodic','indefinite','unknown','not_applicable'],
 duration_state:['known','unquantified','unresolved','not_applicable'], duration_unit:['day','month','year'],
 automatic_renewal:['yes','no','unknown','not_applicable'],renewal_limit:['one_additional','limited_count','unlimited','unspecified','not_applicable'],
 notice_event:['nonrenewal','renewal_option','end_indefinite_continuation','general_termination','unknown','not_applicable'],
 notice_relation:['at_least','exact','within','other','unknown','not_applicable'],
 policy_applicability:['applicable','not_applicable','uncertain'],policy_status:['flag','no_flag','unknown','not_applicable'],
 prior_exposure:['no','yes','not_sure'],assistance_used:['no','yes'],peer_discussion:['no','yes']};
function blank(meta) {
 const row={case_id:meta.case_id,contract_id:meta.contract_id,document_sha256:meta.document_sha256};
 textFields.forEach(k=>row[k]='');boolFields.forEach(k=>row[k]=false);return row;
}
function pages(value,max) {
 if(typeof value!=='string'||!value.trim())return [];
 if(!/^\s*\d+(?:\s*-\s*\d+)?(?:\s*,\s*\d+(?:\s*-\s*\d+)?)*\s*$/.test(value))throw Error('Use page numbers or ranges, for example 2, 4-6.');
 const result=new Set();
 for(const part of value.split(',')) {
  const bits=part.split('-').map(x=>Number(x.trim()));const a=bits[0],b=bits[1]??a;
  if(!Number.isInteger(a)||!Number.isInteger(b)||a<1||b<a||b>max)throw Error('Page range must stay within physical pages 1-'+max+'.');
  for(let n=a;n<=b;n++)result.add(n);
 }
 return [...result].sort((a,b)=>a-b);
}
const normalize=v=>String(v??'').replace(/\s+/g,' ').trim();
function evidenceMatch(row,contract,checked) {
 const quote=normalize(row.evidence_quote);
 return !!quote&&checked.some(n=>normalize(contract.pages[n-1].text).includes(quote));
}
function validate(row,meta,contract) {
 const errors=[];const need=(condition,message)=>{if(!condition)errors.push(message);};
 for(const name of textFields)need(typeof row[name]==='string','Invalid text field: '+name);
 for(const name of boolFields)need(typeof row[name]==='boolean','Invalid checkbox: '+name);
 if(errors.length)return errors;
 for(const k of ['clause_status','agreement_scope','policy_applicability','policy_status','prior_exposure','assistance_used','peer_discussion'])
  need(choices[k].includes(row[k]),'Choose '+k.replaceAll('_',' ')+'.');
 need(row.case_id===meta.case_id&&row.contract_id===meta.contract_id&&row.document_sha256===meta.document_sha256,'Case identity or source checksum mismatch.');
 let checked=[];try{checked=pages(row.physical_pages,contract.pages.length);}catch(e){errors.push(e.message);}
 need(checked.length>0,'Record the physical pages you checked.');
 need(row.notes.trim().length>=8,'Explain the policy outcome, uncertainty, or search in English.');
 const asserted=row.clause_status==='present', ambiguous=row.clause_status==='ambiguous';
 if(!asserted) {
  const attrs=['jurisdictions','continuation_kind','duration_state','duration_value','duration_unit','automatic_renewal','renewal_limit','max_renewals','notice_event','notice_relation','temporal_qualifier'];
  need(attrs.every(k=>row[k]===''),'Leave structured category attributes blank unless the clause is present; describe uncertainty or excluded material in the value/notes fields.');
 }
 if(asserted||ambiguous) {
  need(!!row.extracted_value.trim(),'Describe the extracted value or competing interpretations.');
  need(!!row.evidence_quote.trim(),'Supply the literal supporting passage.');
  if(row.evidence_quote.trim()&&checked.length&&!evidenceMatch(row,contract,checked))
   need(row.manual_evidence_verified&&row.manual_evidence_reason.trim().length>=8,'Quote does not match extracted text on checked pages. Verify it against the PDF and record a transcription/OCR explanation, or correct the quote/pages.');
 }
 if(asserted)need(['target_agreement','attached_addendum'].includes(row.agreement_scope),'A present target-category finding needs target-agreement or attached-addendum scope. Use ambiguous/absent for unsupported transfer from a separate agreement.');
 if(row.clause_status==='absent') {
  need(row.full_contract_checked&&checked.length===contract.pages.length,'Absent requires checking the full contract and recording every page, for example 1-'+contract.pages.length+'.');
  need(!row.evidence_quote.trim(),'Absent should not assert a supporting clause; describe excluded evidence in notes.');
  need(row.policy_applicability==='not_applicable'&&row.policy_status==='not_applicable','Absent requires not_applicable for this category rule, not a whole-contract approval.');
 }
 if(ambiguous||row.clause_status==='unreadable')need(row.policy_status==='unknown','Ambiguous or unreadable requires unknown policy outcome.');
 if(row.policy_applicability==='not_applicable')need(row.policy_status==='not_applicable','A nonapplicable rule requires not_applicable outcome.');
 if(row.policy_applicability==='uncertain')need(row.policy_status==='unknown','Uncertain applicability requires unknown outcome.');
 if(['flag','no_flag'].includes(row.policy_status))need(row.policy_applicability==='applicable','Flag/no_flag requires an applicable rule.');
 if(asserted&&meta.category===CATEGORIES[0])need(!!row.jurisdictions.trim(),'Record all governing jurisdictions and relevant qualifiers.');
 if(asserted&&meta.category!==CATEGORIES[0]) {
  need(choices.duration_state.includes(row.duration_state),'Choose whether the category duration is known, unquantified, unresolved, or not applicable.');
  if(row.duration_state==='known') {
   need(row.duration_value.trim()!==''&&Number.isFinite(Number(row.duration_value))&&Number(row.duration_value)>0,'Known duration requires a positive number.');
   need(choices.duration_unit.includes(row.duration_unit),'Known duration requires day/month/year.');
  } else need(row.duration_value===''&&row.duration_unit==='','Leave numeric duration and unit blank when duration is not known.');
 }
 if(asserted&&meta.category===CATEGORIES[1]) {
  for(const k of ['continuation_kind','automatic_renewal','renewal_limit'])need(choices[k].includes(row[k]),'Choose '+k.replaceAll('_',' ')+'.');
  if(row.continuation_kind==='fixed_periodic')need(['known','unresolved'].includes(row.duration_state),'A fixed renewal period must have a known or unresolved duration.');
  if(row.continuation_kind==='indefinite') {
   need(row.duration_state==='not_applicable'&&row.renewal_limit==='not_applicable'&&row.automatic_renewal==='not_applicable'&&row.max_renewals==='','Indefinite continuation has no fixed period, automatic fixed-renewal mechanism, or repetition count. Use not_applicable for those fields.');
  }
  if(['one_additional','limited_count'].includes(row.renewal_limit))need(/^\d+$/.test(row.max_renewals)&&Number(row.max_renewals)>0,'A finite renewal limit needs a positive integer count.');
  if(row.renewal_limit==='one_additional')need(Number(row.max_renewals)===1,'One additional means a count of 1.');
  if(['unlimited','unspecified','not_applicable'].includes(row.renewal_limit))need(row.max_renewals==='','Leave the count blank unless a finite bound is stated.');
 }
 if(asserted&&meta.category===CATEGORIES[2]) {
  need(choices.notice_event.includes(row.notice_event)&&!['general_termination','not_applicable'].includes(row.notice_event),'Identify the renewal/continuation-related notice event; generic termination alone is insufficient.');
  need(choices.notice_relation.includes(row.notice_relation)&&row.notice_relation!=='not_applicable','Choose the notice relation, including unknown when unresolved.');
  if(['at_least','exact','within'].includes(row.notice_relation))need(!!row.temporal_qualifier.trim(),'Copy the temporal qualifier supporting the notice relation.');
  if(row.temporal_qualifier.trim())need(normalize(row.evidence_quote).toLowerCase().includes(normalize(row.temporal_qualifier).toLowerCase()),'The temporal qualifier must occur in the evidence quote.');
 }
 return errors;
}
function eligible(row,attestation) {
 return attestation===true&&row.review_complete===true&&row.prior_exposure==='no'&&row.assistance_used==='no'&&row.peer_discussion==='no';
}
function validateImport(data,set,slot) {
 if(!data||data.review_set_id!==set.review_set_id||data.manifest_sha256!==set.manifest_sha256||data.rubric_version!==set.rubric_version)throw Error('Wrong review set, manifest checksum, or rubric.');
 if(data.reviewer_slot!==slot)throw Error('This export belongs to the other reviewer slot. Open that reviewer page instead.');
 if(!Array.isArray(data.annotations)||data.annotations.length!==set.cases.length)throw Error('Wrong case count.');
 const map=new Map(data.annotations.map(x=>[x.case_id,x]));
 if(map.size!==set.cases.length)throw Error('Duplicate case IDs.');
 for(const meta of set.cases) {
  const row=map.get(meta.case_id);
  if(!row||row.contract_id!==meta.contract_id||row.document_sha256!==meta.document_sha256)throw Error('Case/source identity mismatch.');
  if(textFields.some(k=>typeof row[k]!=='string')||boolFields.some(k=>typeof row[k]!=='boolean'))throw Error('Invalid annotation field type.');
 }
 return map;
}
function summarize(data,set) {
 const assisted=set.review_mode==='assisted';
 const byId=new Map(set.contracts.map(c=>[c.contract_id,c]));
 const byCase=new Map(data.annotations.map(a=>[a.case_id,a]));
 const annotations=set.cases.map(meta=>{
  const row=byCase.get(meta.case_id)||blank(meta);const errors=validate(row,meta,byId.get(meta.contract_id));
  const valid=row.review_complete&&errors.length===0;
  return {...row,annotation_origin:assisted?'ai_assisted_shared_draft':'human_entered_unadjudicated',validation_errors:errors,eligible_for_independent_agreement:!assisted&&valid&&eligible(row,data.independent_work_attestation),
   evidence_check:row.evidence_quote?(evidenceMatch(row,byId.get(meta.contract_id),(()=>{try{return pages(row.physical_pages,byId.get(meta.contract_id).pages.length);}catch{return [];}})())?'literal_extracted_text_match':row.manual_evidence_verified?'manual_pdf_verification_declared':'unverified'):'no_quote'};
 });
 const completed=annotations.filter(a=>a.review_complete&&!a.validation_errors.length).length;
 return {...data,review_mode:assisted?'assisted':'independent',annotation_origin:assisted?'ai_assisted_shared_draft':'human_entered_unadjudicated',annotations,completed_cases:completed,eligible_independent_cases:annotations.filter(a=>a.eligible_for_independent_agreement).length,
  annotation_state:completed===set.cases.length?'completed_unadjudicated':'draft',eligibility_basis:'reviewer_self_report_and_local_validation',
  independent_human_gold:false,adjudicated:false};
}
const api={CATEGORIES,textFields,boolFields,choices,blank,pages,normalize,evidenceMatch,validate,eligible,validateImport,summarize};
if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.ReviewCore=api;
})(globalThis);
