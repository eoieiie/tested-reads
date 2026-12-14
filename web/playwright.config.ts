import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  use: {
    baseURL: "http://127.0.0.1:5612",
    viewport: { width: 1280, height: 720 },
  },
  webServer: {
    command: "npm run preview -- --host 127.0.0.1 --port 5612 --strictPort",
    url: "http://127.0.0.1:5612",
    reuseExistingServer: !process.env.CI,
  },
});