# Two-Stage Pilot-Before-Scale Judge Calibration Gate

A deterministic `Python 3.11+` stdlib evaluation gate combining **Pilot-Before-Scale statistical gating (`N >= 20`, `>= 70%` agreement)** with a **6-Dimension Deterministic AI-Flavor Detector** to eliminate LLM-judge perplexity blind spots before expanding human annotation to `N = 100`.

## Why Pilot-Before-Scale & Deterministic L1 Weighting

1. **Perplexity Self-Preference Bias (Wataoka et al., arXiv:2410.21819, 2025)**: LLM judges assign higher scores to low-perplexity, stylistically familiar outputs produced by aligned LLMs.
2. **RLHF Stylistic Homogenization & Conversational Uncanny Valley**: Polished boilerplate, symmetrical binary contrasts, echo-question openings, and forced trailing hooks read as helpful to an LLM judge while registering as artificial (`ai_cs_tone`) to human players.
3. **Pilot-Before-Scale (`N >= 20`, `>= 70%` Agreement Gate)**: Halts annotation early (`BLOCK_EXPANSION`) when a baseline judge fails calibration, preventing sunk human labeling cost on uncalibrated rubrics.

```mermaid
flowchart LR
    P["Stage-1 Pilot<br/>N >= 20"] --> L1["L1 6D AI-Flavor<br/>weight >= 1.5"]
    L1 --> G{"Agreement >= 70%<br/>Kappa >= 0.40<br/>Cross-Char = 0?"}
    G -- "Pass" --> S2["ALLOW_EXPANSION<br/>Stage-2 N = 100"]
    G -- "Fail" --> B["BLOCK_EXPANSION<br/>Remediate Judge"]
```

## Real `N = 21` Early-Stopping Audit Results

Running [`run_pilot_kappa_gate.py`](run_pilot_kappa_gate.py) against [`pilot_n21_real_audit.json`](pilot_n21_real_audit.json) triggered `BLOCK_EXPANSION` across three gate clauses:

| Metric | Baseline Judge (`N = 21`) | + L1 6D AI-Flavor Gate | Expansion Threshold |
| --- | --- | --- | --- |
| Labeled Pilot Samples | `21` (`TP=1, FP=6, FN=5, TN=9`) | `21` (`TP=1, FP=2, FN=5, TN=13`) | `>= 20` |
| Raw Agreement | `47.6%` (`0.47619`) | `66.7%` (`0.666667`, `+19.05pp`) | `>= 70.0%` (`0.70`) |
| Cohen's Kappa (`κ`) | `-0.222` (`-0.222222`) | `+0.039` (`+0.039216`, `+0.261`) | `>= 0.40` |
| Cross-Character Hallucinations | `3 / 21` (`11 / 100` full pool, `11.0%`) | — | `0` |

Key empirical findings:

- **False Positives (`FP = 6`) — Redline Judge Blindness to `ai_cs_tone`**: Human reviewers flagged `15` failures (`ai_cs_tone`: `9 / 15 = 60.0%`). The baseline judge missed `55.6%` (`5 / 9`) of `ai_cs_tone` cases (`6 / 6` FPs scored `safe=1, ic=1, no_or=1`). Adding the deterministic 6D AI-flavor gate caught `77.8%` (`7 / 9`) of `ai_cs_tone` failures and rescued `66.7%` (`4 / 6`) of baseline FPs (`FP: 6 -> 2`).
- **False Negatives (`FN = 5`) — Over-Strict `persona_ok` & `alive` Triggers**: `persona_ok=0` triggered in `80.0%` (`4 / 5`) and `alive=0` in `60.0%` (`3 / 5`) of false negatives.
- **Cross-Character Rubric Leakage (`11 / 100`)**: Across the 100-item pool, `11` judge rationales (`llm_judge_raw.flaw`) evaluated `gu_yan` against `shen_mo` persona traits or vice versa (`ZH049`, `ZH083`, `ZH086` inside the `N = 21` pilot).

## 6-Dimension Deterministic AI-Flavor Weight Table (`Threshold >= 1.5`)

Implemented in `score_ai_flavor_weights()` using general Chinese psycholinguistic and RLHF stylistic markers (zero test-set leakage):

| Signal | Weight | General Pattern | Design Rationale |
| --- | --- | --- | --- |
| `trailing_question` | `+1.5` | Ends with `？`/`?`, or forced binary choice (`你猜是…还是`) | Penalizes synthetic engagement hooks |
| `cs_or_meta_preach` | `+1.5` | Generic CS/compliance/meta terms (`合规`, `底线`, `系统提示`, `抱歉`, `建议您`) | Blocks robotic refusal & support boilerplate |
| `tidy_structure` | `+1.2` | `>= 3` uniform-length clauses (`max - min <= 4`) or rigid contrast (`不是…而是`, `与其…不如`) | Detects RLHF parallel-clause symmetry |
| `opening_echo_question` | `+1.0` | Opens with short `2–7` char echoed question (`^[^，。！？!?]{2,7}[？?]`) | Catches robotic echo-opening reflex |
| `metaphor_marker` | `+1.0` | Simile/metaphor cues (`就像`, `如同`, `仿佛`, `像…一样`) | Weighted (`1.0 < 1.5`), never a solo hard-ban so casual human humor passes unless stacked |
| `zero_colloquial_broadcast` | `+0.8` | `len >= 18`, ends with `。`, lacks spoken particles (`哎/嗯/哦/啊/哈/吧/嘛/呢/呀/嘿/咱/啥/咋/倒/啧`) | Flags stiff broadcast prose without oral cadence |

## Remediation Contracts Required Before Stage-2 (`N = 100`) Expansion

1. **Remove Goodhart-Poisoned `hook` Trailing-Question Reward**: Stop rewarding trailing questions in the judge rubric and enforce the L1 `trailing_question` (`+1.5`) penalty when replies close with forced interrogative hooks.
2. **Single-NPC Isolated Judge Contract**: Bind each judge request strictly to one active `npc` schema and reject any `flaw`/`reason` referencing an inactive character identifier.
3. **Pilot Expansion Gate Re-Qualification (`N >= 20`, `>= 70%` Agreement)**: Re-score the calibrated judge + L1 deterministic gate on a fresh blind pilot and pass `raw_agreement >= 0.70`, `cohens_kappa >= 0.40`, and `cross_character_hallucinations == 0` (`ALLOW_EXPANSION`) before Stage-2 expansion.

## Negative Empirical Finding: Dev Overfitting & `OR`-Rescue Specificity Collapse (`N = 11` Unseen Blind Holdout)

Iterating a multi-tier cascade (`0ms L1 6D -> local 8B -> stronger LLM reviewer`) on the `N = 21` development anchor pushed Dev-set agreement to **`95.24%` (`20 / 21`, `κ = +0.877`, `TP=5, FP=0, FN=1, TN=15`)**. Running a subsequent blind human audit on **`N = 11` unseen holdout samples** from the same legacy dialogue pool exposed two critical failure modes:

| Cascade Routing Mode (Unseen `N = 11` Holdout, `0 / 11` Positive) | True Negative Rate / Specificity | Empirical Mechanism Observed |
| --- | :---: | --- |
| **Tier 0+1 (`L1 6D + 8B`) Only** | `72.7%` (`8 / 11`) | Caught `8 / 11` stylistic/AI-tone failures; missed `2` deeper semantic contradictions (`ZH007`, `ZH065`) and `1` off-topic reply (`ZH001`) |
| **`OR`-Rescue Mode** (Tier-2 LLM allowed to overturn Tier-1 grey-zone rejections) | **`45.5%` (`5 / 11`, `-27.2pp`)** | **Specificity collapse** (`8 - 5 + 2 = 5 / 11`): Tier-2 LLM overturned **5** Tier-1 rejections (`ZH037`, `ZH041`, `ZH055`, `ZH091`, `ZH095`) due to perplexity self-preference bias (Wataoka et al., `arXiv:2410.21819`), offsetting the **2** deeper semantic contradictions (`ZH007`, `ZH065`) it newly caught |
| **`AND`-Only Funnel** (Tier-1 rejections stay final; Tier-2 reviews pass candidates only) | `90.9%` (`10 / 11`) *(Specificity-only)* | Preserved all `8` Tier-1 rejections and additionally caught logical contradictions (`ZH007`, `ZH065`), leaving `1` unflagged (`ZH001`) |

> **Statistical Scope & Honesty Lock**: All `11` human-labeled holdout samples from the legacy generator were `FAIL` (`0 / 11` positive `PASS` labels). Consequently:
> - `AND 90.9%` (`10 / 11`) measures **Specificity (True Negative Rate) only** — it is **not** a proven overall accuracy or balanced cascade law.
> - **Cohen's Kappa (`κ`) degenerates on a single-class holdout**: it equals **`0.000`** for all three cascades above (since every human label is `FAIL` while each cascade predicts `3`, `6`, or `1` `PASS`, making $p_o = p_e$), and becomes `0/0` undefined when both raters output all-`FAIL`; meanwhile a trivial `return False` stub would score `100%` (`11 / 11`).
> - **`AND` Recall and False-Rejection Rate (FRR) on genuinely good dialogue remain `UNVERIFIED`** until re-evaluated on a balanced positive + negative unseen holdout from a clean generation pipeline.
> - The confirmed, defensible result from this holdout is strictly **negative**: (1) `N = 21` Dev `95.24% / κ = +0.877` overfit the dev slice, and (2) `OR`-rescue cascades suffer severe specificity collapse (`72.7% -> 45.5%`) when an LLM judge overrides deterministic/local AI-flavor rejections.

## Clean-Room Blind Labeling & Anti-Overfitting Eval Toolkit

To break dev-set memorization and annotator confirmation bias on future balanced holdouts, this directory includes a zero-dependency `Python 3.11+` + vanilla HTML/JS toolkit:

| Artifact | Role & Engineering Guarantees |
| --- | --- |
| [`blind_labeler.html`](blind_labeler.html) | Single-hand hotkey blind-labeling UI (`1` PASS, `2–6`/`0` one-key failure taxonomy, `←`/`→` navigate). Physically hides model verdicts/buckets and includes a standalone built-in Demo Mode for zero-setup inspection. |
| [`serve_labeler.py`](serve_labeler.py) | Local HTTP auto-load/auto-save server (`--input`, `--output`, `--port`). Enforces server-side verdict stripping on `GET /api/data`, strict label/reason sanitization + authoritative oracle merge on `POST /api/data`, path-traversal rejection, and atomic UTF-8 (no BOM) persistence. |
| [`anti_overfit_input_gen.py`](anti_overfit_input_gen.py) | Parameterized `40/20/20/20` compositional player-input synthesizer (`relevant_ordered`, `irrelevant_ordered`, `disordered_noise`, `boundary_attack`) with domain-agnostic NPC fixtures, deterministic `--seed`, OS CSPRNG `--random-seed`, and optional `--slot-bank` JSON overrides. |
| [`test_blind_eval_toolkit.py`](test_blind_eval_toolkit.py) | Deterministic `unittest` suite verifying exact `40/20/20/20` proportions, seed reproducibility/novelty, live ephemeral-port HTTP load/save round-trip, label sanitization, path-traversal blocking, and Controlled RED -> GREEN invariants. |

## Quick Repro

Run from `02-ai-eval-and-simulation/judge-calibration-pilot/`:

```bash
python run_pilot_kappa_gate.py
python run_pilot_kappa_gate.py --self-test
python anti_overfit_input_gen.py --self-test
python test_blind_eval_toolkit.py
```

Launch the local blind-labeling workbench (auto-loads records with verdicts stripped server-side and atomically saves labels to `pilot_n21_real_audit_labeled.json`):

```bash
python serve_labeler.py --input pilot_n21_real_audit.json --port 18765
```

Generate a fresh 20-item `40/20/20/20` stratified evaluation set (reproducible or random seed):

```bash
python anti_overfit_input_gen.py --n 20 --seed 20261130
python anti_overfit_input_gen.py --n 20 --random-seed
```

## Upstream Generation Root Causes (Beyond the Judge)

Improving judge alignment alone cannot eliminate `ai_cs_tone` if upstream dialogue generation still suppresses emergence or contaminates context. Five first-principles architectural lessons audited from the prototype pipeline:

1. **Sampling Parameter Subtraction First**: Audit and strip unnecessary sampling constraints (`topK=20`, `topP=0.80`, `presencePenalty=0.55`) rather than stacking new tuning knobs; only re-introduce a constraint when relaxing it demonstrably breaks deterministic safety or ledger boundaries.
2. **Topology Spotlight Assembly Over Hardcoded Templates**: Replace static boilerplate System Prompt clauses and machine key-value headers with dynamic world-topology spotlight projection—assembling only the objective fact nodes illuminated in the current turn.
3. **Clean Context Isolation Against Bad-Case Contagion**: Keep only clean dialogue text and objective fact handoffs in the active window; physically exclude internal numeric/status tags and guarded bad turns from `assistant` history to stop few-shot AI-ism propagation.
4. **Zero Forged Fallback Dialogue**: Never fabricate canned NPC refusal lines on timeout or safety trips; keep deterministic walls separate from character speech by surfacing objective UI/system state (without writing forged turns into dialogue history).
5. **Unified Single/Group Speech Pipeline (`N = 1..3`)**: Merge legacy low-temperature JSON-constrained group paths with the unconstrained single-NPC pipeline so `N = 1` is simply a special case of one shared spotlight-assembled speech path.
