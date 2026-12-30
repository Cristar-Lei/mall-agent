---
name: codex-export
description: Export a Codex CLI or Desktop conversation from local rollout JSONL files to Markdown. This project-local variant is intentionally brief-only and emits only real user messages plus final Codex answers; it never emits reasoning, commentary, tool calls, tool outputs, developer/system prompts, or injected environment blocks.
---

# codex-export

Export a local Codex session to a clean Markdown transcript.

## Project rule

This local variant is **brief-only by design**. Do not add a full transcript mode to this repository. The exporter must only emit:

1. messages authored by the user;
2. final answers authored by Codex (`role: assistant` with `phase: final_answer`, or the older `channel: final`).

The metadata header is derived only from the first `session_meta` record. Never emit reasoning, commentary/progress updates, tool calls, tool outputs, system/developer messages, or injected environment/AGENTS blocks.

## Output format

The exporter must use this exact structure:

```markdown
# Codex Session Export

- **Session ID:** `<session-id>`
- **Time:** YYYY-MM-DD HH:mm <local-time-zone>
- **Source:** <originator>
- **Workspace:** `<cwd>`
- **Model:** <model-provider>

---

## 👤 User

...

## 🤖 Codex

...
```

Metadata mapping:

- `Session ID`: `session_meta.payload.session_id`, then `payload.id`, then the requested session ID.
- `Time`: `session_meta.timestamp`, converted from UTC to the machine's local timezone.
- `Source`: `payload.originator`, then `payload.source`.
- `Workspace`: `payload.cwd`, then the first `payload.runtime_workspace_roots` entry.
- `Model`: `payload.model_provider`, then `payload.model`.
- Missing metadata is rendered as `unknown`; never abort a valid message export solely because an optional metadata field is absent.

## Usage

List recent sessions:

```bash
node .skills/codex-export/scripts/export.mjs --list
```

Export by session ID to stdout:

```bash
node .skills/codex-export/scripts/export.mjs <session-id>
```

Export by session ID to a file:

```bash
node .skills/codex-export/scripts/export.mjs <session-id> codex_sessions/<name>.md
```

A Python 3.11+ implementation with the same behavior is available:

```bash
python3 .skills/codex-export/scripts/export.py <session-id> codex_sessions/<name>.md
```

`--brief` is accepted for compatibility but is always enforced. Passing no flag or trying to request a full export cannot expose intermediate details.

## Session storage

The exporter reads local files under:

- `~/.codex/sessions/**/*.jsonl`
- `~/.codex/archived_sessions/**/*.jsonl`

No session content leaves the machine. In the current Codex environment, the active session ID may be available as `CODEX_THREAD_ID`.

## Before writing an export

- Confirm the output path is inside `codex_sessions/`.
- Do not include `.env`, credentials, command output, or shell history in the transcript.
- Confirm the five metadata fields and separator are present.
- Confirm message headings are only `## 👤 User` and `## 🤖 Codex`.

