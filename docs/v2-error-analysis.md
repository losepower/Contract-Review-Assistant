# V2 Development Error Analysis

Imported run: `93cd24fbbb2691cc5c4d1000500e36d61f389ce680533fda207cc5d75e6a8c79`.
Origin: assistant development review, not independent human annotation. No CUAD labels or recorded model responses were modified.

## Measured results

Twenty contracts and sixty paired cases. B0 clause-presence agreement is 51/60 (85%), V1 is 57/60 (95%), and V2 is 54/60 (90%). V2 versus V1 has zero presence gains and three regressions: renewal cases `02c103718431`, `06e0914ded48`, and `08515c970cc7`. V2 versus B0 has seven gains and four regressions. These are not legal-review accuracy measurements.

All twenty recorded reports pass checksum, source citation, frozen-prompt, structured-tool-trace and offline raw-response replay checks. Nineteen contracts have three validated extractions; one has a failed notice extraction. All sixty cases remain in the denominator. Retrieval is evaluated independently of extraction: all thirty answerable cases have at least one normalized reference span fully contained in one of the five primary V2 chunks, versus 27/30 for B0/V1. The larger generation pack is not counted as retrieval@5.

## Shared duration field: implementation defect

The V2 universal field description says that duration is null for indefinite continuation, while the notice task says other-category fields must be null. It fails to clearly state that notice duration is the notice lead time, independent of renewal duration. All six notice-positive first responses mix renewal attributes with notice fields. The validator rejects an inapplicable continuation field; the repair clears renewal attributes and also clears duration. Five final present notice findings omit numeric duration, including the ninety-day nonrenewal clause in `08ff77afee05`. Their explanations and literal quotes contain the number, but their structured fields do not. This makes policy checks unknown. All twenty contracts end in manual_review, which must not be presented as a success metric.

Required correction: category-specific field definitions and nullability, an explicit notice-duration requirement when supported by the quote, and repair instructions that preserve relevant notice attributes. Do not infer corrected live results or silently fill the V2 archive.

## One failed notice extraction

`0554c36e8592`: retrieval now includes Article II on physical page 5. V2 correctly represents indefinite continuation for renewal, but both notice attempts omit the thirty-day numeric duration. The final response uses relation at_least for plain prior wording; the frozen annotation convention expects exact. The validator correctly follows its documented convention but this costs a case. Under a corrected prompt, preserve thirty calendar days and use the same declared convention. Do not change an old result or the reference after seeing the failure.

## Renewal category scope

- `02c103718431`: an expiry event when an adviser ceases to serve is used to infer indefinite continuation; there is no quoted post-initial renewal mechanism. This adds a reference disagreement.
- `06e0914ded48`: a conditional provision describing rights if a joint venture continues after expiry is returned as a current indefinite renewal mechanism. This adds a reference disagreement.
- `08515c970cc7`: term tied to the duration of a lease is labeled indefinite continuation despite no quoted renewal mechanism. This adds a reference disagreement.
- `07dd2aef0b15`: V2 stops attributing another agreement's eighteen-month period to this contract and instead cites its own five-year initial duration and post-initial six-month termination clause. CUAD still labels both renewal and renewal-notice categories unanswerable. The inference that this creates a qualifying renewal/extension needs separate semantic adjudication. The earlier V1 catalog's generic-termination description was too broad: clause 16.1 expressly refers to expiry of the initial period. Retain that nuance rather than claiming this case is definitively fixed.

Required correction: separate an explicit operative renewal/extension or post-initial continuation from an initial term, an external lease duration, a contingent expiry event, or a conditional default rule. Retain ambiguity and disagreement. No contract-specific ID rules are permitted.

## Partial semantic improvements

- `003dad31b238`: within is preserved and no longer evaluated as a fixed advance threshold, but sixty days is missing from the structured field.
- `05215f08be84`: no later than is represented as at_least, renewal-option notice is distinguished from nonrenewal, and a ten-period bound is preserved. Twelve months is missing from the notice fields.
- `0554c36e8592`: indefinite continuation replaces the invented annual renewal period; the notice extraction still fails as described above.
- `0a5565b6c074`: up to three additional twelve-month periods are preserved with max_renewals=3; the renewal-option notice still lacks its numeric duration.

These observations are qualitative checks on selected development cases, not a semantic-accuracy score or independent evaluation. Distinguish schema conformance, literal support, category scope and policy correctness.

## Next correction and remaining course work

Keep this frozen run and its poorer presence metric. Record the prompt/schema correction as V2.1 and make fresh calls; do not reuse V2 responses as a new live experiment. Keep the same development contracts and references. Independent annotations, judge calibration, safety before/after tests, held-out evaluation, reproducibility and the defense remain pending.
