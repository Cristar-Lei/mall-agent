# codex-export（项目定制 brief-only）

基于 `jinghan23/codex-export` 的工作方式裁剪，固定为只导出用户消息和 Codex 最终回答。

不会导出：

- reasoning / 思考过程
- commentary / 中间进度说明
- tool call 与 tool output
- system / developer 消息
- `<environment_context>`、权限说明、AGENTS 注入块

提供 Node.js 与 Python 两个实现，便于 Windows 和 macOS 使用。两者都会从 `session_meta` 写入会话 ID、本地化时间、来源、工作区和模型信息，并使用以下固定格式：

```markdown
# Codex Session Export

- **Session ID:** `<session-id>`
- **Time:** 2026-12-30 20:24 CST
- **Source:** codex-tui
- **Workspace:** `<workspace>`
- **Model:** deepseek

---

## 👤 User

用户消息

## 🤖 Codex

Codex 最终回答
```

