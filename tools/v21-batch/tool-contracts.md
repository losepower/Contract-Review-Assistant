# V2.1 Tool Contracts and Bounded Workflow

These tools are selected and invoked by application code. The language model extracts facts; it cannot execute arbitrary tool calls, change rules, write contracts or contact third parties. This is a bounded application workflow rather than autonomous model-selected tool use.

## retrieve_contract, version 2.0

Implementation: `contract_review/retrieval_v2.py`, `ContractRetrievalTool.query` in the project source. Read-only access to one document loaded from a pinned development PDF. No gold labels or reference answers are read by the tool.

Inputs: `contract_id`, `document_sha256`, one of the three exact category names, integer `top_k` from 1 to 5 (default 5), and `include_neighbors` boolean (default true). Identity is bound at tool construction. Cross-document queries are unavailable.

Outputs: `retrieval_top5` with up to five BM25 plus fixed lexical-reranking hits; `chunks` containing primary hits, term and complementary-category context, and available neighboring chunks, with at most ten chunks and 12,000 text characters. Chunks retain source physical page, offsets, section markers and stable IDs. The generation pack is ordered by source position. It is larger than the primary retrieval set and must not be reported as retrieval@5.

Errors: invalid category or top_k raises `INVALID_TOOL_INPUT`; PDF extraction, encryption or empty-document errors stop input preparation. A valid query with no matching chunks returns an empty result, not proof that the entire contract lacks a clause. There is no OCR fallback. Failed preparation does not silently substitute reference text.

Trace: tool/version, `offline_preparation` stage, input identity, primary and context chunk IDs, character count, error and elapsed seconds. Precomputed traces are included in each input and copied into result metadata. They do not represent calls made during the live model request.

## lookup_company_rule, version 2.0

Implementation: `Get-StructuredCompanyRule` in `V2-Core.ps1`. A read-only structured-data query filters the pinned JSON rule table by exact category and checks the expected policy version. It performs no model inference or external request.

Inputs: the frozen structured dataset embedded in the contract input, exact category, and expected policy version `synthetic-company-v0.1`.

Outputs: `{ok, rule, error}` with exactly one matching record. Records contain operation, rule ID, thresholds or jurisdiction allowlist, and eligible scopes/events/relations. The local validator applies the supported operation only after evidence and applicability checks.

Errors: `POLICY_VERSION_MISMATCH` or `RULE_NOT_FOUND_OR_AMBIGUOUS` returns `ok=false`; policy outcome stays unknown and the final recommendation requires human review. Invalid extraction schemas and citations are rejected before policy evaluation and do not trigger a successful rule lookup.

Trace: tool/version, `runtime_policy` stage, category and version, matched record and dataset version, structured error, latency. A lookup may occur again after a validation repair; all attempts are retained.

## Control and evidence boundaries

Each of the three categories has one model call and at most one validation repair. There are at most six calls per contract and 120 in a full first batch. HTTP/transport failure stops later model calls and saves unresolved findings. Exact supplied chunk IDs and whitespace-normalized literal quotes are mandatory for present findings. Physical pages and quote-specific sections are assigned locally, not trusted from model output.

Selected consistency guards reject known contradictions involving within/deadline relations, recognized durations, finite renewal counts and fixed-versus-indefinite continuation. Agreement scope and event identity still depend partly on the model's interpretation. Literal citation validity does not establish semantic correctness. Unknown interpretations never produce a complete no-flag recommendation.

The final action is a recommendation (`manual_review`, `negotiate` or `no_flag_within_scope`) within three categories. There are no signing, sending, approval, payment or contract-editing tools. A person must inspect the cited source and decide any consequential action.

V2.1 retains tool version 2.0 and the same thresholds; its policy engine version is 2.1. It adds a quantified-notice completeness guard. No source values are silently inserted into raw model responses.
