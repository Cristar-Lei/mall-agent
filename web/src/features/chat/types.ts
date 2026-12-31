import type { UiProduct } from "../catalog/model";

export type AgentStep = {
  id: string;
  label: string;
  status: "running" | "completed" | "failed";
};

export type Turn = {
  id: string;
  question: string;
  analysis: string;
  answer: string;
  products: UiProduct[];
  nextQuestions: string[];
  steps: AgentStep[];
  status: "loading" | "done" | "error";
};
