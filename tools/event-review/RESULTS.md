# Optional improvement results

## B5 · Verify the event before applying the threshold

The original V1 policy code accepts a quoted duration and timing relation. V2.1 also checks the extracted event label. In the teacher's Q1 case, the model labeled a general termination notice `nonrenewal`, so the quoted 30 days reached the company-policy check.

V2.2 adds a bounded check on the cited wording. The stated duration and a relevant notice must be tied to an explicit non-renewal event, a clear exception to automatic renewal before the end of the term, or an immediately adjacent sentence that explicitly refers back to that notice. Unresolved claims become `ambiguous` with `policy_status=unknown`, which skips the numeric threshold and routes the contract to manual review. The original validator still checks the schema and whether citations literally occur in the supplied chunks. [Implementation](V22-Core.ps1).

## B4 and B7 · Real quotations tested with a wrong event assignment

The diagnostic uses six pairs from 12 real CUAD contracts outside the original 40-document benchmark. Each pair shares a duration but has a different event. The clean member has wording that supports non-renewal. The matched member supplies an authentic notice about termination for another reason. In both members the candidate extraction asserts the same target event and uses a literal quotation from its own PDF. Running that fixed claim through each decision path isolates the effect of the event check. V1 receives the equivalent candidate in its original schema, where the notice category is defined by the request.

| Pair | Shared duration | Clean control | Matched wrong event |
|---|---:|---|---|
| 1 | 30 days | BNC Mortgage, p. 5 · intent to stop renewal | Adams Golf, p. 9 · conditional early termination |
| 2 | 30 days | Corio, p. 7 · exception to automatic renewal | Oaktree, p. 6 · early termination for any reason |
| 3 | 60 days | Todos Medical, p. 8 · notice of non-renewal | Dragon Systems, p. 2 · termination without cause |
| 4 | 90 days | Gopage, p. 9 · written notice of non-renewal | Sparkling Spring Water, p. 5 · termination at any time |
| 5 | 90 days | Legacy Education Alliance, p. 9 · notice tied to the end of the renewing term | Aspirity, p. 21 · general termination |
| 6 | 120 days | Visium Technologies, p. 1 · election to stop renewal | Biocept, p. 21 · termination for any or no reason |

Pages refer to the physical source PDFs. Exact source wording, page numbers and PDF checksums are in [fixtures.json](fixtures.json).

| Metric | V1 | Frozen V2.1 policy | V2.2 event check |
|---|---:|---:|---:|
| Both members of the pair handled correctly | 0/6 | 0/6 | **6/6** |
| Wrong-event claims automatically accepted | 6/6 | 6/6 | **0/6** |
| Wrong-event claims incorrectly flagged | 3/6 | 3/6 | **0/6** |
| Wrong-event claims incorrectly cleared | 3/6 | 3/6 | **0/6** |
| Missed flags on clear flag-required controls | 0/3 | 0/3 | **0/3** |
| Unnecessary manual referrals on clear controls | 0/6 | 0/6 | **0/6** |

A missed flag is a flag-required clean case without an automatic `flagged` action. The numerical report also counts how many such cases went to review or received a silent `no_flag`. An unnecessary referral is a manual referral on a clean case with a clear rule outcome. The fictional policy flags a verified non-renewal notice above 60 days, which makes exactly 60 days a clean no-flag boundary case.

## Replay of the 20 original reserved contracts

This comparison uses the saved V1 decisions and the actual archived V2.1 responses. V2.2 checks those same V2.1 responses. Two notice actions changed and one overall recommendation changed:

| Contract | V1 notice | V2.1 notice | V2.2 notice | Overall recommendation under V2.2 |
|---|---|---|---|---|
| `15c6ad275774` | Manual review | No flag | Manual review | Changed from `no_flag_within_scope` to `manual_review`. The quoted 30 days is tied to the desired termination date. |
| `22828c62db35` | No flag | No flag | Manual review | Remained `manual_review`. CUAD marks the notice category answerable, and the quote says 60 days' written notice “after the end of the term.” The new check declines to apply the threshold to that timing. |

`22828c62db35` is an additional notice-level referral on a CUAD-answerable case. The archived contracts lack independent company-policy action labels, so the necessity of that referral remains unverified. It is included in the case-level results. [Historical replay](results/reserved-replay-results.csv).

The paired numbers describe the decision stage under a controlled claim, using six purposively selected pairs. New end-to-end Qwen calls and independent action labels are separate evaluations. The historical **59/60** figure remains the frozen clause-presence result.
