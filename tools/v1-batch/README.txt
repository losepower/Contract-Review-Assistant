V1 DEVELOPMENT BATCH - TWENTY CONTRACTS

This uses the same V1 prompt and BM25 context pipeline as the successful pilot.
The inputs cover 20 development contracts and 60 category cases. Reserved test
contracts are not included. Reference answers and human labels are not supplied
to the model. Windows PowerShell 5.1 is sufficient; Python is not required.
Source excerpts preserve the original document wording, including occasional
bilingual fragments. Authored prompts, instructions, and reports are in English.

RUN
1. Extract the COMPLETE ZIP into a folder. Keep all files and subfolders together.
2. Keep the personal MODEL API token available before switching networks.
3. Connect the university VPN.
4. Double-click Run-V1-Batch.cmd.
5. Enter the token once if prompted. It is not saved in a credential file.
6. Wait for all 20 contracts to be processed. Progress is shown in the window.
7. The tool writes v1-batch-results.zip beside the launcher.
8. Disconnect the VPN, return to Codex, and attach v1-batch-results.zip.
   Return this ZIP even if some contracts failed.

RESUME
Per-contract results are saved under results/contracts. The previously validated
live pilot is included as a seed, so normally 19 contracts require new calls.
Completed results are reused only when model, prompt version, document checksum,
input checksum, categories, and extraction status match. Parser failures are
retried on the next run. To resume, keep this same folder and rerun the launcher.
Network or HTTP errors stop new calls and preserve the completed work.

MODEL CALLS AND REPORTING
Each newly run contract makes three requests and at most one validation repair
per category. The model extracts facts; local code applies the fictional company
rules. Every attempted call, response, usage record, and validation error is saved.
The token is passed to child processes only through a process-local environment
variable, restored afterward. It is not in command arguments, result files, or ZIPs.
Requests go only to the university endpoint; redirects and request proxies are off.

These are development outputs, not final accuracy results. Protocol validation
and literal citation matching do not establish semantic correctness. Parsing and
retrieval were precomputed, so timing is not directly comparable to B0 end-to-end
latency. The next analysis will compare all cases, including errors and refusals.

OFFLINE CHECKS (no live requests)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File Run-Batch.ps1 -SelfTest
powershell.exe -NoProfile -ExecutionPolicy Bypass -File Run-V1.ps1 -SelfTest

Data: CUAD v1, The Atticus Project, CC BY 4.0.
https://zenodo.org/records/4595826
