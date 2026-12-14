import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  use: {
    baseURL: "http://127.0.0.1:5611",
    viewport: { width: 1280, height: 720 },
  },
  webServer: {
    command: "npm run preview -- --host 127.0.0.1 --port 5611 --strictPort",
    url: "http://127.0.0.1:5611",
    reuseExistingServer: !process.env.CI,
  },
});