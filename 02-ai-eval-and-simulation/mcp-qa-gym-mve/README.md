# Clean-Room Mock-MCP QA Gym MVE

An engine-agnostic Minimum Viable Evaluation (MVE) harness demonstrating deterministic QA automation over a JSON-RPC 2.0 mock engine interface (`Python 3.11+` stdlib only, zero external dependencies).

## Architecture

1. **[`gym_manifest.json`](gym_manifest.json)**: Declarative 6-station Test Gym specification (`TP_QA_01_SLOPE_CLAMP` through `TP_QA_06_ROLLBACK_ATOMICITY`) defining spawn anchors, preconditions, action sequences, expected coordinate/physics envelopes, invariants, and post-rollback cleanup checks.
2. **[`mock_engine_mcp.py`](mock_engine_mcp.py)**: In-memory JSON-RPC 2.0 state simulator exposing `capture_snapshot`, `teleport_to_station`, `execute_action`, `read_state`, `diff_error_log`, `rollback_snapshot`, and `inject_fault`.
3. **[`run_qa_agent.py`](run_qa_agent.py)**: Deterministic QA runner executing `Snapshot -> Teleport -> Act -> Assert Invariants & Error Diff -> Rollback -> Verify Clean State` per station and emitting a structured JSON triage report (`station_id`, `status`, `triage_anchor`, `rollback_verified`, `new_errors`).

## Quick Verification

Run the Controlled RED -> GREEN self-test (injects 3 faults, verifies exact triage anchors, then verifies 6/6 clean pass):

```bash
python 02-ai-eval-and-simulation/mcp-qa-gym-mve/run_qa_agent.py --self-test
```
