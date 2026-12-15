CONTRACT REVIEW ASSISTANT - V1 DEVELOPMENT PILOT

This tool reviews the same first contract used in the annotation exercise.
It extracts Governing Law, Renewal Term, and Notice Period To Terminate Renewal.
No Python installation is required. Windows PowerShell 5.1 is sufficient.

HOW TO RUN
1. Extract the complete ZIP. Keep all files in the same folder.
2. Keep the personal course model token available before switching networks.
3. Connect the university VPN.
4. Double-click Run-V1.cmd inside the extracted folder.
5. If asked, paste the MODEL API token. Input is hidden.
6. Wait while the tool reviews three categories. Do not close the window.
7. The output is saved as results/v1-result.json.
8. Disconnect the university VPN, return to Codex, and attach v1-result.json.
   Send the result even if it reports an error or requires manual review.

WHAT THE TOOL DOES
- The input contains actual PDF text retrieved by the same BM25 top-five
  pipeline as B0. Reference answers and human labels are not in the requests.
- It makes one model request per category and at most one validation-repair
  request per category. Network or HTTP failures stop further requests.
- The model extracts attributes. Local code applies the fictional company rules.
- Quoted evidence must exist in a supplied chunk. Page numbers come from the
  chunk metadata. Literal matching does not prove semantic correctness.
- A notice window such as "within" remains unresolved under the advance-notice
  rule. Missing or ambiguous findings require human review.
- Every attempted request, response, usage record, timing, and validation error
  is recorded in the result. The personal token is excluded and redacted.
- Timing excludes token entry and precomputed PDF parsing/retrieval. It is not
  directly comparable to B0 end-to-end latency; full evaluation will align these.

FILES
Run-V1.cmd       Windows launcher
Run-V1.ps1       Model runner and request logging
V1-Core.ps1      Evidence validation and company-rule checks
requests.json    Prepared development-contract input and prompts
README.txt       These instructions

SCOPE
This is a live pilot on one development contract, not the final evaluation.
No quality improvement is claimed before the actual model results are checked.
There are no contract-signing, sending, or approval actions.
The package contains no personal token. A local .env can be used optionally;
otherwise the token is requested interactively and is not saved.

OFFLINE SELF-TEST
powershell.exe -NoProfile -ExecutionPolicy Bypass -File Run-V1.ps1 -SelfTest
This uses synthetic fixtures and does not call a live model.

Data source: The Atticus Project, CUAD v1, CC BY 4.0.
https://zenodo.org/records/4595826
