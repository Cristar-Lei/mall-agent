import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv, type Plugin } from "vite";

function healthEndpoint(): Plugin {
  const payload = JSON.stringify({
    status: "ok",
    service: "web",
    runtime: "vite",
  });

  return {
    name: "my-mall-web-health",
    configureServer(server) {
      server.middlewares.use("/healthz", (request, response, next) => {
        if (request.method !== "GET") {
          next();
          return;
        }
        response.statusCode = 200;
        response.setHeader("Content-Type", "application/json; charset=utf-8");
        response.end(payload);
      });
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const agentTarget = env.AGENT_SERVICE_URL || "http://127.0.0.1:8001";
  const mallTarget = env.MALL_SERVICE_URL || "http://127.0.0.1:8002";

  return {
    plugins: [react(), healthEndpoint()],
    server: {
      host: "0.0.0.0",
      port: 5173,
      proxy: {
        "/api/agent": {
          target: agentTarget,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api\/agent/, ""),
        },
        "/api/mall": {
          target: mallTarget,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api\/mall/, ""),
        },
      },
    },
    preview: {
      host: "0.0.0.0",
      port: 4173,
      proxy: {
        "/api/agent": {
          target: agentTarget,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api\/agent/, ""),
        },
        "/api/mall": {
          target: mallTarget,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api\/mall/, ""),
        },
      },
    },
  };
});

