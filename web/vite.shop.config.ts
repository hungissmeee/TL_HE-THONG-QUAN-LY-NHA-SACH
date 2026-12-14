import { fileURLToPath } from "node:url";
import { defineConfig, loadEnv, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

const root = fileURLToPath(new URL("../", import.meta.url));

function shopRootEntryPlugin(): Plugin {
  const rewriteShopEntry = (request: { url?: string }, _response: unknown, next: () => void) => {
    const requestUrl = new URL(request.url || "/", "http://localhost");
    const pathname = requestUrl.pathname;
    const isApiOrViteInternal = pathname.startsWith("/api/") || pathname.startsWith("/@");
    const isStaticAsset = /\\.[a-zA-Z0-9]+$/.test(pathname) || pathname.startsWith("/assets/");
    // Admin owns index.html. Rewrite every customer-facing SPA route to the
    // Shop entry, while leaving API, Vite internals and files untouched.
    if (!isApiOrViteInternal && !isStaticAsset) {
      request.url = "/storefront.html" + requestUrl.search;
    }
    next();
  };

  return {
    name: "bookhub-shop-root-entry",
    configureServer(server) {
      server.middlewares.use(rewriteShopEntry);
    },
    configurePreviewServer(server) {
      server.middlewares.use(rewriteShopEntry);
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, root, "");
  const allowedHosts = (env.BOOKSTORE_VITE_ALLOWED_HOSTS || "localhost,127.0.0.1")
    .split(",")
    .map((host) => host.trim())
    .filter(Boolean);

  return {
    envDir: root,
    plugins: [react(), shopRootEntryPlugin()],
    build: {
      outDir: "dist-shop",
      emptyOutDir: true,
      rollupOptions: {
        input: fileURLToPath(new URL("./storefront.html", import.meta.url)),
      },
    },
    server: {
      host: env.BOOKSTORE_SHOP_VITE_HOST || "127.0.0.1",
      port: Number(env.BOOKSTORE_SHOP_VITE_PORT || 5173),
      strictPort: (env.BOOKSTORE_SHOP_VITE_STRICT_PORT || "true").toLowerCase() !== "false",
      allowedHosts,
      proxy: {
        "/api": {
          target: env.BOOKSTORE_API_TARGET || "http://127.0.0.1:8000",
          changeOrigin: false,
        },
      },
    },
  };
});
