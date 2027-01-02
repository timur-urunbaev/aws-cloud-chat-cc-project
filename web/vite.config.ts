import { createHmac } from "node:crypto";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import type { Connect, Plugin } from "vite";
import { defineConfig } from "vitest/config";

// The same as DEV_KEY in services/api-common/api_common/auth.py, which accepts it only with AUTH_MODE=dev.
const DEV_KEY = "local-development-only-not-a-secret";

function devToken(name: string): string {
  const encode = (value: object) => Buffer.from(JSON.stringify(value)).toString("base64url");
  const exp = Math.floor(Date.now() / 1000) + 3600;
  const content = `${encode({ alg: "HS256", typ: "JWT" })}.${encode({ sub: `dev-${name}`, exp })}`;
  return `${content}.${createHmac("sha256", DEV_KEY).update(content).digest("base64url")}`;
}

/** Signs in without Cognito. Exists only in the local server, not in the built site. */
function devLogin(): Plugin {
  const answer: Connect.NextHandleFunction = (request, response) => {
    const name = new URL(request.url ?? "", "http://localhost").searchParams.get("name") ?? "";
    response.statusCode = /^[a-z0-9-]{1,32}$/.test(name) ? 200 : 400;
    response.end(response.statusCode === 200 ? devToken(name) : "");
  };
  return {
    name: "dev-login",
    configureServer: (server) => void server.middlewares.use("/dev/token", answer),
    configurePreviewServer: (server) => void server.middlewares.use("/dev/token", answer),
  };
}

const local = {
  host: "localhost",
  port: 5173, // a sign-in address allowed in Cognito
  strictPort: true,
  proxy: {
    "/api/registry": process.env.XOP_REGISTRY_API ?? "http://127.0.0.1:8001",
    "/api": process.env.XOP_API ?? "http://127.0.0.1:8000",
  },
};

export default defineConfig({
  plugins: [react(), tailwindcss(), devLogin()],
  build: { chunkSizeWarningLimit: 800 }, // about 250 KB with gzip
  server: local,
  preview: local,
  test: { environment: "jsdom", include: ["tests/unit/**/*.test.{ts,tsx}"], restoreMocks: true },
});
