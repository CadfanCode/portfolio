// Screenshot the live skepparklar.se header logo (K-flag SVG + wordmark) on a
// transparent background, via the Chrome DevTools Protocol. No npm packages:
// Node 22's built-in fetch and WebSocket are enough. Usage:
//   node capture-skepparklar-logo.mjs <chrome-binary> <user-data-dir> <out.png>
import { spawn } from "node:child_process";
import { writeFileSync } from "node:fs";

const [bin, profile, out] = process.argv.slice(2);
const port = 9300 + Math.floor(Math.random() * 500);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const proc = spawn(
  bin,
  [`--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, "--no-sandbox",
   "--hide-scrollbars", "--disable-gpu", "about:blank"],
  { stdio: "ignore" },
);

try {
  let targets;
  for (let i = 0; i < 50; i++) {
    try { targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json(); break; }
    catch { await sleep(200); }
  }
  const page = targets.find((t) => t.type === "page");
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  let id = 0;
  const pending = new Map();
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  };
  const send = (method, params = {}) =>
    new Promise((res, rej) => {
      const i = ++id;
      pending.set(i, (m) => (m.error ? rej(new Error(JSON.stringify(m.error))) : res(m.result)));
      ws.send(JSON.stringify({ id: i, method, params }));
    });
  const evaluate = async (expression) => {
    const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails));
    return r.result.value;
  };

  await send("Page.enable");
  // Light theme is the site's default; force it regardless of the OS.
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: "light" }] });
  await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 16, mobile: false });
  await send("Emulation.setDefaultBackgroundColorOverride", { color: { r: 0, g: 0, b: 0, a: 0 } });
  await send("Page.navigate", { url: "https://skepparklar.se" });

  const selector = "header a[href='/'] > span";
  for (let i = 0; i < 100; i++) {
    if (await evaluate(`!!document.querySelector(${JSON.stringify(selector)}) && document.readyState === 'complete'`)) break;
    await sleep(200);
  }
  await evaluate("document.fonts.ready.then(() => true)");
  await evaluate(`document.documentElement.removeAttribute('data-theme'), true`);
  // Backgrounds and borders off everywhere, everything but the logo hidden. The
  // logo's own markup, font and colours are not touched.
  await evaluate(`(() => {
    const logo = document.querySelector(${JSON.stringify(selector)});
    const s = document.createElement('style');
    s.textContent = '*{background:transparent!important;background-image:none!important;' +
      'border-color:transparent!important;box-shadow:none!important;' +
      'backdrop-filter:none!important;-webkit-backdrop-filter:none!important}' +
      'body *{visibility:hidden!important}' +
      '[data-logo-capture],[data-logo-capture] *{visibility:visible!important}';
    document.head.appendChild(s);
    logo.setAttribute('data-logo-capture', '');
    return true;
  })()`);
  await evaluate("document.fonts.ready.then(() => true)");
  await sleep(500);
  const info = await evaluate(`(() => {
    const el = document.querySelector('[data-logo-capture]');
    const r = el.getBoundingClientRect();
    const t = el.querySelector('span');
    return { x: r.x, y: r.y, width: r.width, height: r.height,
      color: getComputedStyle(t).color, font: getComputedStyle(t).fontFamily,
      weight: getComputedStyle(t).fontWeight,
      loaded: [...document.fonts].filter(f => f.status === 'loaded').map(f => f.family + ' ' + f.weight) };
  })()`);
  console.log(JSON.stringify(info));
  const shot = await send("Page.captureScreenshot", {
    format: "png", captureBeyondViewport: false,
    clip: { x: info.x, y: info.y, width: info.width, height: info.height, scale: 1 },
  });
  writeFileSync(out, Buffer.from(shot.data, "base64"));
  ws.close();
} finally {
  proc.kill();
}
