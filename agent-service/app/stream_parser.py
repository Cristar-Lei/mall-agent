from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

DeltaChannel = Literal["analysis", "answer"]


@dataclass(frozen=True)
class StreamDelta:
    channel: DeltaChannel
    content: str


_OPEN_TAGS = {
    "analysis": "<analysis>",
    "result": "<result>",
    "next_questions": "<next_questions>",
}
_CLOSE_TAGS = {
    "analysis": "</analysis>",
    "result": "</result>",
    "next_questions": "</next_questions>",
}
_FENCE_PREFIXES = (
    "```",
    "```markdown\n",
    "```markdown\r\n",
    "```md\n",
    "```md\r\n",
    "```\n",
    "```\r\n",
)


class AgentStreamParser:
    """Turns tagged model text chunks into section-aware display deltas."""

    def __init__(self) -> None:
        self._buffer = ""
        self._state = "preamble"

    def feed(self, chunk: str) -> list[StreamDelta]:
        if not chunk:
            return []
        self._buffer += chunk
        return self._drain(final=False)

    def finish(self) -> list[StreamDelta]:
        return self._drain(final=True)

    def _drain(self, *, final: bool) -> list[StreamDelta]:
        deltas: list[StreamDelta] = []

        while self._buffer:
            if self._state == "preamble":
                self._buffer = self._buffer.lstrip()
                if not self._buffer:
                    break
                lower = self._buffer.lower()

                matched = next(
                    (
                        section
                        for section, tag in _OPEN_TAGS.items()
                        if lower.startswith(tag)
                    ),
                    None,
                )
                if matched:
                    self._buffer = self._buffer[len(_OPEN_TAGS[matched]) :]
                    self._state = matched
                    continue

                if any(tag.startswith(lower) for tag in _OPEN_TAGS.values()):
                    if final:
                        self._buffer = ""
                    break

                if any(prefix.startswith(lower) for prefix in _FENCE_PREFIXES):
                    if not final:
                        break
                    self._buffer = ""
                    break

                if lower.startswith("```"):
                    newline = lower.find("\n")
                    if newline >= 0:
                        header = lower[:newline].strip()
                        if header in {"```", "```markdown", "```md"}:
                            self._buffer = self._buffer[newline + 1 :]
                            continue
                    elif not final:
                        break

                self._state = "fallback"
                continue

            if self._state in {"analysis", "result"}:
                close_tag = _CLOSE_TAGS[self._state]
                lower = self._buffer.lower()
                close_index = lower.find(close_tag)
                if close_index >= 0:
                    text = self._buffer[:close_index]
                    if text:
                        channel: DeltaChannel = (
                            "analysis" if self._state == "analysis" else "answer"
                        )
                        deltas.append(StreamDelta(channel=channel, content=text))
                    self._buffer = self._buffer[close_index + len(close_tag) :]
                    self._state = "between"
                    continue

                if final:
                    channel = "analysis" if self._state == "analysis" else "answer"
                    safe = self._safe_prefix_length(
                        self._buffer,
                        close_tag,
                    )
                    deltas.append(
                        StreamDelta(
                            channel=channel,
                            content=self._buffer[:safe],
                        )
                    )
                    self._buffer = ""
                    break

                safe = self._safe_prefix_length(self._buffer, close_tag)
                if safe:
                    channel = "analysis" if self._state == "analysis" else "answer"
                    deltas.append(
                        StreamDelta(
                            channel=channel,
                            content=self._buffer[:safe],
                        )
                    )
                    self._buffer = self._buffer[safe:]
                break

            if self._state == "next_questions":
                close_tag = _CLOSE_TAGS["next_questions"]
                close_index = self._buffer.lower().find(close_tag)
                if close_index >= 0:
                    self._buffer = self._buffer[close_index + len(close_tag) :]
                    self._state = "between"
                    continue
                if final:
                    self._buffer = ""
                    break
                hold = len(close_tag) - 1
                if len(self._buffer) > hold:
                    self._buffer = self._buffer[-hold:]
                break

            if self._state == "fallback":
                deltas.append(
                    StreamDelta(channel="answer", content=self._buffer)
                )
                self._buffer = ""
                break

            # Between sections: ignore whitespace and text outside known tags.
            self._buffer = self._buffer.lstrip()
            if not self._buffer:
                break
            lower = self._buffer.lower()

            matched = next(
                (
                    section
                    for section, tag in _OPEN_TAGS.items()
                    if lower.startswith(tag)
                ),
                None,
            )
            if matched:
                self._buffer = self._buffer[len(_OPEN_TAGS[matched]) :]
                self._state = matched
                continue

            if not final and any(
                tag.startswith(lower) for tag in _OPEN_TAGS.values()
            ):
                break

            if final:
                self._buffer = ""
                break

            next_open = self._buffer.find("<")
            if next_open < 0:
                self._buffer = ""
                break
            if next_open > 0:
                self._buffer = self._buffer[next_open:]
                continue
            self._buffer = self._buffer[1:]

        return deltas

    @staticmethod
    def _safe_prefix_length(text: str, marker: str) -> int:
        lower = text.lower()
        for length in range(min(len(text), len(marker) - 1), 0, -1):
            if lower.endswith(marker[:length]):
                return len(text) - length
        return len(text)
