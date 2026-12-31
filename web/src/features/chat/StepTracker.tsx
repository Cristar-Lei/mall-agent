import { useId, useState } from "react";
import { Check, ChevronDown, Sparkles, X } from "lucide-react";

import type { AgentStep } from "./types";

export default function StepTracker({ steps }: { steps: AgentStep[] }) {
  const [open, setOpen] = useState(true);
  const listId = useId();
  if (!steps.length) return null;

  const running = steps.filter((step) => step.status === "running").length;
  const failed = steps.filter((step) => step.status === "failed").length;
  const completed = steps.length - running - failed;
  const summary = running
    ? `执行中 · 已完成 ${completed}/${steps.length}`
    : failed
      ? `${failed} 步未完成`
      : `${steps.length} 步已完成`;

  return (
    <section className="step-tracker" aria-label="Agent 执行过程">
      <button
        type="button"
        className="step-toggle"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen((value) => !value)}
      >
        <span className="step-toggle-title">
          <Sparkles size={14} />
          执行过程
        </span>
        <span className="step-toggle-summary" aria-live="polite">
          {summary}
        </span>
        <ChevronDown
          size={16}
          className={open ? "step-toggle-chevron open" : "step-toggle-chevron"}
        />
      </button>
      {open && (
        <ol id={listId} className="step-list">
          {steps.map((step) => (
            <li key={step.id} className={`step-item ${step.status}`}>
              <span className="step-marker" aria-hidden="true">
                {step.status === "running" ? (
                  <span className="step-spinner" />
                ) : step.status === "completed" ? (
                  <Check size={14} />
                ) : (
                  <X size={14} />
                )}
              </span>
              <span className="step-label">{step.label}</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
