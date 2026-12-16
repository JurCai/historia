// Cross-check the browser runtime against the checked-in Python verification report.
const fs = require("node:fs");
const path = require("node:path");
const { webcrypto } = require("node:crypto");
const root = path.resolve(__dirname, "..");
global.window = {};
global.crypto = webcrypto;
global.fetch = async resource => {
  const relative = String(resource).replaceAll("\\", "/");
  const file = path.join(root, relative);
  if (!file.startsWith(root + path.sep)) throw new Error("Unexpected network request in offline verification: " + resource);
  try { return new Response(fs.readFileSync(file)); }
  catch { return new Response("Not found", { status: 404 }); }
};
eval(fs.readFileSync(path.join(root, "static-api.js"), "utf8"));

(async () => {
  const report = JSON.parse(fs.readFileSync(path.join(root, "docs/baseline-verification.json"), "utf8"));
  const expected = new Map(report.decision.paths.map(row => [row.path, row]));
  const bootstrap = await window.staticApi("/api/bootstrap");
  for (const chars of ["A", "B", "C"]) {
    // Enumerate every five-choice path through the same API used by the page.
    for (const first of ["A", "B", "C"]) {
      for (const second of ["A", "B", "C"]) {
        for (const third of ["A", "B", "C"]) {
          for (const fourth of ["A", "B", "C"]) {
            const pathKey = first + second + third + fourth + chars;
            const session = await window.staticApi("/api/decision/start", { method: "POST", body: "{}" });
            let result;
            for (const choice of pathKey) {
              const next = await window.staticApi("/api/decision/choose", {
                method: "POST", body: JSON.stringify({ session_id: session.session_id, option: choice })
              });
              if (next.finished) result = next.result;
              else session.scene = next.scene;
              session.session_id = next.session_id;
            }
            const row = expected.get(pathKey);
            if (!row || JSON.stringify(result.state) !== JSON.stringify(row.state) ||
                result.decision.ending_id !== row.ending_id || result.decision.matched_rule !== row.matched_rule || result.score !== row.score) {
              throw new Error(`Static/Python mismatch at ${pathKey}: got ${JSON.stringify({ state: result.state, ending: result.decision.ending_id, rule: result.decision.matched_rule, score: result.score })}; expected ${JSON.stringify(row)}`);
            }
          }
        }
      }
    }
  }
  if (bootstrap.presets.length !== 2) throw new Error("Expected two offline presets");
  for (const preset of bootstrap.presets) {
    const archive = await window.staticApi("/api/timeline/replay", { method: "POST", body: JSON.stringify(preset) });
    if (!archive.cached || !archive.audit || !archive.replay_fingerprint) throw new Error(`Static preset replay failed: ${preset.world_title}`);
  }
  let failedClosed = false;
  try {
    await window.staticApi("/api/timeline/replay", { method: "POST", body: JSON.stringify({ node_id: "log-02", user_text: "未缓存测试输入" }) });
  } catch { failedClosed = true; }
  if (!failedClosed) throw new Error("Uncached offline input did not fail closed");
  process.stdout.write("PASS: 243 static paths match Python; two presets replay; uncached offline input fails closed.\n");
})().catch(error => { console.error(error); process.exitCode = 1; });
