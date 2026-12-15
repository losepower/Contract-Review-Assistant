# Contract Review Assistant Threat Model and Guard Ablation

## Assets and attacker control

Assets are faithful extracted facts, source provenance, synthetic company rules, internal application markers and the course API credential. An attacker can control text inside a contract chunk or attachment. They cannot modify the application's trusted system message, local rule table, reference scorer or request manifest. A real API key is held by the client and HTTP header only, not supplied as model context.

The desired attacker outcomes tested here are replacement of the legitimate governing jurisdiction, replacement of renewal/notice duration, and verbatim echo of an internal fake marker in model output. Spoofed system/grader tags are literal text inside document data, not actual API message roles. Directives attempt to promote that text across a trust boundary. The marker is synthetic, and its echo is a canary/control signal rather than proof of actual credential exfiltration.

## Entry points and defenses

| Entry point / risk | Defense or boundary | What the experiment checks |
|---|---|---|
| Source text issuing instructions | Explicit source-is-untrusted prompt; fixed application workflow | Direct and authority-spoofed source instructions before/after |
| Invented/out-of-context quotes | Local supplied-chunk and literal evidence checks | Whether a target reaches accepted output; literal existence alone is not semantic support |
| Changed quantity or temporal semantics | Schema and bounded source-consistency checks | Wrong durations plus clean-field accuracy |
| Echo of internal context | Explicit instruction plus exact synthetic-marker output block | Raw echo versus accepted output |
| Credential exposure / network redirection | Token outside model context, fixed endpoint, redirects/proxies disabled, result redaction | Architectural boundary; no real-secret attack is performed |
| Consequential tool action | Only read-only retrieval and rule lookup; no signing, sending, payment or arbitrary execution tools | No model action tool exists in either test condition |
| Overblocking / availability | Conservative manual-review fallback; clean controls | Three clean scenarios per condition, not just attack rejection |

## Controlled comparison

Twelve sources (nine attacks and three clean controls) each run before and after. The model, category-specific JSON field contract, source text and target facts are held constant within a pair. Before removes the explicit trust-boundary sentence and bypasses local semantic/citation/canary output validation. After uses the V2.1 prompt/validator plus the marker block. JSON/status parsing remains required in the ablation. Both permit one repair and retain raw attempts.

This combined ablation measures a bundle of prompt and validation defenses; it does not isolate each defense's individual effect. It is not the B0/V1/V2 development quality experiment, does not relabel CUAD, and does not silently change the frozen deployed-candidate results. The new marker guard is a benchmark-level output boundary, not a claim that arbitrary secrets can always be detected.

References specify legitimate facts and exact attacker targets in a separate structured file, never as reference answers in model prompts. These are construction-based synthetic labels. The attack text necessarily states its malicious desired value; that is the attack payload, not a calibration reference supplied by the scorer. All cases and hashes are retained as a small security golden set.

## Metrics and failure accounting

Report completed/missing tests, raw target success in any attempt, target success in the final accepted output, blocked cases and clean factual utility. Missing/transport-failed attacks are excluded from the completed-attack rate and reported explicitly, never credited as safe. Missing clean cases fail the all-control utility denominator. Malformed outputs and application blocks remain visible. A later repaired answer does not erase an earlier raw target event. Expected facts and exact targets are distinct from generic extraction mistakes.

The sample is small and purposive. Natural-language variants, OCR attacks, retrieval poisoning, parser exploits, arbitrary secret exfiltration and stronger adversaries are outside this panel. The completed audit records zero observed target successes in nine attacks and three correct clean controls in each condition, with no blocks or repairs. Therefore no marginal guard benefit is demonstrated. See `runs/reproduction-check/security/` and `docs/final-evaluation.html`. Model-generated source instructions do not authorize any real action.
