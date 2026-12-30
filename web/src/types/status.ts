export type ServiceId = "web" | "agent" | "mall";

export type CheckState = "checking" | "online" | "offline";

export type ServiceCheck = {
  id: ServiceId;
  name: string;
  role: string;
  description: string;
  endpoint: string;
  stack: string[];
  state: CheckState;
  latencyMs: number | null;
  message: string;
  detail: string;
};

