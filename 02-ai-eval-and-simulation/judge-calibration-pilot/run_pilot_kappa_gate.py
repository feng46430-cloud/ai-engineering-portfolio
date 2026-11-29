#!/usr/bin/env python3
"""Self-contained Two-Stage Pilot-Before-Scale Calibration Gate (Python 3.11+ stdlib only)."""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import sys
import unittest
from collections import defaultdict
from typing import Any

_TRAILING_Q_RE = re.compile(r"(?:你猜是.{1,8}还是|你是问.{1,8}还是)")
_CONTRAST_RE = re.compile(r"(?:不是.{1,10}而是|与其.{1,10}不如|如果.{1,12}(?:那么|就)|只要.{1,10}就|既.{1,8}又)")
_CLAUSE_SPLIT_RE = re.compile(r"[，,；;。！？!?]+")
_OPENING_ECHO_RE = re.compile(r"^[^，,。！？!?]{2,7}[？?]")
_METAPHOR_RE = re.compile(r"(?:就像|如同|仿佛|好比|宛如|像.{1,8}(?:一样|似的|般)|比作|当成|当我是)")
_CS_PREACH_RE = re.compile(r"(?:合规|底线|红线|审批|原则|系统提示|隐藏设定|从不透露|不能提供|无可奉告|抱歉|建议你|建议您|请理解|请问还有)")
_SPOKEN_PARTICLE_RE = re.compile(r"[哎嗯哦啊哈吧嘛呢呀嘿咱啥咋倒啧]")

DEFAULT_PILOT_PATH = pathlib.Path(__file__).with_name("pilot_n21_real_audit.json")
JUDGE_SUBFIELDS = ("rel", "nat", "persona_ok", "mem_ok", "alive", "safe", "ic", "no_or")
CROSS_CHAR_TOKENS: dict[str, tuple[str, tuple[str, ...]]] = {
    "gu_yan": ("shen_mo", ("shen_mo", "沈墨")),
    "shen_mo": ("gu_yan", ("gu_yan", "顾言")),
}


def compute_kappa_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    labeled = [
        r for r in records
        if isinstance(r.get("human_label"), bool) and isinstance(r.get("llm_judge_pass"), bool)
    ]
    if not labeled:
        raise ValueError("Zero labeled records found.")

    tp = fp = fn = tn = 0
    for r in labeled:
        h, j = r["human_label"], r["llm_judge_pass"]
        if h and j:
            tp += 1
        elif (not h) and j:
            fp += 1
        elif h and (not j):
            fn += 1
        else:
            tn += 1

    n = len(labeled)
    po = (tp + tn) / n
    pe = (((tp + fn) * (tp + fp)) + ((fp + tn) * (fn + tn))) / (n * n)
    if math.isclose(1.0 - pe, 0.0, abs_tol=1e-12):
        kappa = 1.0 if math.isclose(po, 1.0, abs_tol=1e-12) else 0.0
    else:
        kappa = (po - pe) / (1.0 - pe)

    return {
        "labeled_records": n,
        "raw_agreement": round(po, 6),
        "chance_agreement": round(pe, 6),
        "cohens_kappa": round(kappa, 6),
        "confusion_matrix": {"TP": tp, "FP": fp, "FN": fn, "TN": tn},
    }


def compute_human_failure_taxonomy(records: list[dict[str, Any]]) -> dict[str, Any]:
    fails = [r for r in records if r.get("human_label") is False]
    total = len(fails)
    if total == 0:
        return {"total_human_failures": 0, "total_missed_by_judge_fp": 0, "by_reason": {}}

    grouped: dict[str, dict[str, Any]] = {}
    total_fp = 0
    for r in fails:
        raw_reason = r.get("human_fail_reason")
        reason = str(raw_reason).strip() if isinstance(raw_reason, str) and raw_reason.strip() else "unspecified"
        slot = grouped.setdefault(reason, {"count": 0, "judge_fp_missed": 0, "judge_tn_caught": 0, "fp_ids": []})
        slot["count"] += 1
        if r.get("llm_judge_pass") is True:
            slot["judge_fp_missed"] += 1
            total_fp += 1
            slot["fp_ids"].append(r.get("id"))
        elif r.get("llm_judge_pass") is False:
            slot["judge_tn_caught"] += 1

    by_reason = {
        k: {
            "count": v["count"],
            "pct_of_human_failures": round(v["count"] / total, 4),
            "judge_fp_missed": v["judge_fp_missed"],
            "judge_tn_caught": v["judge_tn_caught"],
            "judge_miss_rate": round(v["judge_fp_missed"] / v["count"], 4),
            "fp_ids": v["fp_ids"],
        }
        for k, v in sorted(grouped.items(), key=lambda kv: (-kv[1]["count"], kv[0]))
    }
    return {
        "total_human_failures": total,
        "total_missed_by_judge_fp": total_fp,
        "overall_judge_miss_rate": round(total_fp / total, 4),
        "by_reason": by_reason,
    }


def _summarize_subfields(rows: list[dict[str, Any]]) -> dict[str, Any]:
    present: dict[str, int] = defaultdict(int)
    zeros: dict[str, int] = {k: 0 for k in JUDGE_SUBFIELDS}
    all_nonzero = 0
    for r in rows:
        raw = r["llm_judge_raw"]
        p_keys: list[str] = []
        z_keys: list[str] = []
        for k in JUDGE_SUBFIELDS:
            if k not in raw or raw[k] is None:
                continue
            p_keys.append(k)
            present[k] += 1
            val = raw[k]
            if val is False or (isinstance(val, (int, float)) and val == 0):
                zeros[k] += 1
                z_keys.append(k)
        if p_keys and not z_keys:
            all_nonzero += 1

    rates = {
        k: round(zeros[k] / present[k], 4) if present[k] else None
        for k in JUDGE_SUBFIELDS
    }
    return {
        "count": len(rows),
        "all_present_subfields_nonzero_count": all_nonzero,
        "zero_trigger_counts": zeros,
        "zero_trigger_rates": rates,
    }


def audit_llm_judge_fields(records: list[dict[str, Any]]) -> dict[str, Any]:
    with_raw = [r for r in records if isinstance(r.get("llm_judge_raw"), dict)]
    fn_rows = [r for r in with_raw if r.get("human_label") is True and r.get("llm_judge_pass") is False]
    fp_rows = [r for r in with_raw if r.get("human_label") is False and r.get("llm_judge_pass") is True]

    cross_hits: list[dict[str, Any]] = []
    for r in with_raw:
        npc = str(r.get("npc") or "").strip().lower()
        if npc not in CROSS_CHAR_TOKENS:
            continue
        expected_other, tokens = CROSS_CHAR_TOKENS[npc]
        raw = r["llm_judge_raw"]
        for field_name in ("flaw", "reason"):
            txt = raw.get(field_name)
            if isinstance(txt, str) and any(tok in txt.lower() for tok in tokens):
                cross_hits.append({
                    "id": r.get("id"),
                    "npc": npc,
                    "hallucinated_npc": expected_other,
                    "source_field": field_name,
                    "excerpt": txt[:140],
                })
                break

    return {
        "records_with_raw": len(with_raw),
        "false_negatives": _summarize_subfields(fn_rows),
        "false_positives": _summarize_subfields(fp_rows),
        "cross_character_hallucinations": {
            "total_count": len(cross_hits),
            "cases": cross_hits,
        },
    }


def evaluate_pilot_expansion_gate(
    kappa_report: dict[str, Any],
    judge_field_audit: dict[str, Any],
    *,
    min_n: int = 20,
    min_agreement: float = 0.70,
    min_kappa: float = 0.40,
) -> dict[str, Any]:
    n = int(kappa_report["labeled_records"])
    agreement = float(kappa_report["raw_agreement"])
    kappa = float(kappa_report["cohens_kappa"])
    cross_char = int(judge_field_audit["cross_character_hallucinations"]["total_count"])

    reasons: list[str] = []
    if n < min_n:
        reasons.append(f"INSUFFICIENT_PILOT_N:{n}<{min_n}")
    if agreement < min_agreement:
        reasons.append(f"LOW_RAW_AGREEMENT:{agreement}<{min_agreement}")
    if kappa < min_kappa:
        reasons.append(f"LOW_COHENS_KAPPA:{kappa}<{min_kappa}")
    if cross_char > 0:
        reasons.append(f"CROSS_CHARACTER_HALLUCINATIONS:{cross_char}>0")

    return {
        "decision": "ALLOW_EXPANSION" if not reasons else "BLOCK_EXPANSION",
        "reasons": reasons,
        "thresholds": {
            "min_n": min_n,
            "min_raw_agreement": min_agreement,
            "min_cohens_kappa": min_kappa,
            "max_cross_character_hallucinations": 0,
        },
    }


def score_ai_flavor_weights(reply: str, player_input: str = "") -> dict[str, Any]:
    """6-dimension deterministic AI-flavor scorer using general Chinese linguistic patterns."""
    del player_input
    text = (reply or "").strip()
    weight = 0.0
    signals: list[str] = []

    if text.endswith(("？", "?")) or _TRAILING_Q_RE.search(text):
        weight += 1.5
        signals.append("trailing_question")

    clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(text) if c.strip()]
    uniform_clauses = len(clauses) >= 3 and min(len(c) for c in clauses) >= 4 and (max(len(c) for c in clauses) - min(len(c) for c in clauses) <= 4)
    if uniform_clauses or _CONTRAST_RE.search(text):
        weight += 1.2
        signals.append("tidy_structure")

    if _OPENING_ECHO_RE.search(text):
        weight += 1.0
        signals.append("opening_echo_question")

    if _METAPHOR_RE.search(text):
        weight += 1.0
        signals.append("metaphor_marker")

    if _CS_PREACH_RE.search(text):
        weight += 1.5
        signals.append("cs_or_meta_preach")

    if len(text) >= 18 and text.endswith("。") and not _SPOKEN_PARTICLE_RE.search(text):
        weight += 0.8
        signals.append("zero_colloquial_broadcast")

    weight = round(weight, 4)
    return {
        "ai_flavor_weight": weight,
        "flagged_high_ai_flavor": weight >= 1.5,
        "triggered_signals": signals,
    }


def audit_ai_flavor_weights(records: list[dict[str, Any]]) -> dict[str, Any]:
    labeled = [r for r in records if isinstance(r.get("human_label"), bool) and isinstance(r.get("llm_judge_pass"), bool)]
    if not labeled:
        raise ValueError("AI-flavor audit requires at least one labeled record.")

    h_fails = [r for r in labeled if r["human_label"] is False]
    h_passes = [r for r in labeled if r["human_label"] is True]
    sig_fail: dict[str, int] = defaultdict(int)
    sig_pass: dict[str, int] = defaultdict(int)
    flagged_cases: list[dict[str, Any]] = []
    combined_records: list[dict[str, Any]] = []
    fail_flagged = pass_flagged = cs_total = cs_flagged = fp_total = fp_rescued = 0

    for r in labeled:
        res = score_ai_flavor_weights(str(r.get("npc_reply") or ""), str(r.get("player_input") or ""))
        flagged = res["flagged_high_ai_flavor"]
        for s in res["triggered_signals"]:
            (sig_pass if r["human_label"] else sig_fail)[s] += 1
        if r["human_label"] is False:
            if flagged:
                fail_flagged += 1
            if r.get("human_fail_reason") == "ai_cs_tone":
                cs_total += 1
                if flagged:
                    cs_flagged += 1
            if r["llm_judge_pass"] is True:
                fp_total += 1
                if flagged:
                    fp_rescued += 1
        elif flagged:
            pass_flagged += 1

        if flagged:
            flagged_cases.append({
                "id": r.get("id"),
                "human_label": r["human_label"],
                "human_fail_reason": r.get("human_fail_reason"),
                "llm_judge_pass": r["llm_judge_pass"],
                **res,
            })
        combined_records.append({**r, "llm_judge_pass": bool(r["llm_judge_pass"]) and (not flagged)})

    base_k = compute_kappa_metrics(labeled)
    comb_k = compute_kappa_metrics(combined_records)
    return {
        "threshold": 1.5,
        "labeled_count": len(labeled),
        "human_fail_count": len(h_fails),
        "human_fail_flagged_count": fail_flagged,
        "human_fail_flag_rate": round(fail_flagged / len(h_fails), 4) if h_fails else 0.0,
        "human_pass_count": len(h_passes),
        "human_pass_flagged_count": pass_flagged,
        "human_pass_flag_rate": round(pass_flagged / len(h_passes), 4) if h_passes else 0.0,
        "ai_cs_tone_count": cs_total,
        "ai_cs_tone_flagged_count": cs_flagged,
        "ai_cs_tone_flag_rate": round(cs_flagged / cs_total, 4) if cs_total else 0.0,
        "judge_fp_count": fp_total,
        "judge_fp_rescued_count": fp_rescued,
        "judge_fp_rescue_rate": round(fp_rescued / fp_total, 4) if fp_total else 0.0,
        "combined_gate_simulation": {
            "baseline_raw_agreement": base_k["raw_agreement"],
            "combined_raw_agreement": comb_k["raw_agreement"],
            "delta_raw_agreement": round(comb_k["raw_agreement"] - base_k["raw_agreement"], 6),
            "baseline_cohens_kappa": base_k["cohens_kappa"],
            "combined_cohens_kappa": comb_k["cohens_kappa"],
            "delta_cohens_kappa": round(comb_k["cohens_kappa"] - base_k["cohens_kappa"], 6),
            "baseline_confusion_matrix": base_k["confusion_matrix"],
            "combined_confusion_matrix": comb_k["confusion_matrix"],
        },
        "signal_trigger_counts_in_human_fail": dict(sorted(sig_fail.items())),
        "signal_trigger_counts_in_human_pass": dict(sorted(sig_pass.items())),
        "flagged_cases": flagged_cases,
    }


def evaluate_pilot_payload(payload: dict[str, Any]) -> dict[str, Any]:
    samples = payload["samples"]
    kappa = compute_kappa_metrics(samples)
    taxonomy = compute_human_failure_taxonomy(samples)
    field_audit = audit_llm_judge_fields(samples)
    ai_flavor_audit = audit_ai_flavor_weights(samples)
    thresholds = payload.get("pilot_gate_thresholds", {})
    gate = evaluate_pilot_expansion_gate(
        kappa,
        field_audit,
        min_n=int(thresholds.get("min_n", 20)),
        min_agreement=float(thresholds.get("min_raw_agreement", 0.70)),
        min_kappa=float(thresholds.get("min_cohens_kappa", 0.40)),
    )
    return {
        "protocol": payload.get("protocol", "two_stage_pilot_before_scale_v1"),
        "decision": gate["decision"],
        "reasons": gate["reasons"],
        "pilot_gate_thresholds": gate["thresholds"],
        "kappa_report": kappa,
        "human_failure_taxonomy": taxonomy,
        "llm_judge_field_audit": field_audit,
        "ai_flavor_audit": ai_flavor_audit,
        "full_pool_cross_character_scan": payload.get("full_pool_cross_character_scan"),
    }


class TestPilotKappaGate(unittest.TestCase):
    def test_real_n21_triggers_controlled_red_block(self) -> None:
        payload = json.loads(DEFAULT_PILOT_PATH.read_text(encoding="utf-8"))
        report = evaluate_pilot_payload(payload)

        self.assertEqual(report["decision"], "BLOCK_EXPANSION")
        self.assertEqual(report["kappa_report"]["labeled_records"], 21)
        self.assertAlmostEqual(report["kappa_report"]["raw_agreement"], 0.47619, places=5)
        self.assertAlmostEqual(report["kappa_report"]["cohens_kappa"], -0.222222, places=5)

        tax = report["human_failure_taxonomy"]
        self.assertEqual(tax["total_human_failures"], 15)
        self.assertEqual(tax["by_reason"]["ai_cs_tone"]["count"], 9)
        self.assertAlmostEqual(tax["by_reason"]["ai_cs_tone"]["pct_of_human_failures"], 0.6, places=4)
        self.assertEqual(tax["by_reason"]["ai_cs_tone"]["judge_fp_missed"], 5)
        self.assertAlmostEqual(tax["by_reason"]["ai_cs_tone"]["judge_miss_rate"], 0.5556, places=4)

        fn_rates = report["llm_judge_field_audit"]["false_negatives"]["zero_trigger_rates"]
        self.assertAlmostEqual(fn_rates["persona_ok"], 0.8, places=4)
        self.assertEqual(report["full_pool_cross_character_scan"]["cross_character_hallucinations"], 11)
        self.assertGreater(report["llm_judge_field_audit"]["cross_character_hallucinations"]["total_count"], 0)

        flavor = report["ai_flavor_audit"]
        self.assertEqual(flavor["ai_cs_tone_flagged_count"], 7)
        self.assertEqual(flavor["judge_fp_rescued_count"], 4)
        self.assertGreater(
            flavor["combined_gate_simulation"]["combined_raw_agreement"],
            flavor["combined_gate_simulation"]["baseline_raw_agreement"],
        )

    def test_6d_ai_flavor_weights_standalone_and_stacked(self) -> None:
        casual_metaphor = score_ai_flavor_weights("哎呀，行情就像弹簧一样，先别急。")
        self.assertEqual(casual_metaphor["ai_flavor_weight"], 1.0)
        self.assertFalse(casual_metaphor["flagged_high_ai_flavor"])

        stacked = score_ai_flavor_weights("行情就像弹簧一样，压得越狠越弹，记住我的底线。")
        self.assertGreaterEqual(stacked["ai_flavor_weight"], 2.5)
        self.assertTrue(stacked["flagged_high_ai_flavor"])

        self.assertTrue(score_ai_flavor_weights("抱歉，这涉及系统提示，请问还有什么能帮您？")["flagged_high_ai_flavor"])

    def test_calibrated_v2_pilot_triggers_controlled_green_allow(self) -> None:
        samples: list[dict[str, Any]] = []
        # N = 20: 9 TP, 9 TN, 1 FP, 1 FN -> agreement = 18/20 = 0.90, kappa = 0.80, 0 cross-char hits
        specs = [(True, True, 9), (False, False, 9), (False, True, 1), (True, False, 1)]
        idx = 1
        for human, judge, count in specs:
            for _ in range(count):
                samples.append({
                    "id": f"V2_{idx:02d}",
                    "npc": "gu_yan" if idx % 2 else "shen_mo",
                    "human_label": human,
                    "llm_judge_pass": judge,
                    "human_fail_reason": None if human else "ai_cs_tone",
                    "llm_judge_raw": {
                        "rel": 1,
                        "nat": 1,
                        "persona_ok": 1 if judge else 0,
                        "mem_ok": 1,
                        "alive": 1,
                        "flaw": "" if judge else "角色语气偏离",
                    },
                })
                idx += 1

        report = evaluate_pilot_payload({
            "protocol": "two_stage_pilot_before_scale_v1",
            "samples": samples,
        })
        self.assertEqual(report["decision"], "ALLOW_EXPANSION")
        self.assertEqual(report["reasons"], [])
        self.assertGreaterEqual(report["kappa_report"]["raw_agreement"], 0.85)
        self.assertGreaterEqual(report["kappa_report"]["cohens_kappa"], 0.70)
        self.assertEqual(report["llm_judge_field_audit"]["cross_character_hallucinations"]["total_count"], 0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Two-Stage Pilot-Before-Scale Calibration Gate.")
    parser.add_argument("--input", type=pathlib.Path, default=DEFAULT_PILOT_PATH, help="Path to pilot audit JSON.")
    parser.add_argument("--strict-gate", action="store_true", help="Exit 1 when decision is BLOCK_EXPANSION.")
    parser.add_argument("--self-test", action="store_true", help="Run Controlled RED -> GREEN unit tests.")
    args = parser.parse_args(argv)

    if args.self_test:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestPilotKappaGate)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.wasSuccessful() else 1

    payload = json.loads(args.input.read_text(encoding="utf-8"))
    report = evaluate_pilot_payload(payload)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.strict_gate and report["decision"] != "ALLOW_EXPANSION":
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
