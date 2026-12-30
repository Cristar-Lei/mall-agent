import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type CSSProperties,
} from "react";

import { initialChecks, runHealthChecks } from "../services/status";
import type { CheckState, ServiceCheck } from "../types/status";

const POLL_INTERVAL_MS = 15_000;

function RefreshIcon({ spinning }: { spinning: boolean }) {
  return (
    <svg
      aria-hidden="true"
      className={spinning ? "spin" : ""}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M20 7v5h-5" />
      <path d="M19 12a7 7 0 1 0-2.05 4.95" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="m5 12.5 4.3 4.3L19 7" />
    </svg>
  );
}

function CrossIcon() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.1"
      strokeLinecap="round"
    >
      <path d="M7 7l10 10M17 7 7 17" />
    </svg>
  );
}

function ClockIcon() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 7.5v5l3.2 1.8" />
    </svg>
  );
}

function RadioIcon() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <circle cx="12" cy="12" r="2" fill="currentColor" stroke="none" />
      <path d="M8.4 8.4a5.1 5.1 0 0 0 0 7.2M15.6 8.4a5.1 5.1 0 0 1 0 7.2" />
      <path d="M5.5 5.5a9.2 9.2 0 0 0 0 13M18.5 5.5a9.2 9.2 0 0 1 0 13" />
    </svg>
  );
}

function ChevronIcon() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="m9 6 6 6-6 6" />
    </svg>
  );
}

const STATE_COPY: Record<CheckState, string> = {
  checking: "检查中",
  online: "在线",
  offline: "离线",
};

function statusTone(services: ServiceCheck[], checking: boolean) {
  const online = services.filter((service) => service.state === "online").length;
  if (checking && online === 0) return "checking";
  if (online === services.length) return "online";
  return online === 0 ? "offline" : "degraded";
}

function headlineFor(tone: string, online: number, total: number) {
  if (tone === "checking") return "正在核对三路信号。";
  if (tone === "online") return "三路信号，全部接通。";
  if (tone === "offline") return "信号尚未接通。";
  return `${online} 路已通，${total - online} 路待处理。`;
}

function summaryFor(tone: string) {
  if (tone === "checking") {
    return "正在确认页面入口、导购 Agent 与业务数据服务是否能够正常响应。";
  }
  if (tone === "online") {
    return "从页面入口到 Agent 决策，再到 MySQL 商品数据，整条导购链路已经具备运行条件。";
  }
  return "页面入口仍可访问，但未接通的服务需要先查看下方探测结果并完成修复。";
}

function ServiceStateIcon({ state }: { state: CheckState }) {
  if (state === "online") return <CheckIcon />;
  if (state === "offline") return <CrossIcon />;
  return <span className="checking-mark" aria-hidden="true" />;
}

function Switchboard({
  services,
  tone,
}: {
  services: ServiceCheck[];
  tone: string;
}) {
  return (
    <aside className="switchboard" aria-hidden="true">
      <div className="switchboard-topline">
        <span>实时链路</span>
        <span className="switchboard-code">WEB → AGENT → MYSQL</span>
      </div>
      <div className="route-map">
        <div className="route-line" />
        {services.map((service, index) => (
          <div
            className="route-stop"
            data-state={service.state}
            key={service.id}
            style={{ "--stop-index": index } as CSSProperties}
          >
            <span className="route-dot">
              <span />
            </span>
            <strong>{service.name}</strong>
            <small>{service.role}</small>
          </div>
        ))}
      </div>
      <div className="switchboard-readout">
        <span className="readout-signal">
          <RadioIcon />
        </span>
        <span>
          <strong>
            {tone === "online"
              ? "链路闭合"
              : tone === "checking"
                ? "正在采样"
                : "链路存在断点"}
          </strong>
          <small>
            {tone === "online"
              ? "浏览器 → FastAPI → MySQL"
              : tone === "checking"
                ? "读取三路健康状态"
                : "修复后点击重新自检"}
          </small>
        </span>
      </div>
    </aside>
  );
}

export default function StatusPage() {
  const [services, setServices] = useState<ServiceCheck[]>(initialChecks);
  const [checking, setChecking] = useState(true);
  const [lastChecked, setLastChecked] = useState<Date | null>(null);

  const runCheck = useCallback(async (showChecking: boolean) => {
    setChecking(true);
    if (showChecking) {
      setServices((current) =>
        current.map((service) => ({
          ...service,
          state: "checking",
          latencyMs: null,
          message: "正在探测",
          detail: "等待健康检查结果",
        })),
      );
    }
    const next = await runHealthChecks();
    setServices(next);
    setLastChecked(new Date());
    setChecking(false);
  }, []);

  useEffect(() => {
    void runCheck(true);
    const timer = window.setInterval(() => {
      void runCheck(false);
    }, POLL_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [runCheck]);

  const onlineCount = services.filter((service) => service.state === "online").length;
  const tone = statusTone(services, checking);
  const headline = headlineFor(tone, onlineCount, services.length);
  const agentService = services.find((service) => service.id === "agent");
  const modelNotice = useMemo(() => {
    if (!agentService || agentService.state !== "online") {
      return "等待 Agent 健康信息";
    }
    return agentService.detail.includes("未配置")
      ? "模型 API 密钥尚未配置；请运行 make config-ui，在 config/config.yaml 中填写。"
      : "模型配置已就绪，可以继续多轮导购对话。";
  }, [agentService]);

  return (
    <div className="status-shell" data-tone={tone}>
      <div className="blueprint-grid" aria-hidden="true" />

      <header className="topbar">
        <a className="wordmark" href="/status" aria-label="智选 Agent 系统状态首页">
          <span className="wordmark-mark">智</span>
          <span className="wordmark-copy">
            <strong>智选 Agent</strong>
            <small>系统状态</small>
          </span>
        </a>

        <div className="topbar-actions">
          <span className="poll-hint">
            <ClockIcon />
            每 15 秒自动巡检
          </span>
          <button
            className="refresh-button"
            type="button"
            onClick={() => void runCheck(false)}
            disabled={checking}
          >
            <RefreshIcon spinning={checking} />
            {checking ? "正在自检" : "重新自检"}
          </button>
        </div>
      </header>

      <main>
        <section className="hero" aria-labelledby="status-headline">
          <div className="hero-copy">
            <p className="section-kicker">
              <span />
              开市检查
            </p>
            <h1 id="status-headline">{headline}</h1>
            <p className="hero-summary">{summaryFor(tone)}</p>
            <div className="hero-meta">
              <span>
                <RadioIcon />
                {services.length} 个服务在册
              </span>
              <span>
                <ClockIcon />
                上次结果：
                {lastChecked
                  ? lastChecked.toLocaleTimeString("zh-CN", { hour12: false })
                  : "尚未完成"}
              </span>
            </div>
          </div>

          <Switchboard services={services} tone={tone} />
        </section>

        <section className="status-board" aria-labelledby="service-list-title">
          <div className="board-heading">
            <div>
              <p className="section-kicker">
                <span />
                服务通道
              </p>
              <h2 id="service-list-title">三路启动状态</h2>
            </div>
            <p className="board-count" aria-live="polite">
              <strong>{onlineCount}</strong>
              <span>/ {services.length} 在线</span>
            </p>
          </div>

          <div className="service-list">
            {services.map((service, index) => (
              <article
                className="service-row"
                data-state={service.state}
                key={service.id}
              >
                <div className="service-order" aria-hidden="true">
                  <span>{String(index + 1).padStart(2, "0")}</span>
                  <ChevronIcon />
                </div>

                <div className="service-content">
                  <div className="service-heading">
                    <span className="state-pill">
                      <ServiceStateIcon state={service.state} />
                      {STATE_COPY[service.state]}
                    </span>
                    <span className="service-role">{service.role}</span>
                  </div>
                  <h3>{service.name}</h3>
                  <p>{service.description}</p>
                  <div className="stack-list" aria-label="技术栈">
                    {service.stack.map((item) => (
                      <span key={item}>{item}</span>
                    ))}
                  </div>
                </div>

                <div className="service-telemetry">
                  <div className="telemetry-block endpoint-block">
                    <span>探测地址</span>
                    <code>{service.endpoint}</code>
                  </div>
                  <div className="telemetry-pair">
                    <div className="telemetry-block">
                      <span>往返耗时</span>
                      <strong>
                        {service.latencyMs === null ? "—" : `${service.latencyMs} ms`}
                      </strong>
                    </div>
                    <div className="telemetry-block">
                      <span>运行信息</span>
                      <strong>{service.detail}</strong>
                    </div>
                  </div>
                  <p className="service-message">{service.message}</p>
                </div>
              </article>
            ))}
          </div>
        </section>

        <section className="field-notes" aria-label="状态页说明">
          <article>
            <span className="note-index">判定</span>
            <h2>什么算启动成功</h2>
            <p>服务返回 HTTP 200，且健康响应中的 status 为 ok。超时、非 200 或无效 JSON 都显示为离线。</p>
          </article>
          <article>
            <span className="note-index">模型</span>
            <h2>密钥不影响启动</h2>
            <p>{modelNotice}</p>
          </article>
          <article>
            <span className="note-index">数据</span>
            <h2>状态来自真实依赖</h2>
            <p>Mall Service 的健康检查会实际查询 MySQL；数据库不可用时接口返回 503。</p>
          </article>
        </section>
      </main>

      <footer className="status-footer">
        <span>智选 Agent · 电商导购工作台</span>
        <span>入口 /status · 自动巡检 15s</span>
      </footer>
    </div>
  );
}

