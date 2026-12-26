import { test } from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

test("public watcher keeps the previous pair on errors, then publishes only changed pages", async t => {
  const root = mkdtempSync(join(tmpdir(), "bookhub-build-"));
  const write = (name, text) => writeFileSync(join(root, name), text);
  const read = name => readFileSync(join(root, name), "utf8");
  mkdirSync(join(root, "src"));
  mkdirSync(join(root, "public/assets/products"), {recursive: true});
  write("package.json", '{"type":"module"}');
  write("tsconfig.json", '{"compilerOptions":{"noEmit":true,"skipLibCheck":true},"include":["src"]}');
  write("vite.config.ts", 'export default {base:"/admin/"}');
  write("vite.shop.config.ts", 'export default {build:{rollupOptions:{input:"storefront.html"}}}');
  const html = file => '<html><head></head><body><script type="module" src="/src/' + file + '.ts"></script></body></html>';
  write("index.html", html("admin"));
  write("storefront.html", html("shop"));
  write("src/admin.ts", 'console.log("admin")');
  write("src/shop.ts", 'console.log("shop")');

  const watcher = spawn(process.execPath, [resolve("scripts/public-build.mjs"), "--watch"], { cwd: root });
  t.after(async () => {
    if (watcher.exitCode === null) {
      const stopped = once(watcher, "exit");
      watcher.kill();
      await stopped;
    }
    rmSync(root, {recursive: true, force: true});
  });
  let log = "";
  for (const pipe of [watcher.stdout, watcher.stderr]) pipe.on("data", data => { log += data; });
  async function waitFor(message) {
    for (let i = 0; i < 600; i++) {
      if (log.includes(message)) { log = ""; return; }
      if (watcher.exitCode !== null) break;
      await sleep(100);
    }
    assert.fail("Expected " + message + "\n" + log);
  }

  await waitFor("Published:");
  const admin = read("dist-admin/index.html");
  const shop = read("dist-shop/storefront.html");
  assert.match(admin, /name="bookhub-admin" content="[a-f0-9]{64}"/);
  assert.match(shop, /name="bookhub-shop" content="[a-f0-9]{64}"/);
  const oldScript = admin.match(/src="\/admin\/([^"]+\.js)"/)[1];

  write("src/admin.ts", 'console.log("new admin")');
  write("storefront.html", html("missing"));
  await waitFor("Build failed.");
  assert.equal(read("dist-admin/index.html"), admin);
  assert.equal(read("dist-shop/storefront.html"), shop);

  write("storefront.html", html("shop"));
  await waitFor("Published:");
  assert.notEqual(read("dist-admin/index.html"), admin);
  assert.equal(read("dist-shop/storefront.html"), shop);
  assert.ok(existsSync(join(root, "dist-admin", oldScript)));

  // Simulate a second launcher taking ownership of this checkout.
  write("node_modules/.bookhub/watcher", "other");
  for (let i = 0; i < 50 && watcher.exitCode === null; i++) await sleep(100);
  assert.equal(watcher.exitCode, 0);
});
