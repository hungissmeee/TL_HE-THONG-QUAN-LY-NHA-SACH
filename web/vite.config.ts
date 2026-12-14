import { fileURLToPath } from "node:url";
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

const projectRoot = fileURLToPath(new URL("../", import.meta.url));

function envBoolean(value: string | undefined, fallback: boolean): boolean {
  if (value === undefined || value.trim() === "") return fallback;
  return ["1", "true", "yes", "on"].includes(value.trim().toLowerCase());
}

function envPort(value: string | undefined, fallback: number): number {
  const port = Number(value);
  return Number.isInteger(port) && port >= 1 && port <= 65535 ? port : fallback;
}

export default defineConfig(({ command, mode }) => {
  // Keep one .env file at the repository root for both Vite and FastAPI.
  const env = loadEnv(mode, projectRoot, "");
  const allowedHosts = (env.BOOKSTORE_VITE_ALLOWED_HOSTS || "localhost,127.0.0.1")
    .split(",")
    .map((host) => host.trim())
    .filter(Boolean);

  return {
    envDir: projectRoot,
    base: command === "build" ? "/admin/" : "/",
    plugins: [react()],
    build: { outDir: "dist-admin", emptyOutDir: true },
    server: {
      host: env.BOOKSTORE_VITE_HOST || "127.0.0.1",
      port: envPort(env.BOOKSTORE_VITE_PORT, 12345),
      strictPort: envBoolean(env.BOOKSTORE_VITE_STRICT_PORT, true),
      allowedHosts,
      proxy: {
        "/api": {
          target: env.BOOKSTORE_API_TARGET || "http://127.0.0.1:8000",
          changeOrigin: false,
          headers: { "X-Forwarded-Proto": "http" },
        },
      },
    },
  };
});
