# Contract Review Assistant: V2.1 Development Batch

Run the same twenty development contracts and sixty category cases used for B0 and V1. This kit requires Windows PowerShell 5.1 and the university VPN. It does not require Python, installation, or a running Codex session.

## Run

1. Extract the entire ZIP. Keep all files and the `inputs` folder together.
2. Connect the university VPN.
3. Double-click `Run-V21-Batch.cmd` in the extracted folder.
4. Paste your personal **model API token** when prompted, then press Enter. Input is hidden. This is different from the VPN password. The program also accepts an existing local `.env`; no credential is included in this kit.
5. Wait until the window prints `Saved:` and the result ZIP path. A first run reviews all twenty contracts and normally makes sixty model requests. Each category permits at most one validation repair, so the upper bound is 120 requests. Network errors stop the batch and save partial results.
6. Disconnect the university VPN and return `v21-batch-results.zip` for analysis. If the run stops early, keep the folder and run the same command again to resume.

Do not copy V1 or earlier V2 result files into this folder. Only completed V2.1 results with matching input checksums, model, prompt, document and contract identity can be reused. Validation failures are retried on the next invocation. A successful script exit indicates that the transport completed; inspect the printed failed count as well. It does not establish extraction accuracy.

## Why this correction is separate

The frozen V2 run had 54/60 presence agreement versus V1 57/60. Its prompt conflated notice time with renewal duration; repairs cleared numeric notice values. One notice extraction failed and three additional renewal-category disagreements appeared. V2.1 preserves those results, uses fresh requests, and changes the prompt and validator explicitly. Its quality has not yet been measured.

V2.1 supplies category-specific field meanings, preserves quantified notice duration even for indefinite continuation, and explains which initial-term/expiry/lease conditions alone are insufficient for renewal. It keeps the prior/exact annotation convention. A new guard rejects a present quantified notice with missing duration instead of accepting the omission as a success. This is a development correction, not an independent new experiment or held-out improvement claim.

## Changes under test

- Supply target-agreement identity, joint term/renewal/notice context and neighboring chunks. Record top-five retrieval separately from the larger generation context.
- Represent fixed renewal versus indefinite continuation, optional renewal, finite renewal count, agreement scope and the event controlled by a notice.
- Preserve literal notice qualifiers such as `within` and `no later than`. Validate recognized durations, finite counts and selected contradictions against quoted evidence.
- Query a versioned structured rule dataset and trace the lookup. Unsupported interpretations remain unknown and require human review.

The source-document prompt and consistency checks are defenses, not proof that every semantic error or document instruction is detected. V2.1 quality has not been measured before the live results are returned.

## Fixed configuration

| Setting | Value |
|---|---|
| API base URL | `http://10.32.2.11:35000/v1` |
| Model | `qwen3.8-27b` |
| System version / prompt | V2 / `v2.1` |
| Temperature / output limit | 0 / 2048 tokens |
| Reference scope | 20 development contracts, 60 cases; no reference labels in inputs |
| Policy / policy engine | `synthetic-company-v0.1` / `2.1` |

The V2 project name does not change the API's `/v1` path. Redirects and HTTP proxies are disabled. The API token is supplied in memory and redacted from saved results; no token is saved by this kit. Model request and response bodies are retained for reproducibility. The documents are public development data.

## Files and measurements

`batch-manifest.json` pins all twenty inputs, the runner, validator, offline test and rule dataset by SHA-256. Each input includes document identity, source text and offsets, retrieval traces, and preprocessing code hashes. `company-rules.json` is the same structured dataset embedded in the inputs, also used by the offline tests. Inputs remain frozen during the run.

`results/contracts/` holds per-contract reports, raw model responses, repair errors and tool traces. `results/batch-summary.json` records progress for this invocation. `v21-batch-results.zip` contains these result files, excluding credentials and the input kit.

Model latency includes validation and any repairs, excluding manual token entry and precomputed PDF parsing/retrieval. Parsing and retrieval durations are recorded separately in the inputs and tool traces. Batch wall time also includes process startup. These measurements are not directly comparable to B0 end-to-end timing. Usage is retained in the model response envelopes; the course model is free to students, so reported billed cost is zero.

The company rules are fictional preferences: New York/Delaware governing law, fixed renewal periods at most twelve months, and a required nonrenewal advance-notice period at most sixty days. The V2 engine explicitly leaves windows, calendar-month notice comparisons, indefinite continuation and other notice events unresolved where the rule does not apply. Thresholds are unchanged; compare policy outcomes only with a common, versioned applicability definition.

Offline verification, without VPN or a model call:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Run-Batch.ps1 -SelfTest
```

See `tool-contracts.md` for tool interfaces and workflow bounds. This is a development run, not the final held-out evaluation. Independent annotations, calibrated judging, adversarial before/after evaluation and the reserved-set run remain separate project work.
