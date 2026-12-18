# Optional improvements for Blocks 5, 4, and 7

V2.2 checks whether the cited wording connects the claimed notice period to non-renewal before it can reach the existing company-policy threshold. Unresolved links yield an `ambiguous` finding and require manual review. The raw extraction remains available in the original model-response trace.

## Reproduce the results

Place `tools/event-review/` in the evaluated Contract Review Assistant project. The comparison uses the original V1 and V2.1 PowerShell policy cores, the versioned policy files, the reserved reference labels and the recorded V2.1 inputs and responses already in that project. Run from the project root on Windows:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\event-review\Measure-NoticeReview.ps1
```

The comparison is offline. It writes [paired case results](results/paired-case-results.csv), [historical replay results](results/reserved-replay-results.csv), and the [machine-readable counts](results/summary.json). The final report explains the differences between the two evaluations. [Read the report](RESULTS.md).

For the live runner, pass a prepared three-category V2.1 input to `Run-V22.ps1`. The runner keeps the same extraction prompts, literal citation validation, and policy table. It records its policy engine as `2.2`.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\event-review\Run-V22.ps1 `
  -InputFile ..\path\to\prepared-v21-input.json -OutputFile .\v22-live-result.json
```

Live mode uses the existing course network and prompts for a token if no one is configured. `-SelfTest` runs the offline paired comparison and historical replay. Store new live results separately from the frozen benchmark.

## Evidence files

`fixtures.json` records each member's pair, expected notice action, event, duration, verbatim page-extracted quote, physical PDF page, original CUAD archive path, and source PDF SHA-256. `sources/` contains the 12 original PDFs. All were selected outside the project's original 40 documents by checking archive membership and document hashes. See [CUAD data and attribution](https://www.atticusprojectai.org/cuad).

CUAD v1 by The Atticus Project is distributed under CC BY 4.0. The PDFs are original CUAD source files. The paired fixtures are an additional diagnostic designed for this project, with reference actions assigned from the quoted wording and the existing fictional policy. These actions have no independent human label review.
