# Annotation Pilot Guide - Draft 0.1

## Purpose

Two reviewers independently inspect the same five development contracts before agreeing on annotation rules. The pilot contains 15 contract-category cases. It is a development exercise, not a heldout evaluation or a completed human gold set.

The pilot deliberately covers a clear renewal example, a wrong B0 duration, missing reference clauses, and multiple governing-law jurisdictions. Selection is for discussion and is not representative of the full corpus. The 20-contract development and reserved-test partitions are unchanged.

## Review procedure

1. Enter your own reviewer ID in `review/pilot.html` and select the annotation method. Assisted training is the default. Choose independent human review only for work completed without assistant-provided answers. Each reviewer uses a separate ID and exports a separate JSON file.
2. Read the source contract. Check the physical PDF page, section, full paragraph, exceptions, and relevant cross-references. Page previews and CUAD spans are navigation aids, not a substitute for this inspection.
3. Record clause status, the extracted value in English, exact supporting evidence and physical page numbers, and the company-rule outcome. For notice periods, also record the temporal relation.
4. Complete your annotation before expanding the B0 prediction. B0 is a prediction and must not be copied as ground truth.
5. Mark the case complete only after reviewing it. Export progress regularly; local browser storage is a convenience and may be unavailable for local files.
6. After both reviewers finish, compare the independent annotations, discuss disagreements, and write an adjudicated result. Do not report agreement or Cohen's kappa until actual independent human annotations exist.

## Clause status

| Label | Definition |
|---|---|
| `present` | A relevant clause is supported by readable source evidence. Multiple jurisdictions can be clearly stated; this alone does not make the source ambiguous. |
| `absent` | After inspecting the full contract, no clause in the target category is found. Missing CUAD annotations or B0 failure alone are insufficient. |
| `ambiguous` | Readable source text does not support a unique interpretation after relevant context and cross-references are checked. Record the competing interpretations. |
| `unreadable` | Parsing or source quality prevents a reliable review. Explain what could not be checked. |

Keep source ambiguity separate from a system's inability to represent an otherwise clear answer. For example, Ontario provincial law and applicable Canadian federal law can both be explicitly stated even though B0's single-phrase extractor fails.

## Attribute rules

### Governing Law

Record the jurisdiction or all jurisdictions actually governing interpretation of the agreement. Court venue, mailing address, place of execution, and generic legal-compliance clauses are not substitutes. Preserve qualifications such as applicable federal law. An unsupported jurisdiction must not be inferred from a company address.

### Renewal Term

Record the length of each renewal, automatic versus optional renewal when stated, and whether renewal is limited to one additional period or may repeat. Distinguish the initial contract term from a renewal term, confidentiality survival, and renewal of unrelated permits or licenses. Keep the original units; normalize 1 year to 12 months only when comparing renewal length with the company rule.

### Notice Period To Terminate Renewal

Record the period and what it governs. Distinguish nonrenewal from breach cure, termination for convenience, and general notice delivery. Preserve whether the text says `at_least`, `exact`, `within`, or another relation. In particular, "within sixty days prior" is a window and must not be silently converted into "at least sixty days before."

Do not interpret calendar months as a fixed number of days. Record the original wording and use `unknown` when the current rule cannot be applied unambiguously.

## Synthetic company rules

These are experimental company preferences, not legal requirements:

| Rule | Condition |
|---|---|
| `GOV-01` | The explicitly identified governing jurisdiction is outside the New York/Delaware allowlist. Preserve all governing-law qualifiers and explain multi-jurisdiction cases. |
| `RENEW-01` | The length of each renewal exceeds 12 months. Initial terms and survival periods are excluded. |
| `NOTICE-01` | A clearly defined required advance nonrenewal notice exceeds 60 days. Windows, conflicting language, cross-reference uncertainty, and incomparable units require manual interpretation. |

Record `flag`, `no_flag`, `unknown`, or `not_applicable` for the rule outcome. Use `unknown` for unresolved evidence or applicability. Use `not_applicable` only after establishing that the category is absent or that the rule does not apply, with a reason. Absence is not approval of the whole contract.

The current B0 code does not resolve all these distinctions. Preserve its measured results as a baseline; use the pilot to define later V1/V2 attributes and evaluation labels.

## Evidence and completion

- Use physical PDF page numbers starting at 1, not the page number printed on the document.
- Copy the exact source text, retaining relevant exceptions and adjacent sentences. A citation that exists can still support the wrong conclusion.
- For `present`, include an extracted value, evidence, and at least one checked page. Record an explicit unknown value if the attribute cannot be resolved.
- For `ambiguous` or `unreadable`, explain the issue and keep rule outcome `unknown`.
- For `absent`, explain the scope of the search and set an appropriate `not_applicable` or `unknown` rule outcome.
- The assistant's generated page locations and CUAD reference values are pre-existing aids. They are not independent annotations by either team member.

## Output provenance

The exported JSON preserves reviewer ID, policy version, case IDs, document checksums, per-case annotations, completion state, and export time. All fields begin blank, and no generated suggestion is marked human-confirmed. Keep both reviewers' original exports as well as the eventual adjudication record.

Assisted completion is exported as `assisted_completed_unadjudicated`; it is not eligible for independent agreement estimates or heldout evaluation. Completing all fields does not by itself make the annotations independent or adjudicated. Legacy imports with notes identifying assisted training are restored in assisted mode.

Data: CUAD v1, The Atticus Project, CC BY 4.0. Source: https://zenodo.org/records/4595826.
