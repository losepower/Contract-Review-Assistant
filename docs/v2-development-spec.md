# V2 Development Specification

## Evidence motivating the change

The frozen V1 development run covers 20 contracts and 60 category cases. Clause-presence agreement with unchanged CUAD annotations is 57/60, compared with B0's 51/60. Seven cases improve and one regresses. All 60 requests returned HTTP 200 and no repair requests were needed.

This primary metric does not establish correct attributes, temporal relations, or company-rule outcomes. V1 produces 18 manual-review recommendations and two negotiate recommendations. Program completeness is not a correctness label.

## Recorded failure modes

| Case | Observation | Required treatment |
|---|---|---|
| `003dad31b238:Notice Period To Terminate Renewal` | Source says within sixty days prior; V1 returns exact and no_flag. | Preserve the window and reject unsupported conversion into a fixed/minimum advance period. |
| `05215f08be84:Notice Period To Terminate Renewal` | No later than twelve months prior is returned as within. | Preserve the deadline relation and identify the notice event. Keep calendar units. |
| `0554c36e8592:Renewal Term` | A Contract Year definition is used to infer a twelve-month renewal, while Article II provides indefinite continuation after the initial term. | Represent indefinite continuation explicitly and distinguish a defined accounting/time unit from a renewal period. |
| `0554c36e8592:Notice Period To Terminate Renewal` | The notice query misses the Article II continuation/termination provision that the renewal query retrieves. | Share relevant term context across categories and include adjacent chunks. Preserve event-type distinctions. |
| `07dd2aef0b15:Renewal Term` | The eighteen-month period belongs to a separate master contract hire agreement referenced by the target maintenance agreement. | Record target-agreement identity and exclude unsupported transfer from a separate agreement. |
| `07dd2aef0b15:Notice Period To Terminate Renewal` | A general six-month termination clause is assigned to the renewal-notice category. | Identify what the notice controls before applying a company rule. |
| `0a5565b6c074:Renewal Term` | Up to three additional twelve-month periods are compressed into repeating. | Add an explicit finite renewal-count field and preserve optionality. |

These findings are assistant development error analysis, not independent human annotations. The existing CUAD reference labels and recorded B0/V1 outputs remain unchanged.

## Implementation and remaining evaluation

1. **Document context and retrieval.** Retain document identity and source offsets. Repair numbered-heading detection so addresses are not headings. Retrieve term/renewal/notice evidence jointly where appropriate, with neighboring context and physical page metadata. Freeze the new retrieval configuration before comparing results.
2. **Structured attributes.** Add continuation kind, finite repetition count, affected agreement, notice event, and explicit temporal relation. Preserve clear indefinite continuation as a fact rather than fabricating a period. Missing attributes remain unknown.
3. **Evidence consistency.** Validate literal citations and check explicit temporal operators against their source spans. Trace any detected contradiction; retry once or route to human review. Do not silently rewrite raw model outputs or labels.
4. **Policy lookup and tool contracts.** Define read-only retrieval and structured company-rule lookup interfaces, including inputs, outputs, failure states, and traces. Keep decisions bounded and human-controlled.
5. **Evaluation and security.** Use the same 60 development cases for B0/V1/V2 comparison. Report attribute and semantic issues separately from presence agreement, and retain regressions. Add documented attacks and clean controls with before/after measurements. Calibrate a separate judge against human labels. Run the reserved set after development choices are frozen.

Items 1-4 are implemented in the V2 development runner. Retrieval uses `retrieval_v2.py`; B0/V1 retrieval is unchanged. Offline tests cover the new boundaries and conservative report validation. The completed V2 kit made fresh requests for all twenty contracts; no V1 extraction is used as a V2 result. Tool contracts are included in `tools/v2-batch/tool-contracts.md`.

The V2 live development audit is complete: presence agreement is 54/60 versus V1 57/60, with three regressions and no presence gains. Top-five normalized reference containment improves to 30/30 answerable cases, but the notice schema loses numeric values and one extraction fails. See `docs/v2-error-analysis.md`.

The separately recorded V2.1 correction clarifies category-specific fields, narrows unsupported renewal inferences and rejects quantified notice omissions. Its live audit is also complete: 58/60 presence agreement, no final extraction errors, and all six present notices retain numeric duration. Compared with V1 it has two gains and one regression. See `docs/v21-development-review.md` for remaining reference disagreements and semantic caveats. V2.1 is a provisional development candidate. Independent review, security before/after, judge calibration and reserved-set evaluation remain outstanding; development tuning is not held-out performance.

## Reporting constraints

- Preserve original requests, responses, token usage, failures, and source checksums.
- Do not claim final accuracy from this development set.
- Do not compare precomputed-retrieval V1 timing directly with B0 end-to-end timing; report components and align the final measurement boundary.
- The three company preferences are synthetic. Any clarification of applicability must be versioned and applied consistently when comparing policy outcomes.
