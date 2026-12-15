# Independent Development Review Protocol

The prepared package is `review/independent-v1/`. Open `START-HERE.html`; the shared rubric is `rubric.html` (human-semantic-v1.0). It includes ten development source PDFs and thirty blank contract-category cases for each of two reviewers. It contains no CUAD answer spans, model outputs, previous annotations or credentials. Reserved contracts are excluded.

## Selection and exposure

The panel deliberately combines shorter documents and complex term/notice sources. This is a purposive development calibration panel, not a representative or held-out sample. Its definition, source hashes, text hashes and component hashes are in `review-manifest.json`. The five earlier assisted-pilot contracts are excluded. Previous reports or conversations may have exposed other selected cases; the interface cannot undo that exposure.

Each reviewer declares prior model/assistant/expert answers, answer assistance, and pre-review teammate discussion per case. An earlier exposed, assisted, discussed, incomplete or invalid case is excluded from independent agreement. A no-exposure declaration is self-report, not a certification. If the paired clean sample is insufficient or unbalanced, add further reviews rather than relabeling assisted work as independent. The original assisted pilot remains assisted and unadjudicated.

## Review and export

Use distinct reviewer IDs, separate reviewer slots and separate copies/devices. Both reviewers complete the same thirty cases; their case orders differ. Record values, source pages and literal evidence, category attributes for present clauses, rule applicability/outcome, reasons and exposure. Review the full source before declaring absence; preserve uncertainty rather than guessing. PDF extraction is a navigation aid. A manually verified PDF transcription requires an explicit mismatch explanation and remains a reviewer declaration.

Progress exports can be drafts. A completed export means the fields pass local completeness and evidence-existence checks, not that the labels are correct. Browser storage is optional convenience; keep JSON backups. The JSON format preserves each original declaration and does not mark any file as independent human gold or adjudicated.

Both people should export before comparing answers. Preserve their original JSON files and record later adjudication separately. Do not copy an answer into a second reviewer ID. The two files can be returned for agreement analysis; no agreement or kappa is reported before actual files exist.

## Agreement and later evaluation

Report case counts, valid completed pairs and independent-eligible pairs separately. Calculate raw agreement and Cohen's kappa on paired eligible nominal labels, with per-category denominators and prevalence. If labels are constant or a denominator is empty, kappa is undefined, not zero or one. Structured attributes need their own applicable-case masks; do not inflate agreement with two empty fields. Free-text paraphrases require semantic review rather than string-equality accuracy.

The human policy labels distinguish `not_applicable` and `unknown`; model output collapses both into `unknown`. Keep original human labels and state any mapping used for model comparison. The rubric explicitly treats renewal repetition counts as fixed-period attributes, not a count of indefinite continuation. Any later rubric change needs a new version and documented re-review.

Adjudicate disagreements against source evidence, including remaining category-scope and cross-category consistency questions. Agreement alone does not prove correctness. A distinct-model judge must be calibrated against the actual human labels; the existing source labels and assistant error checks do not replace this step. Security before/after tests and the final reserved evaluation remain outstanding.

## Implementation verification

`scripts/review_core.js` is shared by the browser and Node tests. Forty-two synthetic assertions cover page ranges, evidence existence, explicit PDF-transcription declarations, absent/unknown handling, finite counts, notice quantity, import identity, exposure exclusions and unadjudicated provenance. A separate isolated DOM-model test exercises all thirty routes, category fields, source links, blank defaults, save/restore, draft export, completion checks and reviewer-slot isolation. These tests generate no human labels and establish no course model-security result. A real browser could not be launched/access the local test page in this environment; visual and real-browser verification remain a delivery limitation.
