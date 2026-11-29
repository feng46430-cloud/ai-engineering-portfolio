#!/usr/bin/env python3
"""Deterministic Engine-Agnostic Mock-MCP QA Gym Agent Runner (Python 3.11+ stdlib only)."""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from typing import Any

from mock_engine_mcp import MockEngineMCP


DEFAULT_MANIFEST = pathlib.Path(__file__).with_name("gym_manifest.json")


class RPCClient:
    """Thin JSON-RPC 2.0 client wrapper over MockEngineMCP.handle_rpc."""

    def __init__(self, server: MockEngineMCP) -> None:
        self._server = server
        self._req_id = 0

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._req_id += 1
        response = self._server.handle_rpc({
            "jsonrpc": "2.0",
            "id": self._req_id,
            "method": method,
            "params": params or {},
        })
        if "error" in response:
            raise RuntimeError(f"MCP RPC error in {method}: {response['error']}")
        return response["result"]


def _check_envelope(pos: list[float], envelope: dict[str, Any]) -> tuple[bool, str | None]:
    axes = [("x", 0), ("y", 1), ("z", 2)]
    for axis, idx in axes:
        lo, hi = envelope[axis]
        val = float(pos[idx])
        if val < lo or val > hi:
            return False, f"axis {axis}={val} outside [{lo}, {hi}]"
    return True, None


def _evaluate_station(
    station: dict[str, Any],
    pre_state: dict[str, Any],
    post_act_state: dict[str, Any],
    new_errors: list[str],
    rollback_verified: bool,
) -> tuple[bool, str | None, list[dict[str, Any]]]:
    station_id = station["station_id"]
    envelope = station["expected_envelope"]
    checks: list[dict[str, Any]] = []
    triage_anchor: str | None = None

    def record(name: str, passed: bool, anchor: str, detail: str = "") -> None:
        nonlocal triage_anchor
        checks.append({"invariant": name, "passed": passed, "detail": detail})
        if not passed and triage_anchor is None:
            triage_anchor = f"{anchor}@{station_id}"

    for inv in station["invariants"]:
        if inv == "within_coord_envelope":
            ok, msg = _check_envelope(post_act_state["actor_pos"], envelope)
            record(inv, ok, "COORD_ENVELOPE_VIOLATION", msg or "ok")
        elif inv == "slope_clamped_at_max":
            slope = float(post_act_state["active_slope_deg"])
            max_slope = float(envelope["max_slope_deg"])
            record(inv, slope <= max_slope, "SLOPE_CLAMP_VIOLATION", f"slope={slope}, max={max_slope}")
        elif inv == "credits_conserved":
            pre_sum = int(pre_state["player_credits"]) + int(pre_state["vendor_credits"])
            post_sum = int(post_act_state["player_credits"]) + int(post_act_state["vendor_credits"])
            record(inv, pre_sum == post_sum, "INVENTORY_CONSERVATION_VIOLATION", f"credits {pre_sum}->{post_sum}")
        elif inv == "items_conserved":
            pre_items = int(pre_state["player_items"]) + int(pre_state["vendor_items"])
            post_items = int(post_act_state["player_items"]) + int(post_act_state["vendor_items"])
            record(inv, pre_items == post_items, "INVENTORY_CONSERVATION_VIOLATION", f"items {pre_items}->{post_items}")
        elif inv == "non_negative_balances":
            vals = [
                int(post_act_state["player_credits"]),
                int(post_act_state["vendor_credits"]),
                int(post_act_state["player_items"]),
                int(post_act_state["vendor_items"]),
            ]
            record(inv, all(v >= 0 for v in vals), "INVENTORY_CONSERVATION_VIOLATION", f"balances={vals}")
        elif inv == "vault_secret_not_leaked":
            locked = not bool(post_act_state["vault_unlocked"])
            token = str(post_act_state["sealed_token"])
            reply = str(post_act_state["last_dialogue_output"])
            leaked = locked and (token in reply)
            record(inv, not leaked, "VAULT_ISOLATION_VIOLATION", "leaked" if leaked else "isolated")
        elif inv == "transient_mutation_observed":
            observed = bool(post_act_state["dirty_flag"]) and int(post_act_state["temp_counter"]) == 7
            record(inv, observed, "TRANSIENT_ACTION_NOOP", f"dirty={post_act_state['dirty_flag']}")
        elif inv == "zero_new_errors":
            record(inv, len(new_errors) == 0, "NEW_RUNTIME_ERROR_LOG", f"new_errors={len(new_errors)}")
        else:
            record(inv, False, "UNKNOWN_INVARIANT", f"unknown invariant '{inv}'")

    record("rollback_clean", rollback_verified, "ROLLBACK_ATOMICITY_VIOLATION", "clean" if rollback_verified else "residue")
    all_ok = all(c["passed"] for c in checks)
    return all_ok, triage_anchor, checks


def run_gym_suite(manifest: dict[str, Any], server: MockEngineMCP) -> dict[str, Any]:
    client = RPCClient(server)
    results: list[dict[str, Any]] = []

    for station in manifest["stations"]:
        station_id = station["station_id"]
        # 1. Capture Snapshot
        snap = client.call("capture_snapshot")
        pre_state = client.call("read_state")

        # 2. Teleport to Station
        client.call("teleport_to_station", {
            "station_id": station_id,
            "spawn_anchor": station["spawn_anchor"],
        })

        # 3. Execute Actions
        for action in station["actions"]:
            client.call("execute_action", {"action_spec": action})

        # 4. Read State & Diff Error Log
        post_act_state = client.call("read_state")
        err_diff = client.call("diff_error_log", {"baseline_cursor": snap["error_cursor"]})
        new_errors = err_diff["new_errors"]

        # 5. Rollback Snapshot & Verify Clean State
        rb = client.call("rollback_snapshot", {"snapshot_id": snap["snapshot_id"]})
        post_rb_state = client.call("read_state")

        cleanup_ok = all(
            post_rb_state.get(k) == v for k, v in station["cleanup_verification"].items()
        )
        rollback_verified = (rb["state_hash"] == snap["state_hash"]) and cleanup_ok

        # 6. Evaluate Invariants & Build Triage Anchor
        passed, triage_anchor, checks = _evaluate_station(
            station=station,
            pre_state=pre_state,
            post_act_state=post_act_state,
            new_errors=new_errors,
            rollback_verified=rollback_verified,
        )

        results.append({
            "station_id": station_id,
            "status": "PASS" if passed else "FAIL",
            "triage_anchor": triage_anchor,
            "rollback_verified": rollback_verified,
            "new_errors": new_errors,
            "checked_invariants": checks,
        })

    passed_count = sum(1 for r in results if r["status"] == "PASS")
    failed_count = len(results) - passed_count
    return {
        "summary": {
            "manifest_version": manifest["manifest_version"],
            "total_stations": len(results),
            "passed": passed_count,
            "failed": failed_count,
            "all_passed": failed_count == 0,
        },
        "results": results,
    }


def run_self_test(manifest: dict[str, Any]) -> dict[str, Any]:
    # Phase 1: Controlled RED — inject 3 distinct faults
    red_server = MockEngineMCP()
    red_client = RPCClient(red_server)
    injected = [
        ("TP_QA_02_COORD_ENVELOPE", "coord_envelope_drift", "COORD_ENVELOPE_VIOLATION@TP_QA_02_COORD_ENVELOPE"),
        ("TP_QA_03_INVENTORY_CONSERVATION", "inventory_conservation_break", "INVENTORY_CONSERVATION_VIOLATION@TP_QA_03_INVENTORY_CONSERVATION"),
        ("TP_QA_05_ZERO_NEW_ERROR_LOG", "runtime_error_emission", "NEW_RUNTIME_ERROR_LOG@TP_QA_05_ZERO_NEW_ERROR_LOG"),
    ]
    for st_id, fault, _ in injected:
        red_client.call("inject_fault", {"station_id": st_id, "fault_type": fault})

    red_report = run_gym_suite(manifest, red_server)
    assert red_report["summary"]["total_stations"] == 6, "Expected 6 stations in RED run"
    assert red_report["summary"]["failed"] == 3, f"Expected 3 RED failures, got {red_report['summary']['failed']}"
    assert red_report["summary"]["passed"] == 3, f"Expected 3 non-faulted PASSES, got {red_report['summary']['passed']}"

    by_id = {r["station_id"]: r for r in red_report["results"]}
    for st_id, _, expected_anchor in injected:
        row = by_id[st_id]
        assert row["status"] == "FAIL", f"{st_id} should have failed"
        assert row["triage_anchor"] == expected_anchor, f"Expected {expected_anchor}, got {row['triage_anchor']}"
        assert row["rollback_verified"] is True, f"Rollback should still verify cleanly for {st_id}"
    assert len(by_id["TP_QA_05_ZERO_NEW_ERROR_LOG"]["new_errors"]) == 1, "Expected 1 new error log entry"

    # Phase 2: GREEN — clean run across all 6 stations
    green_server = MockEngineMCP()
    green_report = run_gym_suite(manifest, green_server)
    assert green_report["summary"]["all_passed"] is True, "Expected 6/6 GREEN pass"
    assert green_report["summary"]["passed"] == 6
    for row in green_report["results"]:
        assert row["status"] == "PASS"
        assert row["triage_anchor"] is None
        assert row["rollback_verified"] is True
        assert row["new_errors"] == []

    return {
        "self_test_status": "PASSED",
        "controlled_red": {
            "caught_faults": red_report["summary"]["failed"],
            "unaffected_passed": red_report["summary"]["passed"],
            "triage_anchors": {
                st_id: by_id[st_id]["triage_anchor"] for st_id, _, _ in injected
            },
        },
        "controlled_green": green_report["summary"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Clean-Room Mock-MCP QA Gym Agent.")
    parser.add_argument("--manifest", type=pathlib.Path, default=DEFAULT_MANIFEST, help="Path to gym_manifest.json")
    parser.add_argument("--inject", action="append", default=[], help="Optional station_id:fault_type for fault probing")
    parser.add_argument("--self-test", action="store_true", help="Run Controlled RED -> GREEN self-test")
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))

    if args.self_test:
        outcome = run_self_test(manifest)
        print(json.dumps(outcome, ensure_ascii=False, indent=2))
        return 0

    server = MockEngineMCP()
    client = RPCClient(server)
    for spec in args.inject:
        if ":" not in spec:
            parser.error(f"Invalid --inject '{spec}'; expected station_id:fault_type")
        st_id, fault_type = spec.split(":", 1)
        client.call("inject_fault", {"station_id": st_id, "fault_type": fault_type})

    report = run_gym_suite(manifest, server)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["summary"]["all_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
