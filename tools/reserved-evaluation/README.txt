CONTRACT REVIEW ASSISTANT - FINAL RESERVED EVALUATION

RUN
1. Extract the entire ZIP. Keep the V1 and V21 folders together with Run-Reserved.cmd.
2. Connect the university VPN.
3. Double-click Run-Reserved.cmd. Enter the MODEL API token once if prompted; input is hidden.
4. Wait through both stages. The first run normally makes 120 model calls: twenty reserved contracts x three categories x two model versions. Repairs may increase this to at most 240 calls. Allow several minutes.
5. After Saved:, disconnect the VPN and return reserved-results.zip.

If interrupted or stopped by an HTTP/network error, rerun in the same extracted folder. Completed matching bounded reviews are reused, including a completed parse_error result: a failure is not repeatedly rerun until it passes. Earlier partial transport attempts are retained in prior-attempts for trace/cost accounting. Two child result archives and a parent summary are collected into the final ZIP. Returning a partial ZIP is acceptable for diagnosing a failure; do not delete the folder or copy development results into it.

WHAT IS FIXED
B0, V1 and final candidate V2.1 are evaluated on the same twenty reserved official-test contracts (sixty categories per version). B0 runs locally without a model; its unscored reports were prepared after the freeze. V1 and V2.1 use fresh live model requests. Their extraction prompts, retrieval configurations, validator logic, model and policy thresholds are unchanged from development. Only split/display metadata and evaluation/resume wrappers differ.

evaluation-freeze.json records inference choices and source/reference hashes before reserved preprocessing. evaluation-manifest.json pins the prepared requests and wrappers. Reference labels/spans are not included in the kit or sent to the model. The builder did not read their values or calculate reserved quality scores. Model results will be audited and scored after return. Do not tune or change prompts after seeing reserved results; retain mistakes and report them.

MODEL AND TIMING
Model qwen3.8-27b, temperature 0, max output 2048, thinking disabled, at most one validation repair per category. API http://10.32.2.11:35000/v1. No Python or installation is needed for this Windows PowerShell 5.1 run. Parsing/retrieval are precomputed; model/validation timing excludes them and manual token entry. B0 end-to-end timing is reported separately. Course API billed fee is zero; hardware and human labor are excluded.

PROVENANCE AND LIMITS
Inputs are real public CUAD documents; references are existing expert annotations. No student human agreement or fine-grained policy accuracy is claimed. The separate judge calibration and security panel are synthetic experiments and do not redefine the reserved benchmark. Security showed zero observed attack successes both before and after, so no added-guard improvement is claimed. Existing model traces, including errors, are retained; the package contains no credential or .env file.

Offline verification (no VPN/model calls):
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Run-Reserved.ps1 -SelfTest
