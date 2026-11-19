import { resolve } from "node:path";
import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => {
  // Reads the repo's .env for the config only; variables already set win.
  const env = loadEnv(mode, resolve(import.meta.dirname, ".."), "");
  return {
    plugins: [react()],
    server: {
      proxy: { "/api": env.BACKEND_URL || "http://127.0.0.1:8000" },
    },
    test: {
      environment: "jsdom",
      coverage: {
        include: ["src/**"],
        exclude: ["src/main.tsx"],
        thresholds: { statements: 80 },
      },
    },
  };
});
