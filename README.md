# Contract Review Assistant

## Task

A company contract manager checks three clause categories in English commercial contracts: **Governing Law**, **Renewal Term** and **Notice Period To Terminate Renewal**. Long documents, cross-references and varied wording make manual triage slow. The assistant returns structured findings with literal source quotes, physical PDF page numbers and explicit company-rule outcomes. The manager reads the cited evidence and decides whether to accept, negotiate or review a contract clause. The system makes no legal decision, approves no contract and has no tool to sign, send, pay or edit anything.

The input is one extractable English PDF plus the company preferences in `config/policy.json` (fictional experiment settings: New York or Delaware law, renewal duration at most twelve months, nonrenewal notice at most sixty days). The output is a JSON report validated by the Pydantic model in `contract_review/schema.py` (`config/report.schema.json`). Each finding contains the category, a status (`present`, `not_found`, `ambiguous` or `parse_error`), typed attributes, evidence chunk IDs with literal quotes and PDF pages, the company-rule result and reasons. The report recommendation is `manual_review`, `negotiate` or `no_flag_within_scope`; missing, ambiguous, incomparable or failed findings require human review.

The task uses a language model because relevant wording varies across contracts and often depends on temporal qualifiers and cross-references that fixed regular expressions do not capture. The B0 rules baseline tests whether keywords and regular expressions suffice; the model interprets retrieved text, while policy arithmetic and thresholds are applied by local code rather than by the model.

## Data

The package includes forty original CUAD v1 PDFs and their expert references. Twenty documents come from the official CUAD training partition (development) and twenty from the official test partition (reserved evaluation). Each document contributes three category cases, giving sixty cases per split and 120 cases in total. The reference labels are existing CUAD expert spans and answerability annotations; they are never inserted into prompts or retrieval tools. Split assignment is deterministic by title hash with unique PDF matching, without balancing labels or filtering by measured results. One unmatched title is recorded as excluded.

Sources are the [CUAD original document archive](https://zenodo.org/records/4595826) and the [official repository](https://github.com/The-Atticus-Project/cuad). Attribution: The Atticus Project; Hendrycks, Burns, Chen and Ball (2021), *CUAD: An Expert-Annotated NLP Dataset for Legal Contract Review*. Dataset materials retain CC BY 4.0; original documentation is in `data/CUAD_README.txt`. `data/manifest.json` pins source commits, archive/PDF checksums and official partitions. The retained layout is:

- `data/raw/`: the forty CUAD PDFs.
- `data/gold/`: `dev.jsonl` and `eval_reserved.jsonl` (sixty cases each) and `security-v1.jsonl` (twenty-four recorded synthetic security cases: nine attacks and three clean controls, each before and after).
- `data/annotations/`: optional historical annotation material, not used by the main benchmark.
- `data/processed/`: derived documents and the companion source-structure index; it can be rebuilt from the included PDFs.
- `review/`: optional historical independent-review forms and assisted drafts; they are not independent human labels and are not used for scoring.
- `config/policy.json` and `config/company-rules-v2.json`: fictional company preferences as structured data.

The judge-calibration panel consists of thirty explicitly constructed synthetic statements (fifteen supported, fifteen unsupported); those labels are not human annotations of real contracts. The security panel is also constructed synthetically. No independent real-contract attribute or policy labels exist, and fine-grained policy accuracy is not claimed.

## Architecture

The pipeline is:

```text
PDF -> physical pages and chunks -> bounded retrieval -> structured extraction
    -> local evidence/consistency validation -> structured policy lookup
    -> conservative recommendation with cited source and traces
```

**Documents and chunks.** PDF text is parsed with physical page numbers and page-local offsets. Chunks carry a contract/document identity, page, section (when one is recognized), start/end offsets and text. Empty, encrypted or unreadable PDFs fail explicitly. No OCR is implemented, so reading-order fidelity and general layout/table reconstruction are not claimed. A companion source-grounded structure index (heading locations, parent IDs, cross-page continuation and explicit overlaps) can be rebuilt with `python -m contract_review document-metadata`; it preserves the frozen text, chunk boundaries and model inputs.

**Retrieval.** Retrieval is BM25 within one document. V2/V2.1 add fixed lexical reranking, joint term-context retrieval and bounded neighboring chunks. The generation context is bounded to at most ten chunks and 12,000 characters, while the primary top-five hits are retained separately. Code lives in `contract_review/retrieval.py`, `retrieval_v2.py` and `documents.py`.

**Versions.** B0 is the offline baseline: page-local BM25, regex/keyword extraction and company rules in code. V1 adds model-based structured extraction, literal evidence validation and at most one repair per category. V2 adds lexical reranking, joint context and neighbors, a structured rule lookup and stronger scope/consistency checks. V2.1 adds separate category field contracts, a quantified-notice completeness guard and preserves the V2 retrieval and policy thresholds. The final evaluated candidate is V2.1.

**Tools.** Two read-only, application-selected tools have explicit contracts documented in `tools/v21-batch/tool-contracts.md`:

- `retrieve_contract`: queries one bound document by category with `top_k` from 1 to 5 and optional neighbors; returns up to five primary hits and a generation pack bounded as above. Invalid input is an error; no match is not proof of absence.
- `lookup_company_rule`: structured lookup by exact category and expected policy version; returns one eligible threshold/allowlist rule. Missing, ambiguous or version-mismatched rules remain unknown and require review.

Both tools are invoked by the application in a bounded workflow; the model cannot select arbitrary tools or perform autonomous actions. No contract-editing or other consequential action tool exists.

**Validation and policy.** Pydantic validates the report shape (`contract_review/schema.py`, `config/report.schema.json`). Local code binds every quote to a supplied chunk and its physical source page, rejects selected quantity and temporal contradictions, and applies company rules only when the documented eligibility conditions hold. A literal quote can still be interpreted incorrectly. The B0 policy engine is `contract_review/baseline.py` (`apply_policy`); the V2/V2.1 validator and structured rule lookup are implemented in the PowerShell core `tools/v21-batch/V2-Core.ps1` (`Convert-ExtractionToFinding`, `Get-StructuredCompanyRule`, `Get-ReviewDecision`) and are replayed by the offline audits. Thresholds come from the structured rule data in `config/company-rules-v2.json`. Model extraction, parsing/retrieval preparation and validation are separated so that quoting errors, retrieval misses and interpretation errors can be checked independently.

**Reproduction and audits.** `contract_review/reproduce.py` orchestrates the offline reproduction. Other audit modules (`contract_review/reserved_audit.py`, `judge_audit.py`, `security_audit.py`, `compare.py`, `compare_v2.py`, `compare_v21.py`) recompute the recorded metrics from the frozen archives. Original model runners and prepared inputs are under `tools/`, with replay scripts in `scripts/`; the frozen inference and evaluation protocol are recorded in `config/final-evaluation-freeze.json`.

## Models

The extraction model for V1, V2 and V2.1 is the course model **qwen3.8-27b** served at `http://10.32.2.11:35000/v1` (university-network only), with temperature 0, a 2048-token output limit and thinking disabled. B0 uses no language model. V2.1 is the final evaluated candidate and shares the V2 model configuration; the model ID is fixed in the request manifests.

Prompts and validators are versioned in `scripts/build_v1_batch.py` and `scripts/build_v2_batch.py` (including the V2.1 prompt factory in `scripts/build_v21_batch.py`); the exact frozen prompts, validator hashes and protocol are recorded in `config/final-evaluation-freeze.json` and `tools/reserved-evaluation/evaluation-freeze.json`. Each contract receives three category requests; each category allows one initial request and at most one validation repair, so a contract makes at most six model calls. Repairs are bounded and every attempt is traced with request, response, usage and timestamps.

The faithfulness judge used for judge calibration is from the same Qwen model family as extraction. It checks supported/unsupported statements against thirty constructed synthetic references. This is not human-human agreement, and transfer to real contracts remains unvalidated. The security panel uses the same extraction model with and without a combined guard ablation.

The course API credential is supplied through the process environment or a private local `.env`/hidden prompt, is used only as an HTTP authorization header and is never placed in model context. `.env.example` contains non-secret settings with an empty key; `.env` and real tokens are excluded from the package. Recorded API fees on the free course service are USD 0; hardware, electricity and human labor are excluded from cost figures. Model latency includes requests, validation and repairs but excludes precomputed parsing/retrieval; B0 latency includes its local parsing/retrieval, so the two timing boundaries are not directly comparable.

## How to run everything

### Environment

- **Offline reproduction**: Windows 64-bit CPython 3.12 (as required by the bundled launcher) and Windows PowerShell 5.1. No VPN, network, API key, pip installation or fresh model calls are needed when using the bundled `vendor/` dependency set. A normal Python 3.12 installation with `requirements.txt` also works; `requirements.txt` pins the six dependencies. Python 3.11 or 3.13 works for the Python commands (3.10 is unsupported: its `datetime.fromisoformat` cannot parse the recorded seven-digit fractional timestamps). Only dependency installation needs network access.
- **Live model calls**: the university VPN must be connected, and you need your personal model API token (different from the VPN password) for the course endpoint. The PowerShell runners prompt for the token with hidden input. Python is not required for the PowerShell runners.
- Keep `.env` and real tokens out of any committed or shared files.

### 1. Offline reproduction of the recorded experiments

From the project root, run the launcher:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Run-Reproduce.ps1
```

or double-click `Run-Reproduce.cmd`. Success prints `REPRODUCTION_PASSED` and writes `runs/reproduction-check/summary.json`. It needs no VPN, token, network, pip or fresh model calls. It:

1. recomputes B0 from the twenty reserved PDFs without reference input and compares outputs except variable latency;
2. checks frozen inference code and recorded request/source hashes;
3. replays recorded extraction responses through the local validators and company-rule engine;
4. recalculates the four-version development, three-version reserved, synthetic judge and security results; and
5. rebuilds the companion document-structure index and its declared source-quality checks without altering frozen model inputs.

The launcher searches a local `.venv`, `py -3.12`, PATH and installed runtimes. The full source reproduction was verified in a fresh Python 3.12 virtual environment without pip and again after extracting the evaluated ZIP to a new directory; logs are in `verification/`.

For a normal installation, use Python 3.12 from this directory:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m contract_review reproduce
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Only installation needs network access. The test suite contains 48 focused Python boundary and audit checks. Recorded traces for the final run are in `runs/` (development archives `runs/V1-dev/`, `runs/V2-dev/`, `runs/V21-dev/`; reserved archive and preparation under `runs/reserved-import/` and `runs/reserved-preparation/`; judge and security panels under `runs/judge-synthetic-v1/` and `runs/security-v1/`; reproduction output under `runs/reproduction-check/`).

### 2. Review one PDF with B0

```powershell
.\.venv\Scripts\python.exe -m contract_review review "your-contract.pdf" --output runs/my-contract.json
```

This CLI uses the offline B0 rules baseline; it does not call a model. It accepts any extractable PDF.

### 3. Rebuild the document structure index

```powershell
.\.venv\Scripts\python.exe -m contract_review document-metadata
```

This writes `data/processed/source-structure-v1/` and `runs/document-quality-v1/` without a model, token or VPN.

### 4. Other offline evaluation and audit commands

`python -m contract_review --help` lists all subcommands. The frozen-run audit commands use the recorded archives under `runs/` and make no model calls:

```powershell
.\.venv\Scripts\python.exe -m contract_review audit-reserved --archive runs\reserved-import\93dc9c65c574\reserved-results.zip
.\.venv\Scripts\python.exe -m contract_review audit-judge --result runs\judge-synthetic-v1\86f8089807bf\imported-judge-result.json
.\.venv\Scripts\python.exe -m contract_review audit-security --result runs\security-v1\46a683fe1155\imported-security-result.json
.\.venv\Scripts\python.exe -m contract_review compare-v1 --archive runs\V1-dev\9cf0851c90ae\imported-results.zip
.\.venv\Scripts\python.exe -m contract_review compare-v2 --archive runs\V2-dev\93cd24fbbb26\imported-results.zip
.\.venv\Scripts\python.exe -m contract_review compare-v21 --archive runs\V21-dev\2636a5cddeee\imported-results.zip
```

`prepare` (download/verify CUAD and prepare the fixed splits), `check-data` (hash and split checks), `eval` (B0 on the development set) and `schema` (write the JSON schema) are also available. See `contract_review/__main__.py` for arguments.

### 5. Live V2.1 runs (university VPN and token required)

Single development contract, with a prepared frozen input (no model calls are made until the token is supplied):

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\v21-batch\Run-V2.ps1 -InputFile inputs\08ff77afee05.json -OutputFile results\v21-sample-result.json
```

`-InputFile` and `-OutputFile` are resolved relative to `tools\v21-batch`. The runner prompts for your personal model API token (hidden), makes three category requests with at most one repair each, prints `Recommendation: ...` and saves the full report and traces.

Full V2.1 development batch (twenty development contracts, sixty cases, normally sixty requests and at most 120):

```powershell
.\tools\v21-batch\Run-V21-Batch.cmd
```

Results are written under `tools\v21-batch\results\` and collected into `v21-batch-results.zip`. Completed results are reused on resume. The batch manifest pins all inputs and runner checksums; do not edit the files under `tools\v21-batch\inputs\` or the runner scripts. Live reserved evaluation is the separate kit under `tools\reserved-evaluation/` (`README.txt`, `Run-Reserved.cmd`); the judge and security live runners are under `tools\judge-calibration/` and `tools\security-ablation/`. Do not rerun a completed reserved batch to select a better result.

The standalone demonstration kit `course-demo-kit` is delivered separately (it is not in this repository). With it placed next to this project:

```powershell
# Rehearse using recorded responses; no VPN, token or new model requests.
& '..\course-demo-kit\Run-Offline-Demo.cmd'

# Make fresh model calls while connected to the university VPN.
& '..\course-demo-kit\Run-Live-Demo.cmd'
```

The kit requires Windows PowerShell 5.1 and a browser, not Python. Offline mode is labeled `RECORDED REPLAY`; live mode is labeled `LIVE MODEL CALLS` and saves fresh outputs and traces under the kit's `results/live-<session>/`.

### 6. Offline runner self-tests

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\v21-batch\Run-Batch.ps1 -SelfTest
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\tools\reserved-evaluation\Run-Reserved.ps1 -SelfTest
```

These verify the frozen inputs, runner hashes and synthetic validator fixtures without model calls.

## Who did what

| Member | Responsibilities |
|---|---|
| Nian Yangyang | Data preparation and split management; model configuration and experiment execution; result analysis, error-case discussion and live model demonstration. |
| Wang Yixin | System integration and offline reproduction; report and citation checks; reliability and security analysis, and backup demonstration preparation. |

**Shared responsibilities:** project planning and coordination; documentation and presentation preparation; demonstration rehearsal and defense Q&A. The same assignments are recorded in machine-readable form in `docs/team-responsibilities.json`.
