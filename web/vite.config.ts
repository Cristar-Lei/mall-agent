import { fileURLToPath } from "node:url";
import path from "node:path";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv, type Plugin } from "vite";

const projectRoot = fileURLToPath(new URL(".", import.meta.url));

function healthPayload() {
  return JSON.stringify({
    status: "ok",
    service: "web",
    runtime: "vite",
  });
}

function attachHealthRoute(middlewares: { use: (handler: any) => void }) {
  middlewares.use((request: any, response: any, next: () => void) => {
    const pathname = String(request.url || "").split("?")[0];
    if (pathname !== "/healthz") {
      next();
      return;
    }
    if (request.method !== "GET") {
      next();
      return;
    }
    response.statusCode = 200;
    response.setHeader("Content-Type", "application/json; charset=utf-8");
    response.end(healthPayload());
  });
}

function statusRoute(): Plugin {
  function rewriteStatusUrl(request: { url?: string }) {
    const [pathname, query = ""] = String(request.url || "").split("?");
    if (pathname === "/status" || pathname === "/status/") {
      request.url = `/status.html${query ? `?${query}` : ""}`;
    }
  }

  return {
    name: "my-mall-status-route",
    configureServer(server) {
      server.middlewares.use((request, _response, next) => {
        rewriteStatusUrl(request);
        next();
      });
    },
    configurePreviewServer(server) {
      server.middlewares.use((request, _response, next) => {
        rewriteStatusUrl(request);
        next();
      });
    },
  };
}

function healthEndpoint(): Plugin {
  return {
    name: "my-mall-web-health",
    configureServer(server) {
      attachHealthRoute(server.middlewares);
    },
    configurePreviewServer(server) {
      attachHealthRoute(server.middlewares);
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const agentTarget = env.AGENT_SERVICE_URL || "http://127.0.0.1:8001";
  const mallTarget = env.MALL_SERVICE_URL || "http://127.0.0.1:8002";

  return {
    build: {
      rollupOptions: {
        input: {
          demo: path.resolve(projectRoot, "index.html"),
          status: path.resolve(projectRoot, "status.html"),
        },
      },
    },
    plugins: [react(), tailwindcss(), statusRoute(), healthEndpoint()],
    server: {
      host: "0.0.0.0",
      port: 5173,
      proxy: {
        "/api/agent": {
          target: agentTarget,
          changeOrigin: true,
          rewrite: (url) => url.replace(/^\/api\/agent/, ""),
        },
        "/api/mall": {
          target: mallTarget,
          changeOrigin: true,
          rewrite: (url) => url.replace(/^\/api\/mall/, ""),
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
          rewrite: (url) => url.replace(/^\/api\/agent/, ""),
        },
        "/api/mall": {
          target: mallTarget,
          changeOrigin: true,
          rewrite: (url) => url.replace(/^\/api\/mall/, ""),
        },
      },
    },
  };
});

