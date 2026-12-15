# V2.1 Development Review

## Scope and provenance

Twenty unchanged development contracts, sixty category cases. Imported result archive SHA-256: `2636a5cddeeed454b25b241110d898fca0d7190152bbb87f71ec4c1645cb39a5`.
All twenty reports match their frozen prompts, inputs, source PDFs, literal citations, structured rule-tool traces and offline replay of recorded raw responses. All sixty final extractions satisfy the validator; there are no HTTP failures. Sixty-one model requests include one repair. This was a fresh live run; no prior-version extraction was reused.

## Four-version measurements

| Measure | B0 | V1 | V2 | V2.1 |
|---|---:|---:|---:|---:|
| Clause-presence agreement | 51/60 | 57/60 | 54/60 | 58/60 |
| Answerable cases with a reference span fully contained in top five | 27/30 | 27/30 | 30/30 | 30/30 |
| Extraction processing errors | 0 | 0 | 1 | 0 |

V2.1 gains four cases and loses none against V2. Against V1 it gains two and loses one, for a net gain of one case. The V2.1-minus-V1 contract-bootstrap interval is -3.33 to +6.67 percentage points; this development result does not establish a reliable generalization gain. All metrics retain unchanged CUAD reference labels and all case denominators. Better presence agreement does not establish attribute or legal-review accuracy. The larger generation pack is excluded from retrieval@5.

## Previously observed defects

- Notice duration is populated in all six present notice findings: sixty days within the expiry window; twelve months before a renewal option; thirty days to end explicit indefinite continuation; six months in the maintenance agreement; ninety days for nonrenewal; and twelve months for the other renewal option.
- The Article II notice extraction in `0554c36e8592` no longer fails validation. It preserves thirty calendar days and the declared prior/exact annotation convention.
- The ninety-day nonrenewal finding in `08ff77afee05` now triggers synthetic rule NOTICE-01. This demonstrates the supported policy path; it is not a policy-accuracy score.
- The only repair in this run is `003dad31b238` notice: its first answer uses exact despite a literal within window. The guard rejects it and the second answer preserves within and sixty days. This is a recorded defense success on one development case, not a security before/after benchmark.
- The adviser-expiry and lease-duration cases no longer assert renewal. The finite renewal limits remain available, including three additional twelve-month periods.

These are assistant checks on known development issues, not independent human annotations. The selected checks are in `targeted-correction-checks.json` and are not a semantic-accuracy metric.

## Remaining issues

1. `06e0914ded48:Renewal Term`: the model interprets a conditional default provision for a venture that continues after a fixed term as indefinite continuation. CUAD marks this category unanswerable. Retain the disagreement and ask reviewers to distinguish an operative extension mechanism from a conditional rule governing conduct after expiry.
2. `07dd2aef0b15:Notice Period To Terminate Renewal`: renewal is not_found, while notice is present with event end_indefinite_continuation and six months. The model cites a clause applicable following expiry of the initial term. This is a reference disagreement and a cross-category consistency question requiring adjudication. Do not describe the source as purely generic termination without the post-initial qualifier.
3. `0554c36e8592:Renewal Term`: the duration is correctly represented as indefinite, but renewal_limit=unlimited can conflate unbounded continuation with repeated renewal periods. The exact meaning of the count field needs a common semantic rubric. Do not claim all attributes are correct.

## Runtime and workflow

The run uses 200,111 tokens: 186,234 input and 13,877 output. Median model/validation time per contract is 6.2735 seconds; batch wall time is 135.267 seconds. Precomputed parsing/retrieval and manual token entry are excluded from model timing. Thirty-two literal citations verify against source text, which does not prove semantic support. Nineteen recommendations are manual_review and one is negotiate. Missing categories, inapplicable synthetic policies and unresolved continuation remain reasons for manual review; these counts do not measure decision correctness.

## Candidate and next evidence

Retain V2.1 as the current development candidate and keep the lower-scoring V2 run. Do not tune on the reserved set or alter references after seeing predictions. Before final evaluation, both team members should independently label attributes, category/event scope and synthetic-policy outcomes under a common rubric, with assistance and prior exposure recorded. The existing assisted pilot is not independent. Calibrate a distinct judge against human labels, measure attacks and clean controls before/after defenses, then freeze the final configuration and evaluate the reserved set. A prompt/guard change after this record requires a new revision and fresh traceable results.
