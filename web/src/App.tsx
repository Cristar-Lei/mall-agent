import { useEffect } from "react";

import StatusPage from "./pages/StatusPage";

function isStatusPath() {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  return path === "/status";
}

export default function App() {
  const statusRoute = isStatusPath();

  useEffect(() => {
    if (!statusRoute) {
      window.location.replace("/status");
    }
  }, [statusRoute]);

  if (!statusRoute) {
    return (
      <main className="redirect-screen">
        <p>正在打开系统状态页…</p>
        <a href="/status">进入 /status</a>
      </main>
    );
  }

  return <StatusPage />;
}

