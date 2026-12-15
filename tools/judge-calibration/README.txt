CONTRACT REVIEW ASSISTANT - AUTOMATIC JUDGE CALIBRATION

This replaces the extra manual form-filling step with a transparent automatic experiment. It does not claim that two people independently annotated data.

RUN
1. Extract the complete ZIP.
2. Connect the university VPN.
3. Double-click Run-Judge.cmd.
4. Paste the MODEL API token if prompted; input is hidden. This is not the VPN password.
5. Wait for Saved: and the result path. Disconnect the VPN and return results/judge-result.json.

Thirty fresh requests are expected, with at most one schema repair per case (sixty-call maximum). Matching completed verdicts are reused if you rerun in the same folder. Network/HTTP failure saves partial results; rerun to continue. No Python or installation is needed. Model: qwen3.8-27b. API: http://10.32.2.11:35000/v1.

WHAT IS MEASURED
There are fifteen supported and fifteen unsupported candidate statements in three contract categories. Sources are controlled synthetic examples. Unsupported candidates deliberately change a jurisdiction, unit, amount, event, agreement scope, temporal relation, optionality or renewal count. Reference labels come from these declared constructions, not from claimed human annotations.

The judge sees only source text and a candidate statement, not the expected verdict or reference reason. Its JSON verdict is checked against the separate references.json. Accuracy includes all thirty cases, penalizing invalid/missing verdicts. Kappa is judge-versus-synthetic-reference agreement, with INVALID as an explicit prediction label, never agreement between two humans. Constant-label kappa is undefined.

The same Qwen model family was used by the contract extraction system. A separate judge model is recommended by the teacher; this low-cost configuration retains self-preference/shared-error risks. The synthetic calibration provides a controlled faithfulness check, not proof of reliability on all real contracts or of correct legal/risk judgments.

REAL-CONTRACT REFERENCES
The main B0/V1/V2/V2.1 evaluation still uses sixty unchanged CUAD expert-labeled development cases. These expert labels were not sent in the system extraction prompts. The assisted draft files are auxiliary notes, not independent human gold. No human agreement metric is claimed. Safety before/after measurements and final reserved-set evaluation remain pending.

REPRODUCIBILITY
manifest.json pins the inputs, references and runner code. Results include every actual request and raw response, validation repairs, errors and timings. Credentials are passed in memory, excluded from the package, and redacted from saved output. Redirects/proxies are disabled and the endpoint is fixed. Course API billed fee is zero; hardware and human labor are excluded.

Offline checks (no VPN and no model requests):
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Run-Judge.ps1 -SelfTest

This package has not produced a live calibration score yet. Return the result file for raw-response audit and the final English report.
