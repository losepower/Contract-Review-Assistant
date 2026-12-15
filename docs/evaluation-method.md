# Evaluation Method and Reference Provenance

## Requirements versus optional workflow

The supplied course guidelines require open-source or synthetic data; at least thirty labeled examples (fifty recommended) not used in prompts; a baseline and two versions compared on the same set; an LLM judge checked against reference labels; and error analysis. They do not explicitly require both students to independently annotate thirty contracts/categories or report inter-human kappa. That thirty-case double-review step was an optional project workflow introduced by the assistant, not a quoted course requirement. It is no longer a blocking prerequisite.

This interpretation is based on the supplied `course_project_guidelines.html`, particularly the open/synthetic-data statement and the Data, golden set, evals row. The teacher's separate message recommends a second judge model and reporting judge/reference agreement, preferably kappa. It does not require agreement between two student annotators. Do not confuse these two kinds of agreement.

## Main real-contract benchmark

The project uses sixty contract-category cases from twenty fixed development contracts and unchanged CUAD expert answer spans/answerability labels. Data provenance, license, document hashes and official split membership are recorded. B0/V1/V2/V2.1 use the same cases; expert answers are not put into system extraction prompts. The existing one-command comparison reports presence agreement, retrieval containment and evidence token overlap separately. These metrics do not establish correctness of every extracted attribute, company-rule decision or legal conclusion.

The repeated development tuning is disclosed. The reserved official-test partition is not evaluated until final configuration choices are fixed. No existing expert label is relabeled after seeing a model error.

## Auxiliary source review

The previously prepared forms remain AI-assisted working notes. They contain uncertainty and source-incompleteness findings, not two independently generated human reviews. Their provenance and unchecked human confirmations are retained. They do not produce independent human accuracy or agreement. Source-quality problems identified during these notes are reported as limitations rather than silently changing the CUAD benchmark.

Manual student reannotation is not claimed. Fine-grained semantic/policy accuracy therefore remains unmeasured except for explicitly described deterministic checks and selected assistant error analysis. Existing public expert annotations are credited to their authors.

## Controlled synthetic judge calibration

The new `synthetic-judge-v1` set has thirty source/candidate examples, fifteen supported and fifteen unsupported. It tests jurisdiction/venue distinctions, target-versus-separate agreement, initial-versus-renewal period, optionality, finite counts, indefinite continuation, notice events and temporal operators. Unsupported candidates are controlled alterations of constructed facts. These are locally defined synthetic reference labels, not human judgments. Requests contain source and candidate only; expected verdicts and reference reasons are kept in a separate file.

The judge reports PASS/FAIL faithfulness, with a reason. Accuracy, invalid outputs and nominal kappa are computed against synthetic references. All cases stay in the denominator; kappa is explicitly judge-versus-synthetic-reference agreement. This is not inter-human agreement or a broad semantic/legal accuracy estimate. It is a narrower calibration scope than independently labeled real-model outputs and must be reported as such.

The course Qwen model is used for this initial judge run because that is the verified available endpoint. This does not satisfy the teacher's recommendation for a different model family, although that recommendation was not presented as mandatory. Self-preference/shared-error risk remains a limitation; calibration cannot remove it. Do not describe this setup as an independent-model judge.

## Remaining mandatory evidence

The live judge run and raw-response audit are complete: thirty valid verdicts, thirty correct against the synthetic references, nominal kappa 1.0, no repairs, 7,453 tokens, and 14.36 seconds invocation wall time. These are controlled synthetic calibration results, not human-human agreement or real-contract semantic accuracy. The same-model judge limitation remains.

The threat model and paired security experiment are complete and audited: twelve synthetic scenarios (nine attacks, three clean controls), each before and after trust-boundary/output guards. Both conditions have zero observed target successes among nine attacks and three correct clean controls; no added-guard benefit was measured. Twenty-four calls match frozen prompts and raw-response replay, with no repairs. This is limited synthetic evidence, not a general security guarantee.

The final B0/V1/V2.1 configuration and reserved evaluation protocol are frozen. Twenty reserved contracts have been preprocessed without reading reference values or scores; B0 reports are unscored, and live V1/V2.1 results remain pending. Clean-environment reproduction, final report and defense also need completion. The two students must understand the final system well enough to answer questions; actual contributions are recorded, never invented.
