#!/usr/bin/env python3
"""Export a Codex session to a brief-only Markdown transcript.

Only real user messages and Codex final answers are included. Intermediate
commentary, reasoning, tools, system/developer prompts, and injected context
are always discarded. There is intentionally no full-transcript mode.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

INJECTED_PREFIXES = (
    "<environment_context>",
    "<permissions instructions>",
    "<turn_aborted>",
    "# AGENTS.md instructions",
)

TIME_ZONE_ABBREVIATIONS = {
    "china standard time": "CST",
    "中国标准时间": "CST",
    "gmt+8": "CST",
    "utc+8": "CST",
    "central standard time": "CST",
    "eastern standard time": "EST",
    "mountain standard time": "MST",
    "pacific standard time": "PST",
}


def session_roots() -> list[Path]:
    home = Path.home()
    return [
        home / ".codex" / "sessions",
        home / ".codex" / "archived_sessions",
    ]


def rollout_files() -> Iterable[Path]:
    for root in session_roots():
        if root.exists():
            yield from root.rglob("*.jsonl")


def find_rollout(session_id: str) -> Path | None:
    matches = [path for path in rollout_files() if session_id in path.name]
    if not matches:
        return None
    return max(matches, key=lambda path: path.stat().st_mtime)


def is_injected(text: str) -> bool:
    value = text.lstrip()
    return any(value.startswith(prefix) for prefix in INJECTED_PREFIXES)


def extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if not isinstance(content, list):
        return ""

    parts: list[str] = []
    for item in content:
        if not isinstance(item, dict):
            continue
        if item.get("type") not in {"input_text", "output_text", "text"}:
            continue
        text = str(item.get("text", "")).strip()
        if not text or is_injected(text):
            continue
        parts.append(text)
    return "\n\n".join(parts).strip()


def read_entries(path: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                entries.append(value)
    return entries


def is_final_answer(payload: dict[str, Any]) -> bool:
    # Codex rollout formats have used both fields across versions.
    return payload.get("channel") == "final" or payload.get("phase") == "final_answer"


def metadata_text(value: Any, fallback: str = "unknown") -> str:
    if value is None or str(value).strip() == "":
        return fallback
    return " ".join(str(value).split())


def inline_code(value: Any) -> str:
    text = metadata_text(value)
    return f"`` {text} ``" if "`" in text else f"`{text}`"


def format_session_time(value: Any) -> str:
    if not value:
        return "unknown"
    raw = str(value)
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return metadata_text(raw)

    local = parsed.astimezone()
    zone_name = (local.tzname() or "").strip()
    zone = TIME_ZONE_ABBREVIATIONS.get(zone_name.lower(), zone_name)
    if not zone or zone.lower().startswith(("gmt", "utc")) or len(zone) > 5:
        offset = local.utcoffset() or timedelta()
        total_minutes = int(offset.total_seconds() // 60)
        if total_minutes == 480:
            zone = "CST"
        elif total_minutes == 0:
            zone = "UTC"
        else:
            sign = "+" if total_minutes >= 0 else "-"
            hours, minutes = divmod(abs(total_minutes), 60)
            zone = f"UTC{sign}{hours:02d}:{minutes:02d}"
    return f"{local:%Y-%m-%d %H:%M} {zone}"


def session_metadata(
    entries: list[dict[str, Any]],
    fallback_session_id: str,
) -> dict[str, str]:
    meta_entry = next((entry for entry in entries if entry.get("type") == "session_meta"), {})
    payload = meta_entry.get("payload")
    if not isinstance(payload, dict):
        payload = {}
    workspace_roots = payload.get("runtime_workspace_roots")
    workspace_root = (
        workspace_roots[0]
        if isinstance(workspace_roots, list) and workspace_roots
        else None
    )
    return {
        "session_id": metadata_text(
            payload.get("session_id") or payload.get("id") or fallback_session_id
        ),
        "time": format_session_time(meta_entry.get("timestamp") or payload.get("timestamp")),
        "source": metadata_text(payload.get("originator") or payload.get("source")),
        "workspace": metadata_text(payload.get("cwd") or workspace_root),
        "model": metadata_text(payload.get("model_provider") or payload.get("model")),
    }


def render(
    entries: Iterable[dict[str, Any]],
    fallback_session_id: str = "unknown",
) -> str:
    entry_list = list(entries)
    metadata = session_metadata(entry_list, fallback_session_id)
    lines = [
        "# Codex Session Export",
        "",
        f"- **Session ID:** {inline_code(metadata['session_id'])}",
        f"- **Time:** {metadata['time']}",
        f"- **Source:** {metadata['source']}",
        f"- **Workspace:** {inline_code(metadata['workspace'])}",
        f"- **Model:** {metadata['model']}",
        "",
        "---",
        "",
    ]
    message_count = 0

    for entry in entry_list:
        if entry.get("type") != "response_item":
            continue
        payload = entry.get("payload")
        if not isinstance(payload, dict) or payload.get("type") != "message":
            continue

        role = payload.get("role")
        content = payload.get("content")

        if role == "user":
            text = extract_text(content)
            if not text or is_injected(text):
                continue
            lines.extend(["## 👤 User", "", text, ""])
            message_count += 1
            continue

        # Only the final answer is a Codex answer. Commentary/update messages
        # are intermediate details and are deliberately excluded.
        if role == "assistant" and is_final_answer(payload):
            text = extract_text(content)
            if not text:
                continue
            lines.extend(["## 🤖 Codex", "", text, ""])
            message_count += 1

    if message_count == 0:
        raise ValueError("No user or final Codex messages found in this session.")
    return "\n".join(lines).rstrip() + "\n"


def list_sessions(limit: int = 15) -> None:
    database = Path.home() / ".codex" / "state_5.sqlite"
    if not database.exists():
        print("No ~/.codex/state_5.sqlite found; list rollout files manually.")
        return

    connection = sqlite3.connect(str(database))
    try:
        rows = connection.execute(
            "SELECT id, title, source, created_at FROM threads "
            "ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    finally:
        connection.close()

    print(f"{'#':<3} {'Date':<17} {'Source':<9} Title")
    print("-" * 88)
    for index, (session_id, title, source, timestamp) in enumerate(rows, start=1):
        try:
            date = datetime.fromtimestamp(timestamp / 1000).strftime("%Y-%m-%d %H:%M")
        except (TypeError, ValueError, OSError):
            date = "?"
        short_title = str(title or "").replace("\n", " ")[:52]
        print(f"{index:<3} {date:<17} {str(source):<9} {short_title}")
        print(f"    id: {session_id}")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export user messages and final Codex answers only.",
    )
    parser.add_argument("session_id", nargs="?")
    parser.add_argument("output", nargs="?")
    parser.add_argument("-l", "--list", action="store_true")
    parser.add_argument(
        "-b",
        "--brief",
        action="store_true",
        help="Accepted for compatibility; brief-only is always enforced.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.list:
        list_sessions()
        return 0
    if not args.session_id:
        print("Usage: export.py --list")
        print("       export.py <session-id> [output.md]")
        return 1

    path = find_rollout(args.session_id)
    if path is None:
        print(f"ERROR: session {args.session_id} not found.", file=sys.stderr)
        return 1

    try:
        markdown = render(read_entries(path), args.session_id)
    except ValueError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(markdown, encoding="utf-8", newline="\n")
        print(f"Exported brief-only transcript to: {output}")
    else:
        sys.stdout.write(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

