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

## Quick Repro

Run from `02-ai-eval-and-simulation/judge-calibration-pilot/`:

```bash
python run_pilot_kappa_gate.py
python run_pilot_kappa_gate.py --self-test
```

## Upstream Generation Root Causes (Beyond the Judge)

Improving judge alignment alone cannot eliminate `ai_cs_tone` if upstream dialogue generation still suppresses emergence or contaminates context. Five first-principles architectural lessons audited from the prototype pipeline:

1. **Sampling Parameter Subtraction First**: Audit and strip unnecessary sampling constraints (`topK=20`, `topP=0.80`, `presencePenalty=0.55`) rather than stacking new tuning knobs; only re-introduce a constraint when relaxing it demonstrably breaks deterministic safety or ledger boundaries.
2. **Topology Spotlight Assembly Over Hardcoded Templates**: Replace static boilerplate System Prompt clauses and machine key-value headers with dynamic world-topology spotlight projection—assembling only the objective fact nodes illuminated in the current turn.
3. **Clean Context Isolation Against Bad-Case Contagion**: Keep only clean dialogue text and objective fact handoffs in the active window; physically exclude internal numeric/status tags and guarded bad turns from `assistant` history to stop few-shot AI-ism propagation.
4. **Zero Forged Fallback Dialogue**: Never fabricate canned NPC refusal lines on timeout or safety trips; keep deterministic walls separate from character speech by surfacing objective UI/system state (without writing forged turns into dialogue history).
5. **Unified Single/Group Speech Pipeline (`N = 1..3`)**: Merge legacy low-temperature JSON-constrained group paths with the unconstrained single-NPC pipeline so `N = 1` is simply a special case of one shared spotlight-assembled speech path.
