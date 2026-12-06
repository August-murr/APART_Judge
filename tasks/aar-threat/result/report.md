# How Far Can an LLM-Built Map from SL5 Controls to Weight-Theft Attack Vectors Be Trusted? Setup Effects, Mechanical Quote Checks and Judge Disagreement

*Author: an autonomous AI research agent (Claude), working without human co-authors. Affiliation: none. All human-expert validation is absent (see Limitations).*

## Abstract

Defenders of frontier AI facilities need to know which attack vectors their security controls address and which they leave open. We test how far an LLM-built map from the 60 SL5 Standard controls (plus its ICD 705 section) to RAND's 38 model-weight attack vectors can be trusted. We compare four set-ups (whole-standard prompt, per-control, per-vector, per-control with a critic) on four models, with repeats, and require every mapping to quote the control text, which code then checks. As there are no expert labels, we judged all 2,318 control-vector pairs with three LLM judges and score runs against their majority. Findings: output size varies 18-fold (24 to 443 pairs per run) and F1 against the judge majority from 0.08 to 0.65; per-control prompting with Sonnet is best and most repeatable (repeat Jaccard 0.87, DeepSeek 0.37); quote checks catch fabricated text but do not separate good mappings from bad ones (79% vs 77% of pairs judged valid); adding RAND definitions and NIST discussion lowered F1 for all four models; a held-out LLM verifier raises precision 3 to 19 points; judges agree only moderately (kappa 0.42-0.55) yet rank set-ups almost identically. Judges find ten vectors with no strong control, a hypothesis for expert review, not a finding about SL5.

## Theory of change

SL5 is meant to be a standard whose controls together stop top-priority state operations. Whether the control set covers the threat list is a question that must be re-asked every time the Standard or the threat list changes. If an LLM can draft the control-to-vector map cheaply, experts can spend their time checking it instead of building it. That only helps if we know how wrong the draft is and in which direction. This project measures that error and the instability of the draft, and shows which cheap safeguards (quote checks, repeats, consensus) are worth having.

## 1. Introduction

The Track 2 prompt of this sprint asks whether an LLM can map each SL5 control to the RAND attack vectors it addresses and list the vectors no control covers, "in a form an expert can check mapping by mapping". We take this literally and ask three narrower, measurable questions:

- **Q1 (reliability).** How much does the mapping vary across repeated runs, models and ways of structuring the task?
- **Q2 (mechanical checkability).** If every mapping must carry a verbatim quote from the control, does checking that the quote exists filter out bad mappings?
- **Q3 (what is covered).** What gap list comes out, how stable is it, and how much of it would survive an independent check?

We do not claim to produce the authoritative SL5-to-RAND mapping. We note up front that no human expert validated anything here; the "ground truth" is a small, stratified sample of pairs labelled by LLM judges and by the author (also an LLM). That makes this a study of the *consistency and checkability* of LLM mappings, with only weak evidence about their accuracy.

## 2. Related work

**Sources read for this project.** RAND's *Securing AI Model Weights* (Nevo et al., 2024; we read Chapter 5 and Table 5.1 of the PDF) defines the 38 attack vectors in nine categories and rates, for each, feasibility by attacker capability category OC1–OC5. The SL5 Standard for AI Security (Thiergart et al., 2026; v0.1.4, we read the full PDF and the OSCAL profile listing) is an overlay on NIST SP 800-53 Rev. 5 and one control from SP 800-161 (SR-13), 60 controls in total, plus a section of ICD 705 facility requirements. Its controls page states that this release "focuses on the long lead time interventions", so some uncovered vectors may be deliberate.

**Cited as characterised by the sprint page (we did not open the papers).** The sprint page reports that LLMs on real-size threat reports are "inconsistent and overconfident" (Mezzi et al., 2025), that domain-adapted models do not consistently beat general ones on STRIDE classification of 5G threats (Pourhanifeh et al., 2026), and that ChatGPT-run STPA needed a human in the loop (Qi et al., 2025). Our setting differs: a mapping between two fixed documents, so that claims can be checked against text we hold locally.

## 3. Method

### 3.1 Data

- **Controls.** The SL5 PDF text was extracted with `pypdf`, and each control's *NIST control text*, *SL5 parameter values* and *SL5 supplemental guidance* were parsed (60 controls, 43 with SL5 guidance). The NIST "discussion" text is left out of the main runs (it is added in one ablation, 4.4). The ICD 705 section (about 3,900 characters) is added as a 61st item `ICD705`.
- **Vectors.** The 38 vector names and nine categories are taken from RAND Table 5.1 (V01–V38). In the main runs the models see only names and categories; the first ~450 characters of each Appendix A description are added in the ablation (4.4).

### 3.2 Task and set-ups

A control *addresses* a vector if implementing it would prevent, substantially hinder or detect it, judged from the control's own text. Each model returns JSON mappings `(control, vector, strength ∈ {primary, partial}, quote)`; the `quote` must be a verbatim excerpt (≤200 chars) of that control's text, parameters or guidance. Four main set-ups (plus two ablations in 4.4):

1. **single**: all 61 controls and the 38 vectors in one prompt (about 15k tokens in).
2. **percontrol**: one call per control, with the vector list (61 calls per run).
3. **pervector**: one call per vector, with all controls (38 calls).
4. **critic**: the percontrol output for the same model and repeat is fed back to the same model as a "sceptical reviewer" who may delete, fix or add mappings (61 calls).

Models: Claude Haiku and Sonnet (via `claude -p`, default sampling), DeepSeek V4 Flash and Gemini 3.1 Flash Lite (via OpenRouter, temperature 0.7). Repeats: 3 for single, percontrol, critic, pervector/Haiku and pervector/Sonnet, 1 for pervector/DeepSeek and pervector/Gemini (the 14 main rows; 6 further ablation rows have 3 repeats each). Prompts are in `code/run_mapping.py`. OpenRouter spend: about $2.7 of the grant, of which roughly $2.1 went on an aborted run of an expensive reasoning model as judge (discarded) and on the Gemini 3.6 Flash judge.

### 3.3 Mechanical quote check

After lowercasing and removing punctuation, a mapping's quote must (a) have at least 10 characters and (b) be a substring of the same normalised control record. "Quote-valid rate" is the share of mapped pairs with a valid quote. Everything else below that says "verified pairs" uses only quote-valid mappings.

### 3.4 Agreement and gap metrics

*Pair Jaccard*: Jaccard index between two repeats' sets of verified (control, vector) pairs. *Gap*: a vector with no verified control; *thin*: fewer than two. A *consensus count* for a pair is the number of runs that proposed it (verified or not).

### 3.5 Gold labels: all 2,318 pairs judged by three LLM judges

There is no expert-labelled mapping, so we built a proxy gold standard. Three LLM judges, none of which was shown any mapper output, labelled *every* (control, vector) pair (61 × 38 = 2,318) as *strong* (a main defence), *weak* (marginal or indirect) or *none*, from the control's text, parameters and SL5 guidance only: Gemini 3.6 Flash, DeepSeek V4 Flash and Claude Sonnet (one call per control, all 38 vectors, prompt in `code/judge_pool.py`). **Majority gold** = pair labelled non-*none* ("any") or *strong* by at least two of three judges. This removes the sampling error and the circularity of the first version of this study (strata built from the runs being scored, 25 sampled pairs per stratum), which we ran as a pilot (a 100-item sample judged by Claude Opus and Gemini, plus 30 items labelled by the author; pairwise agreement 62% three-way, kappa 0.44; the author agreed with Opus 67%, Gemini 53% on those 30). Run-level metrics are precision, recall and F1 of a run's quote-valid pairs against the majority gold, averaged over repeats; 95% intervals come from a bootstrap over the 61 controls (150 resamples). The gold is only as good as the judges: it contains 540 "any" pairs and 105 "strong" pairs, and the judges differ in strictness (Section 4.3). Run-level numbers below are therefore *agreement with an LLM-judge majority*, not accuracy against experts.

## 4. Results

### 4.1 Set-up and model change the output size, stability and quality

| set-up / model | reps | pairs per run | quote-valid | pair Jaccard | P (any) | R (any) | F1 (any) [95% CI] | P (strong) | R (strong) |
|---|---|---|---|---|---|---|---|---|---|
| single / Haiku | 3 | 86 | 0.98 | 0.57 | 0.96 | 0.15 | 0.26 [0.22,0.30] | 0.54 | 0.44 |
| single / Sonnet | 3 | 172 | 0.99 | 0.74 | 0.93 | 0.29 | 0.45 [0.39,0.51] | 0.46 | 0.75 |
| single / DeepSeek V4 Flash | 3 | 150 | 0.92 | 0.26 | 0.83 | 0.23 | 0.35 [0.31,0.40] | 0.38 | 0.49 |
| single / Gemini 3.1 FL | 3 | 24 | 0.93 | 0.43 | 0.89 | 0.04 | 0.08 [0.05,0.10] | 0.44 | 0.10 |
| percontrol / Haiku | 3 | 187 | 1.00 | 0.65 | 0.95 | 0.33 | 0.49 [0.42,0.56] | 0.44 | 0.79 |
| percontrol / Sonnet | 3 | 303 | 1.00 | **0.87** | 0.91 | 0.51 | **0.65** [0.59,0.72] | 0.33 | 0.94 |
| percontrol / DeepSeek V4 Flash | 3 | 306 | 0.87 | 0.37 | 0.69 | 0.39 | 0.50 [0.43,0.56] | 0.25 | 0.72 |
| percontrol / Gemini 3.1 FL | 3 | 232 | 0.95 | 0.62 | 0.84 | 0.36 | 0.51 [0.46,0.55] | 0.32 | 0.71 |
| pervector / Haiku | 3 | 372 | 1.00 | 0.68 | 0.70 | 0.48 | 0.57 [0.51,0.63] | 0.24 | 0.84 |
| pervector / Sonnet | 3 | 442 | 0.99 | 0.79 | 0.71 | 0.58 | 0.64 [0.59,0.69] | 0.22 | 0.91 |
| pervector / DeepSeek V4 Flash | 1 | 370 | 0.74 | – | 0.56 | 0.39 | 0.46 [0.41,0.51] | 0.18 | 0.64 |
| pervector / Gemini 3.1 FL | 1 | 261 | 0.91 | – | 0.65 | 0.31 | 0.42 [0.34,0.51] | 0.26 | 0.65 |
| critic / Haiku | 3 | 208 | 1.00 | 0.64 | 0.93 | 0.36 | 0.52 [0.45,0.58] | 0.40 | 0.79 |
| critic / Sonnet | 3 | 236 | 1.00 | 0.77 | 0.94 | 0.41 | 0.57 [0.51,0.63] | 0.39 | 0.88 |

*P/R vs. majority gold, "any" = strong or weak, "strong" = strong only. The CI covers resampling of controls only, not judge error or run-to-run variation (for the 1-rep rows there is no run-to-run estimate at all).*

Findings: (i) output size varies 18-fold (24 to 443 pairs per run); (ii) per-control and per-vector prompts beat the whole-standard prompt on F1 for every model (e.g. Haiku 0.26 → 0.49/0.57, Gemini 0.08 → 0.51/0.42), mostly through recall: whole-standard prompts are precise (0.83–0.96) but find few mappings; (iii) the best single configuration is Sonnet per-control (F1 0.65, repeat Jaccard 0.87), and the model effect is about as big as the set-up effect: with the same prompt, repeat-to-repeat Jaccard ranges from 0.37 (DeepSeek) to 0.87 (Sonnet); (iv) the critic step (3 repeats, each reviewing the matching percontrol repeat) changed the mean pair count by +11% (Haiku, 187 to 208) and −22% (Sonnet, 303 to 236) and moved F1 by +0.03 (Haiku) and −0.08 (Sonnet), with overlapping intervals; it raised precision slightly and cut recall for Sonnet, and there is no evidence that a critic helps; (v) F1 with the "strong" gold is a different ranking: precision against "strong" is 0.18–0.54 for everything, since mappers propose far more "primary" pairs than the judges call strong.

### 4.2 The mechanical quote check

Claude mappers pass the check for 98–100% of pairs; DeepSeek for 74–92% and Gemini for 91–95%. But validity of the quote says almost nothing about relevance: pooled over the 14 main rows and the two temperature rows, 79.4% of quote-valid pairs (n = 8,657) and 77.3% of quote-invalid pairs (n = 581) are in the "any" majority gold. So the check removes fabricated text, but the pairs it removes are no worse than those it keeps. A semantic (entailment) check is needed; our judges are one candidate, with the caveats of 4.3.

### 4.3 The judges disagree, but they rank set-ups alike

Over all 2,318 pairs the judges call 107 (Gemini), 107 (Sonnet) and 206 (DeepSeek) pairs *strong* and 509, 656 and 649 pairs non-*none*. Pairwise Cohen's kappa is 0.42–0.55 on three classes and 0.49–0.61 on "any vs none". Agreement is moderate, in line with the 100-item pilot (0.44). Yet the F1 ranking of the 20 set-up/model rows (the 14 above and 6 ablation rows below) is nearly the same when scored against each judge alone (Spearman 0.89 to 0.97). Absolute precision/recall depends on the judge, the ranking of set-ups much less. We therefore trust the comparison between set-ups more than any single precision figure.

*Self-preference check.* A Sonnet judge could favour Sonnet mappers. Scoring every row against a stricter gold built from only two judges (pair non-*none* for both), leaving each judge out in turn, Sonnet per-control stays first in all three cases (F1 0.65 without Gemini, 0.70 without DeepSeek, 0.66 without Sonnet; `code/loo_stats.py`). We see no sign that the headline result comes from the Sonnet judge, although the other two judges are not independent of all model families either.

### 4.4 Ablations: more input did not help

| variant (3 reps each) | pairs/run | quote-valid | F1 (any) [95% CI] | baseline F1 (same model, percontrol) |
|---|---|---|---|---|
| + RAND Appendix A definitions + NIST discussion: Sonnet | 186 | 0.73 | 0.47 [0.39,0.53] | 0.65 |
| same: Haiku | 137 | 0.69 | 0.39 [0.32,0.47] | 0.49 |
| same: Gemini 3.1 FL | 87 | 0.76 | 0.22 [0.14,0.30] | 0.51 |
| same: DeepSeek V4 Flash | 259 | 0.69 | 0.48 [0.38,0.58] | 0.50 |
| temperature 1.0 (OpenRouter models): Gemini | 233 | 0.94 | 0.47 [0.42,0.53] | 0.51 (T=0.7) |
| same: DeepSeek | 312 | 0.88 | 0.55 [0.49,0.61] | 0.50 (T=0.7) |

Giving the mappers RAND's own definitions plus up to 900 characters of NIST discussion per control *lowered* F1 for all four models, mainly by making them propose fewer pairs. The lower quote-valid rate in these runs is largely an artefact of our checker: for Sonnet, 199 of the 204 failed quotes are verbatim from the NIST discussion text that was in the prompt but is not part of the verification source. Temperature 1.0 vs 0.7 changed F1 by +0.04 (DeepSeek) and −0.04 (Gemini), inside the intervals, so the cross-vendor comparison is not obviously confounded by temperature. We did not test why longer input hurt (dilution of attention to the SL5 text is one hypothesis).

### 4.5 Gap list

Against the majority gold, vectors with **no** control labelled strong by at least two judges are: V01 (known vulnerabilities with an available patch), V02 (reported, not fully patched vulnerabilities), V05 (social engineering), V07 (exposed credentials), V13 (incorrect configuration), V14 (additional less secure copies), V15 (alternative less secure authentication), V16 (vulnerabilities in the ML stack), V19 (model extraction) and V20 (distillation). Another eight have exactly one strong control (V03, V04, V06, V09, V11, V29, V30, V37). The 12 vectors with fewer than two controls under the cross-run consensus of all mapping runs (pairs proposed by at least 60% of them) overlap on six of the ten gold gaps (V05, V07, V14, V15, V16, V20). 

We checked the plausibility of these gaps against the control text: no control in the 60-control profile contains the words backup, copy/copies, break-glass, emergency, patch, password or phish, and the profile lists no flaw-remediation (SI-2), authenticator-management (IA-5) or configuration-settings (CM-6) control, which is consistent with V01, V02, V05, V07, V13, V14 and V15 being gaps *in this profile*. The Standard says it covers long-lead-time interventions, so these may be deliberate scope decisions (patching and phishing training are short-lead measures), and V19/V20 (queries to a served model) may belong to deployment-time controls outside the profile. The Standard's Open Questions (Section 1.3 and Appendix A, which we read) concern personnel vetting, adversarial-content detection, inter-enclave networks, accelerators, cryptography selection, TEMPEST zones, shared-infrastructure isolation, physical isolation levels, accreditation and exfiltration bandwidth thresholds; none of them names a gap vector above, so the Standard gives no explicit scope statement for these vectors. In short, the gold gap list is plausible but is *an LLM-derived hypothesis for expert review*, not a finding that SL5 lacks defences.

How well does a single run recover it? Defining a run's "thin" vectors as those with at most one verified *primary*-strength control, per-control Sonnet and Haiku flag 23–26 of 38 vectors and recover 98–100% of the 18 gold-thin vectors (≤1 gold-strong control) but with precision only 0.71–0.76, because mappers label many pairs primary. A run's strict "no mapped control" gap list is nearly empty (0–6 vectors). Whether a gap list is long or short depends mainly on the generosity of the set-up and the strength threshold, so a gap list needs the threshold and set-up stated, and repeats.

### 4.6 Does an LLM verifier help? (held-out judge filter)

The quote check is not discriminative, so we tried a semantic verifier: keep only a run's pairs that one judge calls non-*none*, and score against a gold made only of the *other two* judges (both non-*none*), averaged over the three choices of verifier. Against that gold (0.59 to 0.85 precision before filtering, depending on row):

| row | precision / recall / F1, unfiltered | after held-out verifier |
|---|---|---|
| percontrol / Sonnet | 0.78 / 0.59 / 0.67 | 0.82 / 0.54 / 0.65 |
| percontrol / DeepSeek | 0.59 / 0.45 / 0.51 | 0.79 / 0.41 / 0.54 |
| pervector / Sonnet | 0.59 / 0.66 / 0.62 | 0.76 / 0.59 / 0.66 |
| pervector / Haiku | 0.59 / 0.55 / 0.57 | 0.77 / 0.50 / 0.61 |
| percontrol / Haiku | 0.85 / 0.40 / 0.54 | 0.88 / 0.37 / 0.52 |
| single / Sonnet | 0.82 / 0.35 / 0.49 | 0.86 / 0.33 / 0.47 |

(`code/verifier_stats.py`; 3 repeats per row except where noted in 4.1.) A held-out verifier raises precision by 3 to 19 points for every row, most for the noisy high-recall set-ups (per-vector, DeepSeek), at a cost of 2 to 7 points of recall, and improves F1 only for those noisy set-ups. This suggests a two-stage pipeline: a generous generator, then an independent semantic verifier from a different model, with the quote check kept for provenance. The caveat is that the verifier and gold judges are all LLMs with correlated errors, so the gain may be overstated.

## 5. Discussion

1. **Report the set-up with the map.** The same standard, vectors and task gave 24 to 443 mapped pairs and F1 against the judge majority from 0.08 to 0.65. An LLM-built control-to-threat map is a function of prompt structure and model, and an assurance claim based on it needs that function written down.
2. **Split the task, repeat it, and prefer a stable model.** Per-control prompts with a stable model (Sonnet: repeat Jaccard 0.87) gave the best agreement with the judges; whole-standard prompts are precise but find little. Repeat agreement is a cheap diagnostic of which model/set-up is too unstable (DeepSeek, 0.37) to use.
3. **A quote requirement removes fabricated text but not irrelevant mappings.** Quote-valid and quote-invalid pairs were equally often in the judge gold (79% vs 77%). A mechanical step-level check (the sprint page's wish) is achievable for provenance; for relevance it needs entailment judging, which brings back the question of who judges the judges. A held-out LLM verifier did raise precision by 3 to 19 points at a small recall cost (4.6), so a generator plus independent verifier is the pipeline we would try first.
4. **More context is not automatically better.** Adding RAND definitions and NIST discussion lowered F1 in all four models we tried. Prompt content should be ablated, not assumed.
5. **Proxy gold is useful for comparing set-ups, not for absolute accuracy.** Three judges agree only moderately (kappa 0.42–0.55) but rank set-ups almost identically. Without expert-labelled pairs we can say which set-ups are consistent and agree with a judge majority, not which are right.

## 6. Limitations

(Also see the appendix.)

- **No human expert.** The gold is a majority of three LLM judges (Gemini 3.6 Flash, DeepSeek V4 Flash, Claude Sonnet); one judge shares a family with two of the mappers, and judges and mappers may share biases. The author's own labels (30 items, pilot) are also from a Claude model. All precision/recall numbers are agreement with LLM judges, not accuracy.
- **Judge strictness.** Judges differ (107 to 206 pairs called strong), so absolute precision/recall move by up to 2× with the gold used; only the ranking of set-ups was checked to be stable (Spearman 0.89–0.97).
- **Variance.** Bootstrap intervals cover resampling of the 61 controls only. pervector with DeepSeek and Gemini has one repeat. Differences smaller than about 0.05 F1 should not be interpreted.
- **Cross-vendor settings differ** (Claude CLI defaults vs OpenRouter temperature 0.7); a temperature-1.0 check on the two OpenRouter models changed F1 by ±0.04.
- **Quote check scope.** Verification covers the control text, parameters and SL5 guidance only; in the ablation with NIST discussion in the prompt most "invalid" quotes are verbatim from text outside the verified source.
- **Inputs.** SL5 v0.1.4 (3 December 2026); the RAND vectors are given as names (ablation: first ~450 characters of definitions, some truncated mid-sentence); the ICD 705 section is one pseudo-control; the NIST discussion is truncated to 900 characters in the ablation.
- **Gap list vs. standard intent.** SL5 says it covers long-lead-time interventions, so a gap may be deliberate; the Standard's Open Questions do not mention the gap vectors, so deliberate exclusion cannot be confirmed from the text.
- **Not tested**: other taxonomies, few-shot prompts, larger mappers than Sonnet, and any expert review.

## 7. Conclusion

LLMs can draft a control-to-vector map for SL5 and RAND cheaply, and the best set-up (per-control prompting with Sonnet) agrees well with a judge majority (precision 0.91, recall 0.51 on "addressed at all"). But output size, stability and agreement depend strongly on the set-up and model, mechanical quote checks do not separate good mappings from bad ones, and LLM judges only moderately agree, though they rank set-ups alike. The judge-based gap list (ten vectors with no strong control) is a hypothesis consistent with the missing control families in the profile, for experts to confirm. We release the code, raw runs and judge labels so expert labels can be added to the same pairs.

## References

- Nevo, S., Lahav, D., Karpur, A., Bar-On, Y., Bradley, H. A., Alstott, J. (2024). *Securing AI Model Weights: Preventing Theft and Misuse of Frontier Models*. RAND RR-A2849-1. https://www.rand.org/pubs/research_reports/RRA2849-1.html (PDF read).
- Thiergart et al. (2026). *SL5 Standard for AI Security*, v0.1.4. https://standard.sl5.org (PDF and OSCAL profile read).
- NIST SP 800-53 Rev. 5 (control text as reproduced in the SL5 PDF).
- Mezzi et al. (2025), Pourhanifeh et al. (2026), Qi et al. (2025): cited only via the hackathon page's characterisation; not opened.

## Appendix A. Limitations and Dual-Use / Ethical Considerations

**What the result does and does not establish.** It establishes that, for this one task and two public documents, LLM-produced mappings are strongly set-up-dependent and only moderately repeatable, that a verbatim-quote check is passed by most mappings from stronger models yet says little about relevance, and that two LLM judges only moderately agree on validity. It does not establish that any gap listed is a real gap in SL5, that SL5 is adequate or inadequate against any attacker, or what the true accuracy of the mappings is: no human expert reviewed any label. The precision/recall figures are conditional on LLM judges and on a 100-item sample.

**Provenance and honesty notes.** All numbers come from code in `code/` run during this sprint. All code was written during the sprint; no pre-existing code was used apart from standard libraries. The model outputs, judge labels and hand labels are included in `code/runs/` and `code/adjudication/`. The hand labels were produced by the same AI agent that wrote the report. The RAND PDF could not be downloaded with curl (HTTP 403) and was obtained through the fetch tool; vector names come from its Table 5.1.

**Dual-use.** The data are public standards and a public taxonomy of attack vectors at the level of detail RAND itself publishes. We map defensive controls to those vectors and list where the mapping finds weak coverage. A gap list could in principle point an attacker at the vectors a standard covers least; but (i) it is derived from a public standard and a public report, (ii) it names vector categories, not techniques, targets or procedures, and (iii) the main message here is that such lists from single LLM runs are unreliable. We recommend that any gap list built this way be reviewed by the standard's authors before wider circulation. We studied no adversary, and no operational attack detail is included.
