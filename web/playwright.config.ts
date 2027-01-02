import { defineConfig } from "@playwright/test";

/** A second server, whose settings are like in AWS: tests/e2e/cognito.spec.ts. */
export const COGNITO_URL = "http://localhost:5174";
export const COGNITO = {
  VITE_COGNITO_ISSUER: "https://issuer.test/pool",
  VITE_COGNITO_CLIENT_ID: "client",
  VITE_COGNITO_LOGIN_URL: "https://login.test",
};

// Against the built site and a local chat-api with the mock model: `docker compose up -d chat-api`.
export default defineConfig({
  testDir: "tests/e2e",
  forbidOnly: !!process.env.CI,
  workers: 2,
  reporter: process.env.CI ? [["github"], ["list"]] : "list",
  use: {
    baseURL: "http://localhost:5173",
    channel: "chrome", // the installed one
    locale: "ru-RU",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { viewport: { width: 1440, height: 900 } } },
    { name: "mobile", use: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } },
  ],
  webServer: [
    {
      command: "npm run build && npm run preview",
      url: "http://localhost:5173",
      reuseExistingServer: !process.env.CI,
    },
    { command: "npm run dev -- --port 5174", url: COGNITO_URL, env: COGNITO },
  ],
});
