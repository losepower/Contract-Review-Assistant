"""Four-version development report; correction gains remain separate from held-out claims."""
import html
from pathlib import Path


def correction_checks(reports):
    by_id = {r['contract_id']: r for r in reports}
    notices = [f for r in reports for f in r['findings'] if f['category'] == 'Notice Period To Terminate Renewal' and f['status'] == 'present']
    missing = [f for f in notices if f['attributes'].get('duration_value') is None or f['attributes'].get('duration_unit') is None]
    expected = {
        '003dad31b238': {'duration_value': 60, 'duration_unit': 'day', 'notice_relation': 'within', 'notice_event': 'nonrenewal'},
        '05215f08be84': {'duration_value': 12, 'duration_unit': 'month', 'notice_relation': 'at_least', 'notice_event': 'renewal_option'},
        '0554c36e8592': {'duration_value': 30, 'duration_unit': 'day', 'notice_relation': 'exact', 'notice_event': 'end_indefinite_continuation'},
        '08ff77afee05': {'duration_value': 90, 'duration_unit': 'day', 'notice_relation': 'exact', 'notice_event': 'nonrenewal'},
        '0a5565b6c074': {'duration_value': 12, 'duration_unit': 'month', 'notice_relation': 'at_least', 'notice_event': 'renewal_option'},
    }
    checks = []
    for cid, values in expected.items():
        report = by_id.get(cid)
        finding = next((f for f in report['findings'] if f['category'] == 'Notice Period To Terminate Renewal'), None) if report else None
        checks.append({'contract_id': cid, 'expected_selected_attributes': values,
                       'observed_attributes': finding['attributes'] if finding else None,
                       'matched': bool(finding and finding['status'] == 'present' and all(finding['attributes'].get(k) == v for k, v in values.items()))})
    return {'origin': 'assistant_selected_development_checks', 'independent_human_gold': False,
            'present_notices': len(notices), 'present_notices_missing_duration': len(missing), 'selected_checks': checks,
            'note': 'Checks describe known development defects; they are not an independent semantic-accuracy metric.'}


def write_html_v21(path: Path, summary, rows, reports):
    esc = lambda v: html.escape(str(v))
    pct = lambda v: 'N/A' if v is None else f'{v:.1%}'
    versions = ('B0', 'V1', 'V2', 'V2.1')
    metrics = [('Clause-presence agreement', 'candidate_presence_accuracy'), ('Candidate precision', 'candidate_precision'),
               ('Candidate recall', 'candidate_recall'), ('Correct no-candidate rate', 'correct_no_candidate_rate'),
               ('Normalized reference-span containment@5', 'normalized_gold_span_containment_at_5'),
               ('Mean span token F1 on answerable cases', 'mean_best_span_token_f1_answerable')]
    header = '<tr><th>Metric</th>' + ''.join(f'<th>{v}</th>' for v in versions) + '</tr>'
    table = ''.join('<tr><td>' + name + '</td>' + ''.join('<td>' + pct(summary['versions'][v][key]) + '</td>' for v in versions) + '</tr>' for name, key in metrics)
    category = ''.join('<tr><td>' + esc(c) + '</td>' + ''.join('<td>' + pct(values[v]['candidate_presence_accuracy']) + '</td>' for v in versions) + '</tr>' for c, values in summary['by_category'].items())
    intervals = ''.join(f'<li>{esc(k)}: {m["changes"]["improved"]} gains, {m["changes"]["regressed"]} regressions; delta {m["bootstrap"]["delta"]*100:+.2f} percentage points; 95% contract-bootstrap interval [{m["bootstrap"]["percentile_95_interval"][0]*100:.2f}, {m["bootstrap"]["percentile_95_interval"][1]*100:.2f}].</li>' for k, m in summary['comparisons'].items())
    selected = correction_checks(reports)
    checks = ''.join(f'<tr><td>{esc(r["contract_id"])}</td><td>{esc(r["expected_selected_attributes"])}</td><td>{"Matched" if r["matched"] else "Unresolved"}</td></tr>' for r in selected['selected_checks'])
    by_id = {r['contract_id']: r for r in reports}
    disagreements = ''
    for row in rows:
        if row['presence_correct']:
            continue
        finding = next(f for f in by_id[row['contract_id']]['findings'] if f['category'] == row['category'])
        disagreements += f'<details open><summary>{esc(row["case_id"])}</summary><p>CUAD answerable: {row["gold_answerable"]}; V2.1 status: {esc(row["status"])}; cited physical pages: {esc(row["citation_pages"])}.</p><p>Evidence: {esc(row["quote"])}</p><p>Attributes: {esc(finding["attributes"])}</p><p>Explanation: {esc(finding["reason"])}</p></details>'
    limits = ''.join('<li>' + esc(s) + '</li>' for s in summary['limitations'])
    accuracy = summary['versions']['V2.1']['candidate_presence_accuracy']
    path.write_text(f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>V2.1 Development Evaluation</title>
<style>body{{font:16px/1.65 'Segoe UI',Arial,sans-serif;max-width:1180px;margin:35px auto;padding:0 22px;color:#18334c}}table{{border-collapse:collapse;width:100%;margin:18px 0}}th,td{{border:1px solid #c6d2df;padding:10px;text-align:left}}.note,details{{padding:16px;border:1px solid #c6d2df;background:#f2f6fa;border-radius:7px;margin:15px 0}}p,td{{overflow-wrap:anywhere}}summary{{cursor:pointer}}.scroll{{overflow-x:auto}}</style>
<h1>V2.1: Four-Version Development Evaluation</h1><p class="note">Same twenty contracts, sixty category cases, unchanged CUAD references. V2.1 clause-presence agreement: {round(accuracy*60)}/60 ({pct(accuracy)}). Numeric notice fields and the earlier failed notice extraction are repaired in this run. The two remaining reference disagreements and semantic inconsistencies are retained. These results support development decisions; they are not held-out performance or legal-review accuracy.</p>
<h2>Paired metrics</h2><div class="scroll"><table>{header}{table}</table></div><p>Presence agreement checks whether evidence was returned for a reference-answerable category. Span F1 measures text overlap. Retrieval containment means at least one normalized reference span is fully contained in one primary top-five chunk; the larger generation pack is excluded. An extraction failure never counts as correct absence; retrieval is scored independently.</p><ul>{intervals}</ul><p>10,000 contract-level bootstrap samples, seed 20261204. V2.1 was revised using these development cases, so intervals are descriptive and do not establish independent improvement.</p>
<h2>Presence agreement by category</h2><div class="scroll"><table>{header.replace('Metric','Category')}{category}</table></div>
<h2>Import audit and runtime</h2><p>{summary['contracts_audited']}/20 reports pass source checks, manifest/input checksums, frozen-prompt checks, offline raw-response replay and structured rule-trace comparison. {summary['contracts_with_no_parse_errors']}/20 have no failed category extraction. Calls: {summary['calls']}, including {summary['repair_calls']} repair(s). HTTP failures: {summary['http_failures']}. Verified literal citations: {summary['literal_citations_verified']}.</p><p>Tokens: {summary['usage'].get('prompt_tokens',0)} input + {summary['usage'].get('completion_tokens',0)} output = {summary['usage'].get('total_tokens',0)} total. Median model/validation time per contract: {summary['model_validation_latency_p50_s']:.3f} seconds. Batch wall time: {summary['batch_wall_time_s']:.3f} seconds. Precomputed parsing and retrieval are excluded from this model timing. Course API billed fee: USD 0.00.</p><p>Recommendations: {esc(summary['recommendations'])}. A manual-review recommendation is expected for missing or inapplicable checks; program completeness and recommendation counts do not measure accuracy.</p>
<h2>Targeted correction checks</h2><p>{selected['present_notices']} present notice findings; {selected['present_notices_missing_duration']} lack a numeric duration or unit. The following checks concern previously observed development defects and are assistant review, not independent ground truth.</p><div class="scroll"><table><tr><th>Contract</th><th>Selected expected notice attributes</th><th>Observed match</th></tr>{checks}</table></div><p>The ninety-day nonrenewal notice now triggers NOTICE-01. A within window, a renewal-option notice and notice ending indefinite continuation remain outside that synthetic rule's supported applicability. Missing/unknown checks still require human review.</p>
<h2>Remaining reference disagreements</h2>{disagreements}
<h2>Semantic review still needed</h2><p>The joint-venture clause describes what happens if the venture continues after its fixed term. V2.1 still treats that as indefinite continuation. In the maintenance contract, renewal is not_found while notice_event is end_indefinite_continuation. This cross-category combination requires human adjudication; individually valid fields do not establish a consistent interpretation. The unchanged reference labels are retained, and no post-hoc label change is used to increase the score.</p><p>In the explicit indefinite-continuation case, renewal_limit=unlimited may describe unbounded duration but conflates duration with a count of renewal periods. Keep that attribute caveat rather than claiming every field is correct.</p>
<h2>Next evidence before final evaluation</h2><ol><li>Freeze V2.1 as the current development candidate and keep all prior runs, including the poorer V2 run.</li><li>Have both team members independently review attributes, event/category scope and policy outcomes on a defined set before viewing model outputs. Resolve disagreements separately and calibrate a distinct judge.</li><li>Run attacks and clean controls with before/after measurements; record threat model, defenses and failures.</li><li>Evaluate the reserved set after design choices are fixed, and prepare the reproducible code, report and defense demonstration.</li></ol><h2>Limits</h2><ul>{limits}</ul><p>Source data: CUAD v1, The Atticus Project, CC BY 4.0. Synthetic company preferences. Imported archive SHA-256: {summary['archive_sha256']}.</p></html>''', encoding='utf-8')
