// Run from web/. Only the final, compiled files are visible to Caddy.
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, renameSync, rmSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { build } from "vite";
import { fileURLToPath } from "node:url";

const apps = {
  admin: { config: "vite.config.ts", entry: "index.html" },
  shop: { config: "vite.shop.config.ts", entry: "storefront.html" },
};
const cache = "node_modules/.bookhub";
const stamp = join(cache, "published");
const watcher = join(cache, "watcher");
const compiler = fileURLToPath(new URL("../node_modules/typescript/bin/tsc", import.meta.url));
const hash = value => createHash("sha256").update(value).digest("hex");

function* files(dir) {
  for (const file of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, file.name);
    // Product uploads are served live and are not frontend source changes.
    if (path === join("public", "assets", "products")) continue;
    if (file.isDirectory()) yield* files(path);
    else if (file.isFile()) yield path;
  }
}

// A short polling interval also covers Windows editors which replace files on save.
function snapshot() {
  const inputs = [...files("src"), ...files("public"), "storefront.html", "index.html",
    "vite.config.ts", "vite.shop.config.ts", "tsconfig.json", "package.json"];
  return hash(inputs.sort().map(path => {
    const info = statSync(path, { bigint: true, throwIfNoEntry: false });
    return [path, info?.mtimeNs, info?.size].join(":");
  }).join("\n"));
}

function move(source, target) {
  mkdirSync(dirname(target), { recursive: true });
  renameSync(source, target);
}

// Retire only previously published Vite chunks, never uploads or arbitrary files.
// Older tabs can still lazy-load the previous UI while a form is open.
function retireChunks(app, current) {
  const manifest = join(cache, app + ".json");
  const old = existsSync(manifest) ? JSON.parse(readFileSync(manifest, "utf8")) : {};
  const next = Object.fromEntries(current.map(file => [file, null]));
  for (const [file, retired] of Object.entries(old)) {
    if (file in next || !/^assets\/[\w.-]+\.(js|css)$/.test(file)) continue;
    if (retired && Date.now() - retired > 7 * 86400000) {
      rmSync(join("dist-" + app, file), { force: true });
    } else {
      next[file] = retired ?? Date.now();
    }
  }
  writeFileSync(manifest, JSON.stringify(next));
}

async function publish(selected, before, update) {
  execFileSync(process.execPath, [compiler, "-b"], { stdio: "inherit" });
  const stage = mkdtempSync(".bookhub-build-");
  const releases = [];
  try {
    const shared = createHash("sha256");
    for (const path of [...files("public")].sort()) shared.update(path).update(readFileSync(path));
    const publicHash = shared.digest("hex");
    for (const app of selected) {
      const { config, entry } = apps[app];
      const dir = join(stage, app);
      const result = await build({ configFile: config, build: { outDir: dir, copyPublicDir: false } });
      // Keep standalone builds complete. On watched saves, skip the live image library.
      cpSync("public", dir, { recursive: true, filter: path =>
        !update || path !== join("public", "assets", "products") });
      const page = join(dir, entry);
      const html = readFileSync(page, "utf8");
      // The entry already contains Vite's content-hashed JS and CSS references.
      if (!html.includes("</head>")) throw new Error("Missing </head> in " + entry);
      const version = hash(html + publicHash);
      const tag = '<meta name="bookhub-' + app + '" content="' + version + '">';
      writeFileSync(page, html.replace("</head>", tag + "</head>"));
      const chunks = result.output.map(asset => asset.fileName);
      releases.push({ app, dir, entry, chunks, dest: "dist-" + app });
    }
    if (snapshot() !== before) throw new Error("Source changed during build. Discarding intermediate output.");

    // Install dependencies of BOTH pages before atomically replacing either entry.
    for (const { dir, entry, dest } of releases) {
      for (const path of files(dir)) {
        const name = relative(dir, path);
        if (name !== entry) move(path, join(dest, name));
      }
    }
    const installed = [];
    try {
      for (const { dir, entry, dest } of releases) {
        const target = join(dest, entry);
        const previous = join(dir, ".previous");
        if (existsSync(target)) {
          if (readFileSync(target).equals(readFileSync(join(dir, entry)))) continue;
          cpSync(target, previous);
        }
        move(join(dir, entry), target);
        installed.push({ previous, target });
      }
    } catch (error) {
      for (const { previous, target } of installed) {
        if (existsSync(previous)) move(previous, target);
        else rmSync(target, { force: true });
      }
      throw error;
    }
    for (const { app, chunks } of releases) {
      try { retireChunks(app, chunks); } catch (error) { console.warn("Chunk cleanup:", error.message); }
    }
    if (selected.length === 2) writeFileSync(stamp, before);
    console.log("Published:", selected.join(", "));
  } finally {
    rmSync(stage, { recursive: true, force: true });
  }
}

async function watch() {
  // A new PowerShell launcher can replace a watcher left open after a restart.
  const owner = String(process.pid);
  writeFileSync(watcher, owner);
  let last = existsSync(stamp) ? readFileSync(stamp, "utf8") : "";
  console.log("Watching Shop and Admin. Press Ctrl+C to stop.");
  for (;;) {
    await sleep(1000);
    try {
      if (!existsSync(watcher) || readFileSync(watcher, "utf8") !== owner) return;
      const next = snapshot();
      if (last === next) continue;
      await sleep(700);
      if (snapshot() !== next || readFileSync(watcher, "utf8") !== owner) continue;
      last = next;
      // A fresh process per build picks up new configuration and serializes builds.
      execFileSync(process.execPath, [process.argv[1], "--update"], { stdio: "inherit" });
    } catch (error) {
      console.error("Build failed. Keeping the last release and watching for edits.", error.message);
    }
  }
}

mkdirSync(cache, { recursive: true });
const arg = process.argv[2];
if (arg === "--watch") await watch();
else await publish(arg && arg !== "--update" ? [arg] : Object.keys(apps), snapshot(), arg === "--update");
