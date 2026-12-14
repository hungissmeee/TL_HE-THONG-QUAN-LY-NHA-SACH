import http from "node:http";
import { createReadStream, existsSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const WEB_ROOT = path.dirname(fileURLToPath(import.meta.url));
const DIST_ROOT = path.resolve(WEB_ROOT, "dist-shop");
const HOST = process.env.BOOKSTORE_SHOP_SERVER_HOST || "0.0.0.0";
const PORT = Number(process.env.BOOKSTORE_SHOP_SERVER_PORT || 80);
const API_TARGET = new URL(process.env.BOOKSTORE_API_TARGET || "http://127.0.0.1:8000");

if (API_TARGET.protocol !== "http:") {
  throw new Error("BOOKSTORE_API_TARGET must use the internal HTTP FastAPI endpoint.");
}

const MIME_TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".gif": "image/gif",
  ".ico": "image/x-icon",
  ".woff": "font/woff",
  ".woff2": "font/woff2",
  ".ttf": "font/ttf",
  ".map": "application/json; charset=utf-8",
};

function sendJson(response, statusCode, payload) {
  if (response.headersSent) {
    response.destroy();
    return;
  }
  const body = JSON.stringify(payload);
  response.writeHead(statusCode, {
    "Content-Type": "application/json; charset=utf-8",
    "Content-Length": Buffer.byteLength(body),
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
  });
  response.end(body);
}

function proxyApi(request, response) {
  const headers = {
    ...request.headers,
    host: API_TARGET.host,
    "x-forwarded-for": request.socket.remoteAddress || "",
    "x-forwarded-host": request.headers.host || "",
    "x-forwarded-proto": "http",
    "x-forwarded-port": String(PORT),
  };
  const upstream = http.request({
    hostname: API_TARGET.hostname,
    port: Number(API_TARGET.port || 80),
    method: request.method,
    path: request.url || "/",
    headers,
  }, (upstreamResponse) => {
    response.writeHead(upstreamResponse.statusCode || 502, upstreamResponse.headers);
    upstreamResponse.pipe(response);
  });
  upstream.on("error", (error) => {
    console.error("FastAPI proxy error:", error.message);
    sendJson(response, 502, {
      detail: "Không kết nối được FastAPI tại 127.0.0.1:8000. Hãy kiểm tra cửa sổ backend.",
    });
  });
  request.on("aborted", () => upstream.destroy());
  request.pipe(upstream);
}

function serveFile(request, response, filePath, isSpaEntry = false) {
  let fileStat;
  try {
    fileStat = statSync(filePath);
  } catch {
    sendJson(response, 404, { detail: "Không tìm thấy tài nguyên." });
    return;
  }
  if (!fileStat.isFile()) {
    sendJson(response, 404, { detail: "Không tìm thấy tài nguyên." });
    return;
  }
  const extension = path.extname(filePath).toLowerCase();
  const isHashedAsset = filePath.includes(path.sep + "assets" + path.sep);
  const cacheControl = isSpaEntry ? "no-cache" : isHashedAsset
    ? "public, max-age=31536000, immutable"
    : "public, max-age=3600";
  response.writeHead(200, {
    "Content-Type": MIME_TYPES[extension] || "application/octet-stream",
    "Content-Length": fileStat.size,
    "Cache-Control": cacheControl,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
  });
  if (request.method === "HEAD") {
    response.end();
    return;
  }
  const stream = createReadStream(filePath);
  stream.on("error", (error) => {
    console.error("Static file read error:", error.message);
    if (!response.headersSent) sendJson(response, 500, { detail: "Không đọc được tệp giao diện." });
    else response.destroy();
  });
  stream.pipe(response);
}

const server = http.createServer((request, response) => {
  const method = (request.method || "GET").toUpperCase();
  const requestUrl = new URL(request.url || "/", "http://shop.local");
  const pathname = requestUrl.pathname;

  if (pathname === "/api" || pathname.startsWith("/api/")) {
    proxyApi(request, response);
    return;
  }
  if (method !== "GET" && method !== "HEAD") {
    sendJson(response, 405, { detail: "Phương thức không được hỗ trợ." });
    return;
  }

  let decodedPath;
  try {
    decodedPath = decodeURIComponent(pathname);
  } catch {
    sendJson(response, 400, { detail: "Đường dẫn không hợp lệ." });
    return;
  }
  if (decodedPath.includes("\0")) {
    sendJson(response, 400, { detail: "Đường dẫn không hợp lệ." });
    return;
  }

  const relativePath = decodedPath.replace(/^\/+/, "");
  const candidate = path.resolve(DIST_ROOT, relativePath);
  if (candidate !== DIST_ROOT && !candidate.startsWith(DIST_ROOT + path.sep)) {
    sendJson(response, 403, { detail: "Đường dẫn không được phép." });
    return;
  }

  let targetFile = candidate;
  let targetIsFile = false;
  try {
    if (existsSync(candidate)) {
      const info = statSync(candidate);
      if (info.isFile()) targetIsFile = true;
      else if (info.isDirectory() && existsSync(path.join(candidate, "index.html"))) {
        targetFile = path.join(candidate, "index.html");
        targetIsFile = true;
      }
    }
  } catch {
    targetIsFile = false;
  }
  if (targetIsFile) {
    serveFile(request, response, targetFile, path.basename(targetFile) === "storefront.html");
    return;
  }

  // All customer routes fallback to storefront.html; missing assets remain 404.
  if (path.extname(decodedPath)) {
    sendJson(response, 404, { detail: "Không tìm thấy tài nguyên tĩnh." });
    return;
  }
  const storefrontEntry = path.join(DIST_ROOT, "storefront.html");
  if (!existsSync(storefrontEntry)) {
    sendJson(response, 503, { detail: "Chưa có bản build Shop. Hãy chạy npm run build:shop." });
    return;
  }
  serveFile(request, response, storefrontEntry, true);
});

server.on("error", (error) => {
  console.error("BookHub Shop HTTP server failed:", error.message);
  process.exitCode = 1;
});
server.listen(PORT, HOST, () => {
  console.log("BookHub Shop listening at http://" + HOST + ":" + PORT);
  console.log("Static root: " + DIST_ROOT);
  console.log("API proxy: http://" + API_TARGET.host);
});
