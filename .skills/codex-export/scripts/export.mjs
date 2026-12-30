#!/usr/bin/env node
/**
 * Brief-only Codex session exporter.
 *
 * The output contains only real user messages and final Codex answers.
 * Reasoning, commentary, tools, system/developer prompts and injected
 * environment blocks are always excluded. A full export mode does not exist.
 */

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import readline from "node:readline";

const INJECTED_PREFIXES = [
  "<environment_context>",
  "<permissions instructions>",
  "<turn_aborted>",
  "# AGENTS.md instructions",
];

const TIME_ZONE_ABBREVIATIONS = {
  "Asia/Shanghai": "CST",
  "Asia/Chongqing": "CST",
  "Asia/Harbin": "CST",
  "Asia/Hong_Kong": "HKT",
  "Asia/Taipei": "CST",
  "Asia/Tokyo": "JST",
  "Asia/Seoul": "KST",
  "Asia/Singapore": "SGT",
  "Europe/London": "GMT",
  "Europe/Berlin": "CET",
  "America/New_York": "EST",
  "America/Chicago": "CST",
  "America/Denver": "MST",
  "America/Los_Angeles": "PST",
  UTC: "UTC",
  "Etc/UTC": "UTC",
};

const roots = [
  path.join(os.homedir(), ".codex", "sessions"),
  path.join(os.homedir(), ".codex", "archived_sessions"),
];

function walkJsonl(root) {
  if (!fs.existsSync(root)) return [];
  const files = [];
  const pending = [root];
  while (pending.length) {
    const current = pending.pop();
    for (const entry of fs.readdirSync(current, { withFileTypes: true })) {
      const fullPath = path.join(current, entry.name);
      if (entry.isDirectory()) pending.push(fullPath);
      else if (entry.isFile() && entry.name.endsWith(".jsonl")) files.push(fullPath);
    }
  }
  return files;
}

function rolloutFiles() {
  return roots.flatMap(walkJsonl);
}

function findRollout(sessionId) {
  return rolloutFiles()
    .filter((file) => path.basename(file).includes(sessionId))
    .sort((left, right) => fs.statSync(right).mtimeMs - fs.statSync(left).mtimeMs)[0];
}

function isInjected(text) {
  const value = text.trimStart();
  return INJECTED_PREFIXES.some((prefix) => value.startsWith(prefix));
}

function extractText(content) {
  if (typeof content === "string") return content.trim();
  if (!Array.isArray(content)) return "";
  const parts = [];
  for (const item of content) {
    if (!item || typeof item !== "object") continue;
    if (!["input_text", "output_text", "text"].includes(item.type)) continue;
    const text = String(item.text ?? "").trim();
    if (!text || isInjected(text)) continue;
    parts.push(text);
  }
  return parts.join("\n\n").trim();
}

function isFinalAnswer(payload) {
  // Codex rollout formats have used both fields across versions.
  return payload.channel === "final" || payload.phase === "final_answer";
}

function parseEntries(jsonl) {
  const entries = [];
  for (const rawLine of jsonl.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line) continue;
    let entry;
    try {
      entry = JSON.parse(line);
    } catch {
      continue;
    }
    if (entry && typeof entry === "object") entries.push(entry);
  }
  return entries;
}

function metadataText(value, fallback = "unknown") {
  if (value === undefined || value === null || String(value).trim() === "") return fallback;
  return String(value).replace(/\s+/g, " ").trim();
}

function inlineCode(value) {
  const text = metadataText(value);
  return text.includes("`") ? `\`\` ${text} \`\`` : `\`${text}\``;
}

function formatSessionTime(value) {
  if (!value) return "unknown";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return metadataText(value);

  const parts = new Intl.DateTimeFormat("en-US", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZoneName: "short",
  }).formatToParts(date);
  const values = Object.fromEntries(parts.map((part) => [part.type, part.value]));
  const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const rawZone = values.timeZoneName || "UTC";
  const zone =
    TIME_ZONE_ABBREVIATIONS[timeZone] ??
    rawZone.replace(/^GMT(?=[+-]\d)/, "UTC");
  return `${values.year}-${values.month}-${values.day} ${values.hour}:${values.minute} ${zone}`;
}

function sessionMetadata(entries, fallbackSessionId) {
  const metaEntry = entries.find((entry) => entry.type === "session_meta") ?? {};
  const payload =
    metaEntry.payload && typeof metaEntry.payload === "object" ? metaEntry.payload : {};
  const workspaceRoots = Array.isArray(payload.runtime_workspace_roots)
    ? payload.runtime_workspace_roots
    : [];

  return {
    sessionId: metadataText(payload.session_id ?? payload.id ?? fallbackSessionId),
    time: formatSessionTime(metaEntry.timestamp ?? payload.timestamp),
    source: metadataText(payload.originator ?? payload.source),
    workspace: metadataText(payload.cwd ?? workspaceRoots[0]),
    model: metadataText(payload.model_provider ?? payload.model),
  };
}

function render(jsonl, fallbackSessionId = "unknown") {
  const entries = parseEntries(jsonl);
  const metadata = sessionMetadata(entries, fallbackSessionId);
  const lines = [
    "# Codex Session Export",
    "",
    `- **Session ID:** ${inlineCode(metadata.sessionId)}`,
    `- **Time:** ${metadata.time}`,
    `- **Source:** ${metadata.source}`,
    `- **Workspace:** ${inlineCode(metadata.workspace)}`,
    `- **Model:** ${metadata.model}`,
    "",
    "---",
    "",
  ];
  let messageCount = 0;

  for (const entry of entries) {
    if (entry.type !== "response_item") continue;
    const payload = entry.payload;
    if (!payload || typeof payload !== "object" || payload.type !== "message") continue;

    if (payload.role === "user") {
      const text = extractText(payload.content);
      if (!text || isInjected(text)) continue;
      lines.push("## 👤 User", "", text, "");
      messageCount += 1;
      continue;
    }

    // Final answers only. Commentary is the Codex progress channel and is
    // intentionally excluded so the transcript contains no middle details.
    if (payload.role === "assistant" && isFinalAnswer(payload)) {
      const text = extractText(payload.content);
      if (!text) continue;
      lines.push("## 🤖 Codex", "", text, "");
      messageCount += 1;
    }
  }

  if (messageCount === 0) {
    throw new Error("No user or final Codex messages found in this session.");
  }
  return `${lines.join("\n").trimEnd()}\n`;
}

async function firstUserTitle(filePath) {
  const input = fs.createReadStream(filePath, { encoding: "utf8" });
  const reader = readline.createInterface({ input, crlfDelay: Infinity });
  try {
    for await (const rawLine of reader) {
      const line = rawLine.trim();
      if (!line) continue;
      let entry;
      try {
        entry = JSON.parse(line);
      } catch {
        continue;
      }
      if (entry.type !== "response_item") continue;
      const payload = entry.payload;
      if (payload?.type !== "message" || payload.role !== "user") continue;
      const text = extractText(payload.content).replace(/\s+/g, " ").trim();
      if (text) return text.slice(0, 54);
    }
    return "(无用户消息)";
  } finally {
    reader.close();
    input.destroy();
  }
}

async function listSessions(limit = 15) {
  const files = rolloutFiles()
    .map((file) => ({ file, mtime: fs.statSync(file).mtimeMs }))
    .sort((left, right) => right.mtime - left.mtime)
    .slice(0, limit);

  if (!files.length) {
    console.log("No local Codex sessions found.");
    return;
  }

  console.log(`${"#".padEnd(4)}${"Date".padEnd(19)}Session ID`);
  console.log("-".repeat(88));
  for (let index = 0; index < files.length; index += 1) {
    const { file, mtime } = files[index];
    const match = path.basename(file).match(
      /([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.jsonl$/i,
    );
    const id = match?.[1] ?? path.basename(file, ".jsonl");
    const date = new Date(mtime).toLocaleString("zh-CN", { hour12: false });
    const title = await firstUserTitle(file);
    console.log(`${String(index + 1).padEnd(4)}${date.padEnd(20)}  ${id}`);
    console.log(`    ${title}`);
  }
}

async function main() {
  const rawArgs = process.argv.slice(2);
  if (rawArgs.includes("-h") || rawArgs.includes("--help")) {
    console.log("Usage: export.mjs --list");
    console.log("       export.mjs <session-id> [output.md]");
    console.log("Brief-only is always enforced; --brief is accepted for compatibility.");
    return 0;
  }
  if (rawArgs.includes("-l") || rawArgs.includes("--list")) {
    await listSessions();
    return 0;
  }

  const args = rawArgs.filter((arg) => !arg.startsWith("-"));
  if (!args[0]) {
    console.error("Usage: export.mjs --list");
    console.error("       export.mjs <session-id> [output.md]");
    return 1;
  }
  const [sessionId, outputPath] = args;
  const file = findRollout(sessionId);
  if (!file) {
    console.error(`ERROR: session ${sessionId} not found.`);
    return 1;
  }

  let markdown;
  try {
    markdown = render(fs.readFileSync(file, "utf8"), sessionId);
  } catch (error) {
    console.error(`ERROR: ${error.message}`);
    return 1;
  }

  if (outputPath) {
    fs.mkdirSync(path.dirname(path.resolve(outputPath)), { recursive: true });
    fs.writeFileSync(outputPath, markdown, "utf8");
    console.log(`Exported brief-only transcript to: ${outputPath}`);
  } else {
    process.stdout.write(markdown);
  }
  return 0;
}

try {
  process.exitCode = await main();
} catch (error) {
  console.error(`ERROR: ${error.message}`);
  process.exitCode = 1;
}

