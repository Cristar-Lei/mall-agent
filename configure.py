from __future__ import annotations

import argparse
import copy
import json
import os
import re
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

try:
    import yaml
except ModuleNotFoundError as exc:
    raise SystemExit(
        "缺少 PyYAML。请先运行：python -m pip install PyYAML"
    ) from exc

PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_PATH = PROJECT_ROOT / "config" / "config.yaml"
EXAMPLE_PATH = PROJECT_ROOT / "config" / "config.example.yaml"

BACKGROUND = "#f4f6fb"
INK = "#17233b"
MUTED = "#5f6f86"
ACCENT = "#3169f6"
DANGER = "#a64032"

DOCKER_VALUES = {
    "runtime.mall_service_url": "http://mall-service:8002",
    "session_cache.redis_url": "redis://session-cache:6379/0",
    "session_archive.mongodb_url": "mongodb://session-archive:27017",
    "session_archive.legacy_sqlite_path": "/legacy-data/conversations.sqlite3",
    "mysql.host": "mysql",
}
LOCAL_VALUES = {
    "runtime.mall_service_url": "http://127.0.0.1:8002",
    "session_cache.redis_url": "redis://127.0.0.1:6379/0",
    "session_archive.mongodb_url": "mongodb://127.0.0.1:27017",
    "session_archive.legacy_sqlite_path": "data/conversations.sqlite3",
    "mysql.host": "127.0.0.1",
}
PRESET_DOCKER = "Docker Compose（推荐）"
PRESET_LOCAL = "本地开发"
PRESET_CUSTOM = "自定义"


@dataclass(frozen=True)
class FieldSpec:
    path: str
    label: str
    help: str
    kind: str = "text"
    options: tuple[str, ...] = ()
    password: bool = False


QUICK_FIELDS = (
    FieldSpec(
        "model.api_key",
        "模型 API 密钥",
        "向所选模型服务商发起请求时使用的“通行证”。请到对应服务商的控制台创建后粘贴到这里。"
        "密钥会明文保存到本机 config/config.yaml；该文件已被 Git 忽略，"
        "不要把它发到聊天、邮件或公开仓库。",
        password=True,
    ),
    FieldSpec(
        "model.base_url",
        "模型服务地址（Base URL）",
        "模型服务提供的 OpenAI 兼容接口地址，例如 https://api.example.com 或 "
        "https://api.example.com/v1。填写密钥和此地址后，可点击下方按钮测试连接。",
    ),
    FieldSpec(
        "model.name",
        "模型名称",
        "决定实际调用哪个模型。先完成连接测试，再从下拉列表中选择账号可用的模型；"
        "也可以手动填写服务商明确提供的模型 ID。",
    ),
    FieldSpec(
        "model.max_tokens",
        "单次回复长度上限",
        "限制模型一次最多生成多少 Token。数值太小可能回答不完整；1200 足够日常导购。"
        "Token 可以粗略理解为模型处理的文字片段。",
        kind="int",
    ),
    FieldSpec(
        "model.temperature",
        "回答随机性",
        "数值越低，回答越稳定、越容易复现；数值越高，表达越多样。"
        "商品推荐建议使用 0.2，范围是 0 到 2。",
        kind="float",
    ),
)

AGENT_FIELDS = (
    FieldSpec(
        "service.name",
        "Agent Service 名称",
        "服务在健康检查和日志里的内部名称。状态页依赖 agent-service 这个值，"
        "新手通常不需要修改。",
    ),
    FieldSpec(
        "service.version",
        "Agent Service 版本",
        "用于健康信息展示的版本号，不决定依赖版本，也不影响日常使用。",
    ),
    FieldSpec(
        "service.app_env",
        "Agent 运行环境",
        "说明当前是开发、测试还是正式环境。日常本机使用 development；"
        "正式部署可改为 production。该值主要出现在日志和健康信息中。",
        options=("development", "staging", "production"),
    ),
    FieldSpec(
        "service.log_level",
        "Agent 日志详细程度",
        "日常使用 INFO；排查问题时可临时改为 DEBUG；希望日志更少可选 WARNING 或 ERROR。",
        options=("DEBUG", "INFO", "WARNING", "ERROR"),
    ),
    FieldSpec(
        "service.cors_origins",
        "Agent 允许的网页来源",
        "允许哪些浏览器地址跨域直接调用 Agent API。多个地址用英文逗号分隔。"
        "通过当前 Nginx 同源访问时保持 localhost:5173,localhost:3000。"
        "不要填写星号，以免任意网站都能访问。",
    ),
    FieldSpec(
        "agent.name",
        "助手显示名称",
        "用户在会话和响应中看到的助手名称，只是展示名称，不影响模型能力。",
    ),
    FieldSpec(
        "agent.instructions_file",
        "Markdown Prompt 文件",
        "Agent 的系统提示词文件，路径相对于 agent-service 目录。"
        "默认是 prompts/shopping_agent.md。保存前程序会检查文件是否存在；"
        "修改 Prompt 前建议先备份原文件。",
    ),
    FieldSpec(
        "agent.welcome_instructions_file",
        "新会话开场白 Prompt 文件",
        "恩静在每次新建会话时生成开场白所使用的 Markdown Prompt。"
        "应保留“每次换一种自然表达、必须表明自己是恩静、只输出正文”等要求；"
        "路径相对于 agent-service 目录。",
    ),
    FieldSpec(
        "model.provider",
        "模型供应商标识",
        "用于健康信息和日志展示的可读标签，不决定实际请求协议。"
        "任何兼容 OpenAI Chat Completions 的服务都可以使用，默认写 openai-compatible。",
    ),
    FieldSpec(
        "model.timeout_seconds",
        "模型请求超时（秒）",
        "单次请求模型时最多等待多少秒。数值太小，网络较慢时会失败；"
        "数值太大，出错后要等更久。推荐 45 秒。",
        kind="float",
    ),
    FieldSpec(
        "runtime.mall_service_url",
        "Mall Service 内部地址",
        "Agent 工具访问商品和订单服务时使用的地址，不是浏览器地址。"
        "Docker Compose 使用 http://mall-service:8002；"
        "直接在电脑上运行服务时使用 http://127.0.0.1:8002。",
    ),
    FieldSpec(
        "runtime.mall_timeout_seconds",
        "Mall Service 超时（秒）",
        "查询商品或订单时最多等待业务服务多少秒。推荐 12 秒。",
        kind="float",
    ),
    FieldSpec(
        "runtime.max_history_items",
        "历史上下文条数上限",
        "每次请求最多把最近多少条历史交给模型。数值越大，记忆越长，但消耗更多 Token。"
        "推荐 64，允许范围 4 到 500。",
        kind="int",
    ),
    FieldSpec(
        "runtime.max_turns",
        "单次 ReAct 最大轮数",
        "一次用户请求里，Agent 最多执行多少轮“思考、调用工具、观察结果”。"
        "8 能处理常见多步查询，同时避免无限循环；允许范围 1 到 30。",
        kind="int",
    ),
    FieldSpec(
        "session_cache.redis_url",
        "会话缓存 Redis 地址",
        "Redis 是会话热缓存，数据丢失后可以从 MongoDB 重建。Docker 使用 "
        "redis://session-cache:6379/0；本机直接连接容器时使用 "
        "redis://127.0.0.1:6379/0。用户会话不设置过期时间。",
    ),
    FieldSpec(
        "session_cache.key_prefix",
        "缓存键前缀",
        "用于隔离不同环境或应用的 Redis 键。只使用英文字母、数字、冒号、"
        "下划线和短横线，默认 my-mall:agent。",
    ),
    FieldSpec(
        "session_cache.timeout_seconds",
        "缓存连接超时（秒）",
        "Redis 读写最多等待多少秒。Redis 超时会自动回退到 MongoDB，"
        "不会丢失用户的永久会话。推荐 2 秒。",
        kind="float",
    ),
    FieldSpec(
        "session_cache.welcome_ttl_seconds",
        "开场白缓存有效期（秒）",
        "缓存命中时直接复用已生成的开场白，避免重复消耗模型 Token。"
        "到期后自动从 Redis 删除并在下次请求时重新生成；用户会话不受此设置影响。"
        "默认 86400 秒，即 24 小时。",
        kind="int",
    ),
    FieldSpec(
        "session_archive.mongodb_url",
        "会话永久存储 MongoDB 地址",
        "MongoDB 保存完整 Agent 会话，是后台查看与恢复缓存的源数据。"
        "Docker 使用 mongodb://session-archive:27017；本机直接连接容器时使用 "
        "mongodb://127.0.0.1:27017。",
    ),
    FieldSpec(
        "session_archive.database",
        "会话数据库名称",
        "MongoDB 中保存 Agent 会话的数据库名称，默认 my_mall_agent。"
        "只能使用英文字母、数字和下划线；修改后新数据会使用新数据库。",
    ),
    FieldSpec(
        "session_archive.timeout_seconds",
        "永久存储超时（秒）",
        "MongoDB 连接或写入最多等待多少秒。超时后聊天会明确失败，"
        "不会在未保存永久记录的情况下继续模型调用。推荐 5 秒。",
        kind="float",
    ),
    FieldSpec(
        "session_archive.replica_set_name",
        "MongoDB 副本集名称",
        "多文档事务要求 MongoDB 以副本集运行。Docker Compose 的单节点副本集名为 rs0；"
        "使用托管 MongoDB 时填写服务商给出的实际副本集名称，不能留空。",
    ),
    FieldSpec(
        "session_archive.legacy_sqlite_path",
        "旧 SQLite 会话文件位置",
        "启动时从这个只读文件把旧版 conversations.sqlite3 中的会话幂等迁移到 MongoDB。"
        "Compose 使用 /legacy-data/conversations.sqlite3；本地直接运行使用 "
        "data/conversations.sqlite3。迁移不会删除原文件，留空可关闭迁移。",
    ),
)

MALL_FIELDS = (
    FieldSpec(
        "mysql.host",
        "MySQL 主机地址",
        "Mall Service 访问 MySQL 时使用的主机名。Docker Compose 中应保持 mysql；"
        "直接在电脑上运行 Mall Service 时使用 127.0.0.1。这个地址不是浏览器访问地址。",
    ),
    FieldSpec(
        "mysql.port",
        "MySQL 内部端口",
        "容器内部连接 MySQL 使用的端口，默认 3306。只有修改 MySQL 服务自身的监听端口时才需要修改，"
        "它与“MySQL 宿主机访问端口”不是同一个概念。",
        kind="int",
    ),
    FieldSpec(
        "mysql.database",
        "数据库名称",
        "Mall Service 使用的数据库名，默认 my_mall。建议只使用英文字母、数字和下划线。"
        "首次创建 MySQL 数据卷时会按这个名字初始化数据库。",
    ),
    FieldSpec(
        "mysql.user",
        "数据库用户名",
        "Mall Service 登录 MySQL 使用的应用账号，默认 mall。该账号只需要访问当前业务数据库。"
        "建议只使用英文字母、数字和下划线。",
    ),
    FieldSpec(
        "mysql.password",
        "数据库用户密码",
        "上面这个数据库用户（默认 mall）的密码。Mall Service 使用它连接 MySQL。"
        "修改后必须确保 MySQL 中的账号密码也已同步修改，否则商品、订单和健康检查都会失败。",
        password=True,
    ),
    FieldSpec(
        "mysql.root_password",
        "MySQL root 密码",
        "MySQL 管理账号的密码，仅在首次初始化数据卷或执行数据库管理操作时使用。"
        "Web、Agent 和 Mall Service 的正常请求都不会使用 root 账号。",
        password=True,
    ),
    FieldSpec(
        "deployment.host_ports.web",
        "Web 访问端口",
        "用户在浏览器访问前端页面时使用的宿主机端口，默认 3000。"
        "例如改为 3100 后访问地址就是 http://localhost:3100/。",
        kind="int",
    ),
    FieldSpec(
        "deployment.host_ports.agent",
        "Agent API 宿主机端口",
        "Agent Service 对宿主机开放的端口，默认 8001。浏览器通常通过 Web 的 /api/agent 代理访问，"
        "不需要直接使用此端口。",
        kind="int",
    ),
    FieldSpec(
        "deployment.host_ports.mall",
        "Mall API 宿主机端口",
        "Mall Service 对宿主机开放的端口，默认 8002。Agent 在容器内部仍通过 runtime.mall_service_url 访问，"
        "不会因为修改宿主机端口而改变内部调用地址。",
        kind="int",
    ),
    FieldSpec(
        "deployment.host_ports.mysql",
        "MySQL 宿主机访问端口",
        "MySQL 对宿主机开放的调试端口，默认 3306。Mall 在 Docker 内仍使用 mysql.port 连接，"
        "因此把这里改成 3307 不影响容器内部通信。",
        kind="int",
    ),
    FieldSpec(
        "deployment.host_ports.cache",
        "Redis 宿主机访问端口",
        "仅映射到本机回环地址的 Redis 调试端口，默认 6379。"
        "本地直接运行 Agent Service 时通过它访问 session-cache 容器。",
        kind="int",
    ),
    FieldSpec(
        "deployment.host_ports.archive",
        "MongoDB 宿主机访问端口",
        "仅映射到本机回环地址的 MongoDB 调试端口，默认 27017。"
        "本地直接运行 Agent Service 时通过它访问 session-archive 容器。",
        kind="int",
    ),
    FieldSpec(
        "mall.service_name",
        "Mall Service 名称",
        "Mall 服务在健康检查和日志里的内部名称。状态页要求它是 mall-service，通常不要改。",
    ),
    FieldSpec(
        "mall.version",
        "Mall Service 版本",
        "用于展示的版本号，不影响商品或订单数据。",
    ),
    FieldSpec(
        "mall.app_env",
        "Mall 运行环境",
        "说明 Mall Service 当前处于开发、测试还是正式环境，主要写入日志和健康信息。",
        options=("development", "staging", "production"),
    ),
    FieldSpec(
        "mall.log_level",
        "Mall 日志详细程度",
        "日常使用 INFO；排查数据库问题时可临时改为 DEBUG。",
        options=("DEBUG", "INFO", "WARNING", "ERROR"),
    ),
    FieldSpec(
        "mall.cors_origins",
        "Mall 允许的网页来源",
        "允许跨域直接调用 Mall API 的浏览器地址，多个地址用英文逗号分隔。"
        "同源访问通常保持 localhost:5173,localhost:3000，不要填写星号。",
    ),
)

ALL_FIELDS = QUICK_FIELDS + AGENT_FIELDS + MALL_FIELDS


def get_value(config: dict[str, Any], path: str, default: Any = "") -> Any:
    current: Any = config
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return default
        current = current[part]
    return current


def set_value(config: dict[str, Any], path: str, value: Any) -> None:
    parts = path.split(".")
    current = config
    for part in parts[:-1]:
        child = current.get(part)
        if not isinstance(child, dict):
            child = {}
            current[part] = child
        current = child
    current[parts[-1]] = value


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    source = path if path.is_file() else EXAMPLE_PATH
    data = yaml.safe_load(source.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{source} 顶层必须是配置分组")
    return data


def validate_config(config: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    required_paths = (
        "service.name",
        "agent.name",
        "agent.instructions_file",
        "agent.welcome_instructions_file",
        "model.provider",
        "runtime.mall_service_url",
        "session_cache.redis_url",
        "session_cache.key_prefix",
        "session_archive.mongodb_url",
        "session_archive.database",
        "session_archive.replica_set_name",
        "mysql.host",
        "mysql.database",
        "mysql.user",
        "mysql.password",
        "mysql.root_password",
        "mall.service_name",
    )
    for path in required_paths:
        if not str(get_value(config, path, "")).strip():
            errors.append(f"{path} 不能为空")

    for path in ("model.base_url", "runtime.mall_service_url"):
        value = str(get_value(config, path, "")).strip()
        if value and not value.startswith(("http://", "https://")):
            errors.append(f"{path} 必须以 http:// 或 https:// 开头")

    for path, schemes in (
        ("session_cache.redis_url", ("redis://", "rediss://")),
        (
            "session_archive.mongodb_url",
            ("mongodb://", "mongodb+srv://"),
        ),
    ):
        value = str(get_value(config, path, "")).strip()
        if value and not value.startswith(schemes):
            errors.append(
                f"{path} 必须以 {' 或 '.join(schemes)} 开头"
            )

    cache_prefix = str(
        get_value(config, "session_cache.key_prefix", "")
    ).strip()
    if cache_prefix and not re.fullmatch(r"[A-Za-z0-9:_-]+", cache_prefix):
        errors.append("缓存键前缀包含不支持的字符")

    for path, label in (
        ("mysql.database", "数据库名称"),
        ("mysql.user", "数据库用户名"),
        ("session_archive.database", "会话数据库名称"),
        ("session_archive.replica_set_name", "MongoDB 副本集名称"),
    ):
        value = str(get_value(config, path, "")).strip()
        if value and not re.fullmatch(r"[A-Za-z0-9_]+", value):
            errors.append(f"{label}只能包含英文字母、数字和下划线")

    for prompt_config, label in (
        ("agent.instructions_file", "Prompt 文件"),
        ("agent.welcome_instructions_file", "开场白 Prompt 文件"),
    ):
        prompt_file = str(get_value(config, prompt_config, "")).strip()
        if prompt_file:
            prompt_path = Path(prompt_file)
            if not prompt_path.is_absolute():
                prompt_path = PROJECT_ROOT / "agent-service" / prompt_path
            if not prompt_path.is_file():
                errors.append(f"{label}不存在：{prompt_path}")

    numeric_rules = (
        ("model.temperature", 0, 2, "模型回答随机性"),
        ("model.max_tokens", 64, 32768, "单次回复长度上限"),
        ("model.timeout_seconds", 1, 300, "模型请求超时"),
        ("runtime.mall_timeout_seconds", 1, 120, "Mall Service 超时"),
        ("runtime.max_history_items", 4, 500, "历史上下文条数上限"),
        ("runtime.max_turns", 1, 30, "单次 ReAct 最大轮数"),
        ("session_cache.timeout_seconds", 0.1, 30, "缓存连接超时"),
        (
            "session_cache.welcome_ttl_seconds",
            600,
            2592000,
            "开场白缓存有效期",
        ),
        ("session_archive.timeout_seconds", 0.1, 30, "永久存储超时"),
    )
    for path, minimum, maximum, label in numeric_rules:
        try:
            value = float(get_value(config, path))
        except (TypeError, ValueError):
            errors.append(f"{label}必须是数字")
            continue
        if not minimum <= value <= maximum:
            errors.append(f"{label}应在 {minimum} 到 {maximum} 之间")
    port_rules = (
        ("mysql.port", "MySQL 内部端口"),
        ("deployment.host_ports.web", "Web 访问端口"),
        ("deployment.host_ports.agent", "Agent API 宿主机端口"),
        ("deployment.host_ports.mall", "Mall API 宿主机端口"),
        ("deployment.host_ports.mysql", "MySQL 宿主机访问端口"),
        ("deployment.host_ports.cache", "Redis 宿主机访问端口"),
        ("deployment.host_ports.archive", "MongoDB 宿主机访问端口"),
    )
    for path, label in port_rules:
        try:
            port = int(get_value(config, path))
        except (TypeError, ValueError):
            errors.append(f"{label}必须是整数")
            continue
        if not 1 <= port <= 65535:
            errors.append(f"{label}必须在 1 到 65535 之间")
    return errors


def save_config(config: dict[str, Any], path: Path = CONFIG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    header = (
        "# 由根目录 configure.py 保存。\n"
        "# 此文件可能包含 API 密钥，已被 Git 忽略，请勿提交或分享。\n"
    )
    temporary.write_text(
        header + yaml.safe_dump(config, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    os.replace(temporary, path)
    if os.name != "nt":
        try:
            path.chmod(0o600)
        except OSError:
            pass


def detect_preset(config: dict[str, Any]) -> str:
    values = {key: str(get_value(config, key, "")) for key in DOCKER_VALUES}
    if values == DOCKER_VALUES:
        return PRESET_DOCKER
    if values == LOCAL_VALUES:
        return PRESET_LOCAL
    return PRESET_CUSTOM


class ModelConnectionError(RuntimeError):
    pass


def model_list_urls(base_url: str) -> list[str]:
    base = base_url.strip().rstrip("/")
    parsed = urlsplit(base)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ModelConnectionError("Base URL 必须是完整的 http:// 或 https:// 地址")
    if base.endswith("/models"):
        return [base]
    candidates = [f"{base}/models"]
    if not parsed.path.rstrip("/").endswith("/v1"):
        candidates.append(f"{base}/v1/models")
    return list(dict.fromkeys(candidates))


def fetch_available_models(
    base_url: str,
    api_key: str,
    timeout: float = 12,
) -> tuple[list[str], str]:
    if not api_key.strip():
        raise ModelConnectionError("请先填写模型 API 密钥")
    candidates = model_list_urls(base_url)
    last_not_found = ""
    for url in candidates:
        request = Request(
            url,
            headers={
                "Authorization": f"Bearer {api_key.strip()}",
                "Accept": "application/json",
                "User-Agent": "my-mall-config-ui/1.0",
            },
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                raw = response.read(2_000_001)
                if len(raw) > 2_000_000:
                    raise ModelConnectionError("模型列表响应过大，已停止读取")
                payload = json.loads(raw.decode("utf-8"))
        except HTTPError as exc:
            if exc.code in {401, 403}:
                raise ModelConnectionError(
                    "认证失败。请检查 API Key 是否正确、是否已过期，或有权限访问模型列表。"
                ) from exc
            if exc.code == 429:
                raise ModelConnectionError(
                    "服务返回“请求过多”或额度受限，请稍后再试并检查账户额度。"
                ) from exc
            if exc.code == 404:
                last_not_found = url
                continue
            raise ModelConnectionError(
                f"模型服务返回 HTTP {exc.code}，请检查 Base URL 和服务状态。"
            ) from exc
        except URLError as exc:
            reason = getattr(exc, "reason", exc)
            raise ModelConnectionError(
                f"无法连接模型服务：{reason}。请检查网络、Base URL 或代理设置。"
            ) from exc
        except TimeoutError as exc:
            raise ModelConnectionError("连接模型服务超时，请检查网络或稍后重试") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ModelConnectionError(
                "接口已响应，但返回的不是有效 JSON 模型列表。请确认 Base URL 指向兼容接口。"
            ) from exc

        if isinstance(payload, list):
            items = payload
        elif isinstance(payload, dict):
            items = payload.get("data") or payload.get("models") or []
        else:
            items = []
        models: list[str] = []
        if isinstance(items, list):
            for item in items:
                model_id = (
                    item
                    if isinstance(item, str)
                    else item.get("id") or item.get("name") or item.get("model")
                    if isinstance(item, dict)
                    else None
                )
                if isinstance(model_id, str) and model_id.strip():
                    models.append(model_id.strip())
        models = sorted(set(models))
        if not models:
            raise ModelConnectionError(
                "连接成功，但响应中没有找到可用模型。请确认该服务实现了 /models 接口。"
            )
        return models, url
    raise ModelConnectionError(
        "未找到模型列表接口。已尝试："
        + "、".join(candidates)
        + (f"（最后一次返回 404：{last_not_found}）" if last_not_found else "")
    )


def build_gui() -> None:
    import tkinter as tk
    from tkinter import messagebox, ttk

    class ConfigApp:
        def __init__(self, root: tk.Tk) -> None:
            self.root = root
            self.root.title("智选 Agent · 图形化配置中心")
            screen_width = self.root.winfo_screenwidth()
            screen_height = self.root.winfo_screenheight()
            width = max(820, min(1120, screen_width - 80))
            height = max(640, min(800, screen_height - 120))
            left = max(0, (screen_width - width) // 2)
            top = max(0, (screen_height - height) // 2)
            self.root.geometry(f"{width}x{height}+{left}+{top}")
            self.root.minsize(min(820, width), min(640, height))
            self.root.configure(bg=BACKGROUND)

            font_family = (
                "Microsoft YaHei UI"
                if sys.platform == "win32"
                else "PingFang SC"
                if sys.platform == "darwin"
                else "Noto Sans CJK SC"
            )
            self.font_family = font_family
            self.style = ttk.Style(self.root)
            if "clam" in self.style.theme_names():
                self.style.theme_use("clam")
            self.style.configure(".", font=(font_family, 10))
            self.style.configure("Page.TFrame", background=BACKGROUND)
            self.style.configure("Title.TLabel", background=BACKGROUND, foreground=INK)
            self.style.configure("Help.TLabel", background=BACKGROUND, foreground=MUTED)
            self.style.configure("Warning.TLabel", background="#fff3d9", foreground="#7b4b00")
            self.style.configure("TNotebook", background=BACKGROUND, borderwidth=0)
            self.style.configure("TNotebook.Tab", padding=(18, 10), font=(font_family, 10, "bold"))
            self.style.configure("Accent.TButton", padding=(18, 10))

            self.config = load_config()
            self.variables: dict[str, tk.StringVar] = {}
            self.preset_var = tk.StringVar(value=detect_preset(self.config))
            self.password_widgets: list[tuple[ttk.Entry, tk.BooleanVar]] = []
            self.connection_status_var = tk.StringVar(
                value="填写模型 API 密钥和 Base URL 后，可在这里测试连接并获取模型列表。"
            )
            self.status_var = tk.StringVar(value=f"当前文件：{CONFIG_PATH}")
            self.model_name_box: ttk.Combobox | None = None
            self.connection_button: ttk.Button | None = None

            self._build_header()
            self.notebook = ttk.Notebook(self.root)
            self.notebook.pack(fill="both", expand=True, padx=18, pady=(0, 12))
            self._build_quick_page()
            self._build_field_page("Agent Service 高级设置", AGENT_FIELDS)
            self._build_field_page("Mall Service 与数据库", MALL_FIELDS)
            self._build_help_page()
            self._build_footer()
            self.preset_var.trace_add("write", self._preset_changed)
            self._populate()

        def _build_header(self) -> None:
            header = ttk.Frame(self.root, style="Page.TFrame", padding=(22, 18, 22, 12))
            header.pack(fill="x")
            ttk.Label(
                header,
                text="智选 Agent · 图形化配置中心",
                style="Title.TLabel",
                font=(self.font_family, 20, "bold"),
            ).pack(anchor="w")
            ttk.Label(
                header,
                text="不需要手写 YAML。逐项填写并点击“保存配置”，Agent Service 与 Mall Service 下次启动时会直接读取它。",
                style="Help.TLabel",
            ).pack(anchor="w", pady=(5, 0))

        def _scroll_page(self) -> tuple[ttk.Frame, ttk.Frame]:
            page = ttk.Frame(self.notebook, style="Page.TFrame")
            canvas = tk.Canvas(page, background=BACKGROUND, highlightthickness=0)
            scrollbar = ttk.Scrollbar(page, orient="vertical", command=canvas.yview)
            canvas.configure(yscrollcommand=scrollbar.set)
            scrollbar.pack(side="right", fill="y")
            canvas.pack(side="left", fill="both", expand=True)
            content = ttk.Frame(canvas, style="Page.TFrame", padding=(18, 16))
            window = canvas.create_window((0, 0), window=content, anchor="nw")
            content.bind(
                "<Configure>",
                lambda _event: canvas.configure(scrollregion=canvas.bbox("all")),
            )
            canvas.bind(
                "<Configure>",
                lambda event: canvas.itemconfigure(window, width=event.width),
            )

            def wheel(event: tk.Event) -> str:
                canvas.yview_scroll(int(-event.delta / 120), "units")
                return "break"

            def bind_wheel(_event: tk.Event) -> None:
                canvas.bind_all("<MouseWheel>", wheel)

            def unbind_wheel(_event: tk.Event) -> None:
                canvas.unbind_all("<MouseWheel>")

            canvas.bind("<Enter>", bind_wheel)
            canvas.bind("<Leave>", unbind_wheel)
            return page, content

        def _section(self, parent: ttk.Frame, title: str, help_text: str) -> ttk.Frame:
            frame = ttk.Frame(parent, style="Page.TFrame")
            frame.pack(fill="x", pady=(0, 14))
            ttk.Label(
                frame,
                text=title,
                style="Title.TLabel",
                font=(self.font_family, 13, "bold"),
            ).pack(anchor="w")
            ttk.Label(
                frame,
                text=help_text,
                style="Help.TLabel",
                wraplength=760,
                justify="left",
            ).pack(anchor="w", pady=(3, 9))
            return frame

        def _build_quick_page(self) -> None:
            page, content = self._scroll_page()
            self.notebook.add(page, text="快速设置")

            warning = ttk.Label(
                content,
                text="密钥安全提示：API 密钥会保存在本机 config/config.yaml。该文件已加入 .gitignore，"
                "不会进入 Git；请不要复制、上传或发送这个文件。",
                style="Warning.TLabel",
                padding=(14, 11),
                wraplength=720,
                justify="left",
            )
            warning.pack(fill="x", pady=(0, 14))

            preset_section = self._section(
                content,
                "运行位置",
                "这是辅助选项，不会单独写入配置文件。选择 Docker Compose 或本地开发后，"
                "程序会自动填写 Agent、会话文件和数据库使用的地址；不确定时选 Docker Compose。",
            )
            preset_row = ttk.Frame(preset_section, style="Page.TFrame")
            preset_row.pack(fill="x", pady=(0, 8))
            ttk.Label(preset_row, text="服务运行位置", width=27).pack(side="left", anchor="n")
            preset_box = ttk.Combobox(
                preset_row,
                textvariable=self.preset_var,
                values=(PRESET_DOCKER, PRESET_LOCAL, PRESET_CUSTOM),
                state="readonly",
                width=48,
            )
            preset_box.pack(side="left", fill="x", expand=True)

            for spec in QUICK_FIELDS:
                self._add_field(content, spec)
                if spec.path == "model.base_url":
                    self._build_connection_test(content)

        def _build_field_page(self, title: str, fields: tuple[FieldSpec, ...]) -> None:
            page, content = self._scroll_page()
            self.notebook.add(page, text=title)
            ttk.Label(
                content,
                text="下面各项都附有说明。不能确定时，保留默认值即可。",
                style="Help.TLabel",
            ).pack(anchor="w", pady=(0, 12))
            for spec in fields:
                self._add_field(content, spec)

        def _build_help_page(self) -> None:
            page, content = self._scroll_page()
            self.notebook.add(page, text="使用说明")
            self._section(
                content,
                "新手只需完成这三步",
                "1. 在“快速设置”选择运行位置，填写模型 API 密钥和 Base URL。\n"
                "2. 点击“测试连接并获取模型列表”，再从“模型名称”下拉框选择可用模型。\n"
                "3. 点击左下角“保存配置”，然后运行 make restart 使服务重新读取。",
            )
            self._section(
                content,
                "哪些文件会被读取",
                f"实际配置文件：{CONFIG_PATH}\n"
                f"安全示例文件：{EXAMPLE_PATH}\n\n"
                "config/config.yaml 是运行时文件，可以包含密钥并被 Git 忽略。"
                "config/config.example.yaml 只保存无密钥模板，会进入 Git。",
            )
            self._section(
                content,
                "数据库密码和端口怎么填写",
                "数据库配置已经拆成主机、内部端口、数据库名、用户名、用户密码和 root 密码，"
                "不再需要手写一整串连接地址。Mall Service 会自动组合这些字段。"
                "宿主机访问端口只影响电脑如何访问容器，不会破坏容器内部通信。",
            )
            self._section(
                content,
                "保存后没有立即生效怎么办",
                "配置在容器下次启动时读取。点击保存后运行 make restart。"
                "修改 Prompt 文件本身不需要重新构建镜像。",
            )
            self._section(
                content,
                "修改数据库密码后如何生效",
                "新建空数据卷时，MySQL 会自动使用配置中心里的用户名和密码。"
                "如果数据卷已经初始化，请在保存后执行 make restart：scripts/compose.py 会为现有数据卷"
                "生成只在本机保存的密码同步 SQL，由 MySQL 在启动时自动校正应用用户和 root 密码。"
                "请通过 make 命令启动，不要绕过包装脚本直接执行 docker compose up。",
            )

        def _add_field(self, parent: ttk.Frame, spec: FieldSpec) -> None:
            container = ttk.Frame(parent, style="Page.TFrame")
            container.pack(fill="x", pady=(0, 13))
            row = ttk.Frame(container, style="Page.TFrame")
            row.pack(fill="x")
            ttk.Label(row, text=spec.label, width=27).pack(side="left", anchor="n", pady=(7, 0))
            variable = self.variables.get(spec.path)
            if variable is None:
                variable = tk.StringVar()
                self.variables[spec.path] = variable
            if spec.path == "model.name":
                widget = ttk.Combobox(
                    row,
                    textvariable=variable,
                    values=(),
                    state="normal",
                )
                widget.pack(side="left", fill="x", expand=True)
                self.model_name_box = widget
            elif spec.options:
                widget = ttk.Combobox(
                    row,
                    textvariable=variable,
                    values=spec.options,
                    state="normal",
                )
                widget.pack(side="left", fill="x", expand=True)
            else:
                widget = ttk.Entry(
                    row,
                    textvariable=variable,
                    show="*" if spec.password else "",
                )
                widget.pack(side="left", fill="x", expand=True)
                if spec.password:
                    visible = tk.BooleanVar(value=False)
                    self.password_widgets.append((widget, visible))
                    ttk.Checkbutton(
                        row,
                        text="显示密钥" if spec.path == "model.api_key" else "显示密码",
                        variable=visible,
                        command=lambda entry=widget, state=visible: entry.configure(
                            show="" if state.get() else "*"
                        ),
                    ).pack(side="left", padx=(10, 0))
            ttk.Label(
                container,
                text=spec.help,
                style="Help.TLabel",
                wraplength=640,
                justify="left",
            ).pack(anchor="w", padx=(220, 0), pady=(5, 0))

        def _build_connection_test(self, parent: ttk.Frame) -> None:
            row = ttk.Frame(parent, style="Page.TFrame")
            row.pack(fill="x", pady=(0, 13))
            ttk.Label(row, text="连接测试", width=27).pack(side="left", anchor="n")
            self.connection_button = ttk.Button(
                row,
                text="测试连接并获取模型列表",
                command=self._test_connection,
            )
            self.connection_button.pack(side="left")
            ttk.Label(
                row,
                textvariable=self.connection_status_var,
                style="Help.TLabel",
                wraplength=520,
                justify="left",
            ).pack(side="left", fill="x", expand=True, padx=(12, 0))

        def _populate(self) -> None:
            for spec in ALL_FIELDS:
                self.variables[spec.path].set(str(get_value(self.config, spec.path, "")))
            if self.model_name_box is not None:
                current_model = self.variables["model.name"].get().strip()
                self.model_name_box.configure(values=(current_model,) if current_model else ())
            self.connection_status_var.set(
                "填写模型 API 密钥和 Base URL 后，可在这里测试连接并获取模型列表。"
            )
            self.preset_var.set(detect_preset(self.config))

        def _test_connection(self) -> None:
            api_key = self.variables["model.api_key"].get().strip()
            base_url = self.variables["model.base_url"].get().strip()
            if not api_key:
                messagebox.showerror(
                    "缺少 API 密钥",
                    "请先填写“模型 API 密钥”，再测试连接。",
                    parent=self.root,
                )
                return
            if not base_url:
                messagebox.showerror(
                    "缺少 Base URL",
                    "请先填写“模型服务地址（Base URL）”，再测试连接。",
                    parent=self.root,
                )
                return
            if self.connection_button is not None:
                self.connection_button.configure(
                    state="disabled",
                    text="正在连接模型服务...",
                )
            self.connection_status_var.set("正在请求模型列表，请稍候...")

            def worker() -> None:
                try:
                    models, used_url = fetch_available_models(base_url, api_key)
                except Exception as exc:
                    self.root.after(0, lambda error=exc: self._connection_failed(str(error)))
                else:
                    self.root.after(
                        0,
                        lambda: self._connection_succeeded(models, used_url),
                    )

            threading.Thread(target=worker, name="model-connection-test", daemon=True).start()

        def _connection_failed(self, message: str) -> None:
            if self.connection_button is not None:
                self.connection_button.configure(
                    state="normal",
                    text="测试连接并获取模型列表",
                )
            self.connection_status_var.set(f"连接失败：{message}")
            messagebox.showerror("连接测试失败", message, parent=self.root)

        def _connection_succeeded(self, models: list[str], used_url: str) -> None:
            if self.connection_button is not None:
                self.connection_button.configure(
                    state="normal",
                    text="重新测试并刷新模型列表",
                )
            if self.model_name_box is not None:
                self.model_name_box.configure(values=models)
            current = self.variables["model.name"].get().strip()
            if current not in models:
                self.variables["model.name"].set("")
            self.connection_status_var.set(
                f"连接成功：发现 {len(models)} 个模型。请在下方“模型名称”下拉框中选择。"
            )
            self.status_var.set(f"连接成功，模型列表来自 {used_url}")
            messagebox.showinfo(
                "连接成功",
                f"认证和接口连接均成功，共发现 {len(models)} 个可用模型。\n\n"
                "请回到“模型名称”字段，点击下拉箭头选择本次要使用的模型。",
                parent=self.root,
            )

        def _preset_changed(self, *_args: Any) -> None:
            preset = self.preset_var.get()
            values = DOCKER_VALUES if preset == PRESET_DOCKER else LOCAL_VALUES if preset == PRESET_LOCAL else {}
            for path, value in values.items():
                if path in self.variables:
                    self.variables[path].set(value)
            if values:
                self.status_var.set(f"已套用“{preset}”地址预设，点击“保存配置”后生效。")

        def _collect(self) -> dict[str, Any]:
            result = copy.deepcopy(self.config)
            for spec in ALL_FIELDS:
                raw = self.variables[spec.path].get().strip()
                if spec.kind == "int":
                    try:
                        value: Any = int(raw)
                    except ValueError as exc:
                        raise ValueError(f"“{spec.label}”必须是整数") from exc
                elif spec.kind == "float":
                    try:
                        value = float(raw)
                    except ValueError as exc:
                        raise ValueError(f"“{spec.label}”必须是数字") from exc
                else:
                    value = raw
                set_value(result, spec.path, value)
            return result

        def save(self) -> None:
            try:
                config = self._collect()
            except ValueError as exc:
                messagebox.showerror("配置有误", str(exc), parent=self.root)
                return
            errors = validate_config(config)
            if errors:
                messagebox.showerror(
                    "请修正以下问题",
                    "\n".join(f"• {item}" for item in errors),
                    parent=self.root,
                )
                return
            mysql_fields = (
                "mysql.host",
                "mysql.port",
                "mysql.database",
                "mysql.user",
                "mysql.password",
                "mysql.root_password",
            )
            changed_mysql = [
                path
                for path in mysql_fields
                if str(get_value(config, path, "")) != str(get_value(self.config, path, ""))
            ]
            if changed_mysql and not messagebox.askyesno(
                "数据库配置发生变化",
                "数据库主机、账号或密码已经修改。\n\n"
                "保存后执行 make restart，新的启动包装脚本会自动同步现有 MySQL 数据卷中的账号密码。"
                "如果绕过 make 直接运行 docker compose up，则不会执行自动同步。\n\n仍然保存配置吗？",
                parent=self.root,
            ):
                return
            missing_model = [
                label
                for path, label in (
                    ("model.base_url", "Base URL"),
                    ("model.api_key", "API 密钥"),
                    ("model.name", "模型名称"),
                )
                if not str(get_value(config, path, "")).strip()
            ]
            if missing_model:
                if not messagebox.askyesno(
                    "模型配置尚未完整",
                    "以下内容尚未填写："
                    + "、".join(missing_model)
                    + "。服务可以启动，但导购对话会返回 503。仍然保存吗？",
                    parent=self.root,
                ):
                    return
            try:
                save_config(config)
            except OSError as exc:
                messagebox.showerror("保存失败", f"无法写入配置：\n{exc}", parent=self.root)
                return
            self.config = config
            self.status_var.set(f"已保存：{CONFIG_PATH}。请运行 make restart 使容器重新读取。")
            messagebox.showinfo(
                "配置已保存",
                "配置已保存到 config/config.yaml。\n\n"
                "如果服务正在运行，请执行 make restart 使配置生效。",
                parent=self.root,
            )

        def reload(self) -> None:
            self.config = load_config(CONFIG_PATH)
            self._populate()
            self.status_var.set(f"已重新读取：{CONFIG_PATH}")

        def restore_example(self) -> None:
            if not messagebox.askyesno(
                "载入示例值",
                "这会用示例文件覆盖当前表单，但只有再点击“保存配置”才会写入。继续吗？",
                parent=self.root,
            ):
                return
            self.config = load_config(EXAMPLE_PATH)
            self._populate()
            self.status_var.set("已载入示例值，尚未保存。")

        def open_folder(self) -> None:
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(CONFIG_PATH.parent)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(CONFIG_PATH.parent)])
            else:
                subprocess.Popen(["xdg-open", str(CONFIG_PATH.parent)])

        def _build_footer(self) -> None:
            footer = ttk.Frame(self.root, style="Page.TFrame", padding=(18, 0, 18, 16))
            footer.pack(fill="x")
            left = ttk.Frame(footer, style="Page.TFrame")
            left.pack(side="left", fill="x", expand=True)
            ttk.Button(left, text="保存配置", style="Accent.TButton", command=self.save).pack(
                side="left"
            )
            ttk.Button(left, text="重新加载", command=self.reload).pack(side="left", padx=(8, 0))
            ttk.Button(left, text="载入示例值", command=self.restore_example).pack(
                side="left", padx=(8, 0)
            )
            ttk.Button(left, text="打开配置文件夹", command=self.open_folder).pack(
                side="left", padx=(8, 0)
            )
            ttk.Label(
                footer,
                textvariable=self.status_var,
                style="Help.TLabel",
                wraplength=420,
                justify="right",
            ).pack(side="right", padx=(12, 0))

    root = tk.Tk()
    ConfigApp(root)
    root.mainloop()


def main() -> int:
    parser = argparse.ArgumentParser(description="智选 Agent 图形化配置中心")
    parser.add_argument(
        "--check-config",
        action="store_true",
        help="只校验 config/config.yaml，不打开图形界面",
    )
    args = parser.parse_args()
    if args.check_config:
        config = load_config()
        errors = validate_config(config)
        if errors:
            print("\n".join(errors))
            return 1
        print(f"配置有效：{CONFIG_PATH}")
        return 0
    try:
        build_gui()
    except Exception as exc:
        print(f"无法启动图形化配置程序：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
