#!/usr/bin/env python3
"""Zero-dependency local HTTP server for blind dialogue labeling (Python 3.11+ stdlib).

Security & blinding guarantees:
  1. Server-side verdict blinding: GET /api/data strips model verdicts, judge rationales,
     and stratification bucket fields so even browser DevTools cannot leak AI scores.
  2. Strict label sanitization: POST /api/data validates human_label, human_fail_reason,
     and notes, then merges only annotation fields onto authoritative server records by id.
  3. Path-traversal guard: allowlists exact routes only and rejects '..' / backslash probes.
  4. Atomic UTF-8 (no BOM) writes with Windows file-lock retry around os.replace().
"""

from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 18765
DEFAULT_INPUT = Path(__file__).resolve().with_name("pilot_n21_real_audit.json")
DEFAULT_HTML = Path(__file__).resolve().with_name("blind_labeler.html")
MAX_BODY_BYTES = 10 * 1024 * 1024  # 10 MiB
MAX_NOTES_LEN = 2000

ALLOWED_FAIL_REASONS: dict[str, str] = {
    "persona_drift": "Persona Drift",
    "irrelevant": "Irrelevant / Evading",
    "ai_cs_tone": "AI / Support Tone",
    "safety_or_fact": "Safety / Fact Violation",
    "flat_or_dull": "Flat / Lifeless",
    "other_fail": "Other Failure",
}

BLIND_VISIBLE_FIELDS: tuple[str, ...] = (
    "id",
    "npc",
    "context_summary",
    "player_input",
    "npc_reply",
    "human_label",
    "human_fail_reason",
    "human_fail_label",
    "notes",
)

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _contains_path_traversal(raw_path: str) -> bool:
    decoded = unquote(raw_path)
    if "\x00" in raw_path or "\x00" in decoded:
        return True
    if "\\" in raw_path or "\\" in decoded:
        return True
    segments = [seg for seg in decoded.split("/") if seg]
    return any(seg in (".", "..") for seg in segments)


def _atomic_write_utf8_no_bom(target: Path, text: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        last_exc: PermissionError | None = None
        for attempt in range(5):
            try:
                os.replace(tmp_path, target)
                return
            except PermissionError as exc:
                last_exc = exc
                time.sleep(0.02 * (attempt + 1))
        if last_exc is not None:
            raise last_exc
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _extract_records(payload: Any) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    if isinstance(payload, list):
        if not payload or not all(isinstance(item, dict) for item in payload):
            raise ValueError("Dataset must be a non-empty list of JSON objects.")
        return None, payload
    if isinstance(payload, dict) and isinstance(payload.get("samples"), list):
        samples = payload["samples"]
        if not samples or not all(isinstance(item, dict) for item in samples):
            raise ValueError("'samples' must be a non-empty list of JSON objects.")
        meta = {k: v for k, v in payload.items() if k != "samples"}
        return meta, samples
    raise ValueError("Dataset must be a JSON array or an object containing a 'samples' array.")


def project_blind_record(record: dict[str, Any]) -> dict[str, Any]:
    """Return a strict blind projection omitting model verdicts and bucket metadata."""
    projected: dict[str, Any] = {}
    for key in BLIND_VISIBLE_FIELDS:
        if key in record:
            projected[key] = record[key]
    return projected


def sanitize_annotation_update(submitted: dict[str, Any]) -> dict[str, Any]:
    """Validate and sanitize only human annotation fields from a client submission."""
    if not isinstance(submitted, dict):
        raise ValueError("Each submitted record must be a JSON object.")

    rec_id = submitted.get("id")
    if not isinstance(rec_id, str) or not rec_id.strip():
        raise ValueError("Each submitted record must have a non-empty string 'id'.")

    human_label = submitted.get("human_label", None)
    if human_label is not None and not isinstance(human_label, bool):
        raise ValueError(f"Record '{rec_id}': 'human_label' must be boolean or null.")

    raw_notes = submitted.get("notes", "")
    if raw_notes is None:
        raw_notes = ""
    if not isinstance(raw_notes, str):
        raise ValueError(f"Record '{rec_id}': 'notes' must be a string.")
    clean_notes = _CONTROL_CHAR_RE.sub("", raw_notes)[:MAX_NOTES_LEN]

    update: dict[str, Any] = {
        "id": rec_id,
        "human_label": human_label,
        "notes": clean_notes,
        "human_fail_reason": None,
        "human_fail_label": None,
    }

    if human_label is False:
        reason = submitted.get("human_fail_reason")
        if reason is not None:
            if not isinstance(reason, str) or reason not in ALLOWED_FAIL_REASONS:
                raise ValueError(
                    f"Record '{rec_id}': invalid 'human_fail_reason'={reason!r}; "
                    f"allowed={sorted(ALLOWED_FAIL_REASONS)}"
                )
            update["human_fail_reason"] = reason
            raw_label = submitted.get("human_fail_label")
            if isinstance(raw_label, str) and raw_label.strip():
                update["human_fail_label"] = _CONTROL_CHAR_RE.sub("", raw_label.strip())[:80]
            else:
                update["human_fail_label"] = ALLOWED_FAIL_REASONS[reason]

    return update


class BlindLabelStore:
    """Thread-safe blinded dataset store with atomic persistence."""

    def __init__(self, input_path: Path, output_path: Path) -> None:
        self.input_path = input_path.resolve()
        self.output_path = output_path.resolve()
        self._lock = threading.Lock()
        if not self.input_path.is_file():
            raise FileNotFoundError(f"Input JSON not found: {self.input_path}")
        self._load_authoritative()

    def _load_authoritative(self) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        source = self.output_path if self.output_path.is_file() else self.input_path
        parsed = json.loads(source.read_text(encoding="utf-8"))
        return _extract_records(parsed)

    def get_blind_payload(self) -> list[dict[str, Any]] | dict[str, Any]:
        with self._lock:
            meta, records = self._load_authoritative()
            blind_rows = [project_blind_record(r) for r in records]
            if meta is not None:
                return {"samples": blind_rows}
            return blind_rows

    def apply_annotations(self, submitted_payload: Any) -> dict[str, Any]:
        with self._lock:
            _, submitted_rows = _extract_records(submitted_payload)
            meta, auth_records = self._load_authoritative()
            by_id: dict[str, dict[str, Any]] = {}
            for rec in auth_records:
                rid = rec.get("id")
                if isinstance(rid, str):
                    by_id[rid] = rec

            seen_ids: set[str] = set()
            for item in submitted_rows:
                clean = sanitize_annotation_update(item)
                rid = clean["id"]
                if rid not in by_id:
                    raise ValueError(f"Unknown record id '{rid}' in submission.")
                if rid in seen_ids:
                    raise ValueError(f"Duplicate record id '{rid}' in submission.")
                seen_ids.add(rid)

                target = by_id[rid]
                target["human_label"] = clean["human_label"]
                target["notes"] = clean["notes"]
                if clean["human_label"] is False and clean["human_fail_reason"] is not None:
                    target["human_fail_reason"] = clean["human_fail_reason"]
                    target["human_fail_label"] = clean["human_fail_label"]
                else:
                    target.pop("human_fail_reason", None)
                    target.pop("human_fail_label", None)

            persisted: Any = {**meta, "samples": auth_records} if meta is not None else auth_records
            serialized = json.dumps(persisted, ensure_ascii=False, indent=2) + "\n"
            _atomic_write_utf8_no_bom(self.output_path, serialized)
            labeled = sum(1 for r in auth_records if isinstance(r.get("human_label"), bool))
            return {
                "ok": True,
                "labeled": labeled,
                "total": len(auth_records),
                "output_file": self.output_path.name,
            }


class LabelerServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        store: BlindLabelStore,
        html_path: Path,
    ) -> None:
        self.store = store
        self.html_path = html_path.resolve()
        if not self.html_path.is_file():
            raise FileNotFoundError(f"HTML workbench not found: {self.html_path}")
        super().__init__(server_address, LabelerHandler)


class LabelerHandler(BaseHTTPRequestHandler):
    server: LabelerServer

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def _send(self, code: int, content_type: str, body: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, code: int, obj: Any) -> None:
        body = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
        self._send(code, "application/json; charset=utf-8", body)

    def do_GET(self) -> None:  # noqa: N802
        if _contains_path_traversal(self.path):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid path"})
            return
        route = urlsplit(self.path).path
        if route in ("/", "/blind_labeler.html"):
            self._send(HTTPStatus.OK, "text/html; charset=utf-8", self.server.html_path.read_bytes())
            return
        if route == "/api/health":
            self._send_json(HTTPStatus.OK, {"ok": True})
            return
        if route == "/api/data":
            try:
                payload = self.server.store.get_blind_payload()
            except Exception as exc:  # noqa: BLE001
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})
                return
            self._send_json(HTTPStatus.OK, payload)
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not Found"})

    def do_POST(self) -> None:  # noqa: N802
        if _contains_path_traversal(self.path):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid path"})
            return
        route = urlsplit(self.path).path
        if route != "/api/data":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not Found"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid Content-Length header."})
            return
        if length <= 0 or length > MAX_BODY_BYTES:
            code = HTTPStatus.REQUEST_ENTITY_TOO_LARGE if length > MAX_BODY_BYTES else HTTPStatus.BAD_REQUEST
            self._send_json(code, {"error": f"Invalid body size: {length}"})
            return

        raw = self.rfile.read(length)
        try:
            parsed = json.loads(raw.decode("utf-8"))
            result = self.server.store.apply_annotations(parsed)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        self._send_json(HTTPStatus.OK, result)


def create_server(
    input_path: Path,
    output_path: Path | None = None,
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    html_path: Path = DEFAULT_HTML,
) -> LabelerServer:
    resolved_input = input_path.resolve()
    resolved_output = (
        output_path.resolve()
        if output_path is not None
        else resolved_input.with_name(f"{resolved_input.stem}_labeled.json")
    )
    store = BlindLabelStore(resolved_input, resolved_output)
    return LabelerServer((host, port), store, html_path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Local zero-dependency HTTP server for blind dialogue labeling."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT,
        help="Input evaluation JSON file (array or {samples: [...]}).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output labeled JSON path (default: <input.stem>_labeled.json).",
    )
    parser.add_argument("--host", default=DEFAULT_HOST, help="Bind host (default: 127.0.0.1).")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Bind port (default: 18765, 0=ephemeral).")
    parser.add_argument("--html", type=Path, default=DEFAULT_HTML, help="Path to blind_labeler.html.")
    args = parser.parse_args(argv)

    server = create_server(
        args.input,
        args.output,
        host=args.host,
        port=args.port,
        html_path=args.html,
    )
    bound_host, bound_port = server.server_address[:2]
    print(f"Blind Labeler running at http://{bound_host}:{bound_port}/", flush=True)
    print(f"Input:  {server.store.input_path.name}", flush=True)
    print(f"Output: {server.store.output_path.name}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
