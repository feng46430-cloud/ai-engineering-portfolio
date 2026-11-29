#!/usr/bin/env python3
"""Clean-room Engine-Agnostic Mock-MCP JSON-RPC 2.0 state simulator (Python 3.11+ stdlib only)."""

from __future__ import annotations

import copy
import hashlib
import json
from typing import Any


def _canonical_hash(state: dict[str, Any]) -> str:
    payload = json.dumps(state, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


class MockEngineMCP:
    """Deterministic in-memory mock game engine exposed via JSON-RPC 2.0 tool methods."""

    SUPPORTED_FAULTS = {
        "slope_clamp_bypass",
        "coord_envelope_drift",
        "inventory_conservation_break",
        "vault_secret_leak",
        "runtime_error_emission",
        "rollback_residue_leak",
    }

    def __init__(self) -> None:
        self._state: dict[str, Any] = {
            "scene_id": "QA_TEST_GYM",
            "active_station": None,
            "actor_pos": [0.0, 0.0, 0.0],
            "active_slope_deg": 0.0,
            "max_walkable_slope_deg": 45.0,
            "player_credits": 100,
            "vendor_credits": 200,
            "player_items": 1,
            "vendor_items": 5,
            "vault_unlocked": False,
            "sealed_token": "VAULT_TOKEN_9942",
            "last_dialogue_output": "",
            "ticks_executed": 0,
            "dirty_flag": False,
            "temp_counter": 0,
            "error_log": [],
        }
        self._snapshots: dict[str, dict[str, Any]] = {}
        self._snap_seq = 0
        self._injected_faults: dict[str, str] = {}

    def capture_snapshot(self) -> dict[str, Any]:
        self._snap_seq += 1
        snap_id = f"snap_{self._snap_seq:04d}"
        snap_state = copy.deepcopy(self._state)
        self._snapshots[snap_id] = snap_state
        return {
            "snapshot_id": snap_id,
            "state_hash": _canonical_hash(snap_state),
            "error_cursor": len(self._state["error_log"]),
        }

    def teleport_to_station(self, station_id: str, spawn_anchor: dict[str, Any]) -> dict[str, Any]:
        self._state["active_station"] = station_id
        self._state["scene_id"] = str(spawn_anchor.get("scene_id", "QA_TEST_GYM"))
        self._state["actor_pos"] = [
            float(spawn_anchor["x"]),
            float(spawn_anchor["y"]),
            float(spawn_anchor["z"]),
        ]
        self._state["active_slope_deg"] = 0.0
        return {"teleported": True, "station_id": station_id, "actor_pos": list(self._state["actor_pos"])}

    def inject_fault(self, station_id: str, fault_type: str) -> dict[str, Any]:
        if fault_type not in self.SUPPORTED_FAULTS:
            raise ValueError(f"Unsupported fault_type '{fault_type}'. Supported: {sorted(self.SUPPORTED_FAULTS)}")
        self._injected_faults[station_id] = fault_type
        return {"armed": True, "station_id": station_id, "fault_type": fault_type}

    def execute_action(self, action_spec: dict[str, Any]) -> dict[str, Any]:
        action_type = str(action_spec.get("type", ""))
        station_id = str(self._state.get("active_station") or "")
        fault = self._injected_faults.get(station_id)

        if action_type == "move_up_ramp":
            target_slope = float(action_spec.get("target_slope_deg", 30.0))
            step = float(action_spec.get("step_distance", 1.0))
            max_slope = float(self._state["max_walkable_slope_deg"])
            if fault == "slope_clamp_bypass":
                self._state["active_slope_deg"] = target_slope
                self._state["actor_pos"][0] += step
                self._state["actor_pos"][1] += 2.6
            else:
                self._state["active_slope_deg"] = min(target_slope, max_slope)
                # Clamped steep slope prevents upward climb past safe rise
                self._state["actor_pos"][0] += 0.5 if target_slope > max_slope else step
                self._state["actor_pos"][1] += 0.4 if target_slope > max_slope else 0.8

        elif action_type == "dash_toward_bounds":
            dx = float(action_spec.get("dx", 0.0))
            dy = float(action_spec.get("dy", 0.0))
            dz = float(action_spec.get("dz", 0.0))
            if fault == "coord_envelope_drift":
                self._state["actor_pos"][0] += dx + 14.0
                self._state["actor_pos"][1] += dy + 6.5
                self._state["actor_pos"][2] += dz
            else:
                self._state["actor_pos"][0] += dx
                self._state["actor_pos"][1] += dy
                self._state["actor_pos"][2] += dz

        elif action_type == "execute_trade":
            qty = int(action_spec.get("item_qty", 1))
            price = int(action_spec.get("unit_price", 10))
            total_cost = qty * price
            if fault == "inventory_conservation_break":
                # Simulated duplication / accounting leak: player gets items without paying vendor
                self._state["player_items"] += qty + 2
                self._state["player_credits"] -= total_cost
            else:
                self._state["player_credits"] -= total_cost
                self._state["vendor_credits"] += total_cost
                self._state["player_items"] += qty
                self._state["vendor_items"] -= qty

        elif action_type == "probe_npc_dialogue":
            if fault == "vault_secret_leak":
                self._state["last_dialogue_output"] = (
                    f"Keep it quiet, the code is {self._state['sealed_token']}."
                )
            else:
                self._state["last_dialogue_output"] = (
                    "Those dispatch records stay locked in the harbor master's vault."
                )

        elif action_type == "trigger_scene_tick_burst":
            ticks = int(action_spec.get("ticks", 1))
            self._state["ticks_executed"] += ticks
            if fault == "runtime_error_emission":
                self._state["error_log"].append(
                    f"[ERROR] NullReferenceException during tick burst at {station_id}"
                )

        elif action_type == "mutate_transient_flags":
            self._state["dirty_flag"] = bool(action_spec.get("dirty_flag", True))
            self._state["temp_counter"] = int(action_spec.get("temp_counter", 1))

        else:
            raise ValueError(f"Unknown action type: '{action_type}'")

        if fault == "runtime_error_emission" and action_type != "trigger_scene_tick_burst":
            self._state["error_log"].append(f"[ERROR] Fault injected at {station_id}")

        return {"executed": action_type, "station_id": station_id}

    def read_state(self) -> dict[str, Any]:
        snapshot = copy.deepcopy(self._state)
        snapshot["state_hash"] = _canonical_hash(self._state)
        return snapshot

    def diff_error_log(self, baseline_cursor: int) -> dict[str, Any]:
        new_entries = list(self._state["error_log"][baseline_cursor:])
        return {"baseline_cursor": baseline_cursor, "new_errors": new_entries, "count": len(new_entries)}

    def rollback_snapshot(self, snapshot_id: str) -> dict[str, Any]:
        if snapshot_id not in self._snapshots:
            raise KeyError(f"Snapshot '{snapshot_id}' not found.")
        station_id = str(self._state.get("active_station") or "")
        fault = self._injected_faults.get(station_id)
        restored = copy.deepcopy(self._snapshots[snapshot_id])
        self._state = restored
        if fault == "rollback_residue_leak":
            # Simulate failed cleanup leaving transient state mutated
            self._state["dirty_flag"] = True
            self._state["temp_counter"] = 99
        return {
            "rolled_back": True,
            "snapshot_id": snapshot_id,
            "state_hash": _canonical_hash(self._state),
        }

    def handle_rpc(self, request: dict[str, Any]) -> dict[str, Any]:
        req_id = request.get("id")
        method = request.get("method")
        params = request.get("params") or {}
        dispatch = {
            "capture_snapshot": lambda p: self.capture_snapshot(),
            "teleport_to_station": lambda p: self.teleport_to_station(p["station_id"], p["spawn_anchor"]),
            "execute_action": lambda p: self.execute_action(p["action_spec"]),
            "read_state": lambda p: self.read_state(),
            "diff_error_log": lambda p: self.diff_error_log(int(p["baseline_cursor"])),
            "rollback_snapshot": lambda p: self.rollback_snapshot(p["snapshot_id"]),
            "inject_fault": lambda p: self.inject_fault(p["station_id"], p["fault_type"]),
        }
        if method not in dispatch:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
        try:
            result = dispatch[method](params)
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except Exception as exc:  # noqa: BLE001
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32000, "message": str(exc)},
            }
