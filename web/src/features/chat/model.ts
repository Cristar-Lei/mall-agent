export function stepFallbackLabel(label: string, completed: boolean) {
  const semantic = label.replace(/^正在/, "");
  return `${completed ? "已完成" : "未完成"} · ${semantic}`;
}
