/* Test the actual generated page's rendering and validation functions without a browser dependency. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const root = path.resolve(__dirname, '..');
const html = fs.readFileSync(path.join(root, 'review/pilot.html'), 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const definitions = script.slice(0, script.indexOf('\nrender();'));
const holder = {innerHTML: ''};
const context = vm.createContext({document: {getElementById: id => {
  assert.equal(id, 'contracts'); return holder;
}}});
vm.runInContext(definitions, context);
vm.runInContext('render()', context);
assert.equal((holder.innerHTML.match(/class="case" data-case=/g) || []).length, 15);
assert.equal((holder.innerHTML.match(/data-field="review_complete"/g) || []).length, 15);
assert.ok(!/type="checkbox"[^>]*checked/.test(holder.innerHTML));
assert.ok(html.includes('id="annotation-mode"'));
assert.equal(vm.runInContext("provenance('assisted_training',true).annotation_state",context),'assisted_completed_unadjudicated');
assert.equal(vm.runInContext("provenance('assisted_training',true).eligible_for_independent_agreement",context),false);
assert.equal(vm.runInContext("provenance('independent_review',true).annotation_state",context),'independently_completed');
assert.equal(vm.runInContext("provenance('independent_review',false).eligible_for_independent_agreement",context),false);
const validate = row => {context.row = row; return vm.runInContext('validate(row)', context);};
const validLaw = {case_id:'08ff77afee05:Governing Law', clause_status:'present',
 extracted_value:'Texas', physical_pages:'4', evidence_quote:'laws of the State of Texas',
 policy_status:'flag', notice_relation:'not_applicable', notes:'Outside the synthetic company allowlist.'};
assert.equal(validate(validLaw).length, 0);
assert.ok(validate({...validLaw, physical_pages:'0'}).length);
assert.ok(validate({...validLaw, physical_pages:'7'}).length);
assert.ok(validate({...validLaw, evidence_quote:''}).length);
assert.ok(validate({...validLaw, notes:''}).length);
assert.ok(validate({...validLaw, clause_status:'ambiguous', policy_status:'no_flag'}).length);
assert.ok(validate({...validLaw, clause_status:'absent', policy_status:'flag'}).length);
const notice = {...validLaw, case_id:'08ff77afee05:Notice Period To Terminate Renewal', physical_pages:'3',
 extracted_value:'90 days before expiry', notice_relation:'exact'};
assert.equal(validate(notice).length, 0);
assert.ok(validate({...notice, notice_relation:'not_applicable'}).length);
assert.ok(validate({...notice, notice_relation:''}).length);
assert.ok(!/[\u3400-\u9fff]/.test(html));
const ref = JSON.parse(fs.readFileSync(path.join(root, 'review/pilot-reference.json'), 'utf8'));
for(const contract of ref.contracts) for(const c of contract.cases) for(const p of c.reference_page_matches) {
 assert.ok(fs.existsSync(path.join(root,'review/assets',`${contract.contract_id}-p${p}.png`)));
 assert.ok(fs.existsSync(path.resolve(root,'review',contract.pdf_url)));
}
console.log('Pilot checks passed: 15 blank annotation forms, source links and images, required evidence, page bounds, temporal relations, and English text.');
