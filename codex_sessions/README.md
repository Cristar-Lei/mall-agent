# Codex 对话导出

此目录保存 vibe coding 过程中与本项目有关的 Codex 对话。

导出文件固定为 **brief-only**：

- 保留真实用户消息。
- 保留 Codex 的最终回答。
- 不保留思考过程、commentary 中间进度、工具调用、工具输出、system/developer 消息、环境注入与 AGENTS 指令。
- 文件头保留 `session_meta` 中的 Session ID、本地时间、来源、工作区和模型信息。

使用项目内技能导出：

```bash
node .skills/codex-export/scripts/export.mjs "$CODEX_THREAD_ID" codex_sessions/<文件名>.md
```

在 PowerShell 中：

```powershell
node .skills/codex-export/scripts/export.mjs $env:CODEX_THREAD_ID codex_sessions/<文件名>.md
```

导出后的正文标题固定为 `## 👤 User` 与 `## 🤖 Codex`。文件头示例：

```markdown
# Codex Session Export

- **Session ID:** `01a21c07-17f9-7ed0-ad82-935a50a6e656`
- **Time:** 2026-11-27 16:02 CST
- **Source:** codex-tui
- **Workspace:** `/Users/mindeng/workspace/geekbang/mall-agent`
- **Model:** deepseek

---
```

导出后应人工检查元信息头完整，且二级正文标题只包含 `👤 User` 与 `🤖 Codex`。

