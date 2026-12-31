# 配置目录

- `config.yaml`：本机实际运行配置，可能包含模型 API 密钥。此文件已被 `.gitignore` 忽略，只供本机服务读取。
- `config.example.yaml`：无密钥示例模板，会进入 Git。首次启动时 `make start` 会从它复制出 `config.yaml`。

推荐不要直接手写 YAML，而是在项目根目录运行：

```text
python configure.py
```

图形化配置器提供逐字段说明、模型地址预设、输入校验、原子保存，以及“测试连接并获取模型列表”功能。填写任意 OpenAI 兼容服务的 API Key 和 Base URL 后，可测试认证并把账号可用的模型填入下拉框。

Redis、MongoDB 和 MySQL 的连接地址、超时与生命周期参数也在界面中维护。MongoDB 副本集承载事务写入，旧 SQLite 路径用于启动时幂等迁移。用户会话保存在 MongoDB，Redis 只是可重建热缓存；开场白缓存使用 `welcome_ttl_seconds` 自动过期，用户会话不设置 TTL。MySQL 用户名和密码，以及 Web、Agent API、Mall API、MySQL、Redis、MongoDB 的宿主机访问端口同样由图形配置器管理。`make start` 会先读取 `config/config.yaml`，再把这些 Compose 所需参数交给 Docker；应用服务自身仍直接读取 YAML。

对已经初始化的 MySQL 数据卷，启动包装脚本会生成只有本机可见的幂等账号同步 SQL，并在 MySQL 开放连接前自动校正应用用户和 root 密码。因此保存数据库凭据变化后直接运行 `make restart` 即可，不需要手动删除数据卷。请使用 `make` 命令启动，不要绕过包装脚本直接执行 `docker compose up`。
