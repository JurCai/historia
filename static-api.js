/* Browser-only runtime for GitHub Pages. All game state and verdict rules are public here. */
(() => {
  const archives = new Map();
  const sessions = new Map();
  let bootstrap;
  let ai = { enabled: false, provider: "deepseek", model: "deepseek-chat", apiKey: "" };

  const json = async path => {
    const response = await fetch(path);
    if (!response.ok) throw new Error(`无法读取 ${path}（HTTP ${response.status}）`);
    return response.json();
  };
  const clone = value => JSON.parse(JSON.stringify(value));
  const canonical = value => Array.isArray(value) ? `[${value.map(canonical).join(",")}]`
    : value && typeof value === "object" ? `{${Object.keys(value).sort().map(k => `${JSON.stringify(k)}:${canonical(value[k])}`).join(",")}}`
    : JSON.stringify(value);
  const stripHeadings = text => text.replace(/\r\n/g, "\n").split(/(?<=\n)/).filter(line => !line.startsWith("##")).join("");
  const sha256 = async value => {
    const bytes = new TextEncoder().encode(value);
    const digest = await crypto.subtle.digest("SHA-256", bytes);
    return [...new Uint8Array(digest)].map(x => x.toString(16).padStart(2, "0")).join("");
  };
  const clamp = (n, max) => Math.max(0, Math.min(max, n));
  const roundEven = value => {
    const floor = Math.floor(value), fraction = value - floor;
    return fraction < 0.5 ? floor : fraction > 0.5 ? floor + 1 : (floor % 2 === 0 ? floor : floor + 1);
  };

  async function init() {
    if (bootstrap) return bootstrap;
    const [game, timeline, systemPrompt, ironLaw, userTemplate, jsonRule, north, open] = await Promise.all([
      json("data/decision_case.json"), json("data/timeline.json"),
      fetch("prompts/reason_system.txt").then(r => r.text()).then(stripHeadings), fetch("prompts/iron_law.txt").then(r => r.text()).then(stripHeadings),
      fetch("prompts/reason_user.txt").then(r => r.text()).then(stripHeadings), fetch("prompts/json_rule.txt").then(r => r.text()).then(stripHeadings),
      json("runs/northcape_misread_archive.json"), json("runs/open_tide_archive.json")
    ]);
    bootstrap = { game, timeline, prompts: { systemPrompt, ironLaw, userTemplate, jsonRule },
      presets: [north, open].map(a => ({ archive_id: `${a.world_title}.json`, node_id: a.node_id, user_text: a.user_text, world_title: a.world_title })) };
    bootstrap.presets.forEach((p, i) => archives.set(p.archive_id, i ? open : north));
    return bootstrap;
  }

  function sessionPublic(s) {
    return { session_id: s.id, state: clone(s.state), step: s.step, scene_count: bootstrap.game.scenes.length,
      finished: s.finished, history: s.history.map(({ delta, before, after, hypothesis, ...shown }) => shown) };
  }
  function publicScene(scene) {
    return { ...scene, options: scene.options.map(({ key, label, detail }) => ({ key, label, detail })) };
  }
  function decide(state) {
    for (let i = 0; i < bootstrap.game.rules.length; i++) {
      const rule = bootstrap.game.rules[i];
      if (Object.entries(rule.when).every(([stat, bounds]) =>
        (bounds.gte === undefined || state[stat] >= bounds.gte) && (bounds.lte === undefined || state[stat] <= bounds.lte))) {
        return { ending_id: rule.ending, matched_rule: i + 1, rule_explanation: rule.explanation, ...clone(bootstrap.game.endings[rule.ending]) };
      }
    }
    const ending = bootstrap.game.default_ending;
    return { ending_id: ending, matched_rule: null, rule_explanation: "未命中优先规则，进入默认的折中结局。", ...clone(bootstrap.game.endings[ending]) };
  }
  async function finish(s) {
    const game = bootstrap.game, maxTotal = game.max_value * game.stats.length;
    const score = roundEven(Object.values(s.state).reduce((a, b) => a + b, 0) / maxTotal * 100);
    const hypothesis = [...s.history].reverse().find(h => h.hypothesis)?.hypothesis ?? null;
    const mystery = game.mystery ? { question: game.mystery.question, hypothesis,
      correct: hypothesis === game.mystery.answer,
      explanation: game.mystery.explanations[hypothesis] || "没有形成可核验的判断。" } : null;
    const result = { score, score_explanation: `四维状态总和 ÷ ${maxTotal} × 100；分数只用于本模型内比较。`,
      decision: decide(s.state), state: clone(s.state), path: s.history.map(h => h.option).join(""), history: clone(s.history) };
    if (mystery) result.mystery = mystery;
    result.archive = { format: "historia-decision-v1", case_id: game.id, case_version: game.version, path: result.path,
      state: result.state, score, decision: result.decision, history: result.history, ai_involved_in_verdict: false };
    if (mystery) result.archive.mystery = mystery;
    result.archive.replay_fingerprint = await sha256(canonical(result.archive));
    return result;
  }
  function promptFor(nodeId, userText) {
    const { timeline } = bootstrap, nodes = timeline.nodes;
    const index = nodes.findIndex(n => n.id === nodeId);
    if (index < 0) throw new Error("未知的时间线节点。");
    if (index === nodes.length - 1) throw new Error("最后一个真实节点之后没有本存档覆盖的推演节点。");
    const fmt = n => `${n.year}（${n.era}）${n.title}：${n.fact}`;
    const before = nodes.slice(0, index).map(n => "  " + fmt(n)).join("\n");
    const after = nodes.slice(index + 1).map(n => "  " + fmt(n)).join("\n");
    const laws = timeline.laws.map((l, i) => `${i + 1}. ${l.name}：${l.text}`).join("\n");
    const sys = bootstrap.prompts.systemPrompt.replace("{iron_law}", bootstrap.prompts.ironLaw)
      .replace("{laws}", laws);
    const user = bootstrap.prompts.userTemplate.replace("{title}", timeline.title).replace("{span}", timeline.span)
      .replace("{before}", before).replace("{target}", fmt(nodes[index])).replace("{after}", after)
      .replace("{user_text}", userText).replace("{json_rule}", bootstrap.prompts.jsonRule);
    return { system: sys, user, target: nodes[index], index };
  }
  const numberClaim = /(?:[0-9]+|[零〇一二三四五六七八九十百千万亿]+)(?:余|多)?(?:座|艘|人|名|位|次|台|公里|分钟|小时)/g;
  const specificClaim = /(?:序列号|设备编号|协议编号|校验码)\s*[:：]?\s*[A-Z0-9-]{3,}/;
  function audit(archive) {
    return [archive.divergence, ...archive.downstream].map(event => {
      const warnings = [], nums = event.text.match(numberClaim) || [];
      if (nums.length) warnings.push({ code: "specific_quantity", message: `含精确数值表达（${nums.slice(0, 4).join("、")}），需要回到案卷与设备记录核对。` });
      if (specificClaim.test(event.text)) warnings.push({ code: "specific_identifier", message: "含具体设备编号或协议标识，需要与原始记录比对。" });
      return { ref: event.ref, year: event.year, title: event.title, tag: event.tag, warnings };
    });
  }
  function validateArchive(a, nodes, index) {
    const expected = nodes.slice(index + 1);
    if (!Array.isArray(a.downstream) || a.downstream.length !== expected.length) throw new Error("推演案卷的后续节点数量与时间线不一致。");
    a.downstream.forEach((e, i) => { if (e.year !== expected[i].year || e.ref !== expected[i].id || !["推测", "虚构"].includes(e.tag)) throw new Error("推演案卷的年份、节点或标记未通过校验。"); });
    if (!["推测", "虚构"].includes(a.divergence.tag)) throw new Error("改写点必须标记为推测或虚构。");
  }
  async function generate(nodeId, userText, prompts, target) {
    const base = ai.provider === "openai" ? "https://api.openai.com/v1" : "https://api.deepseek.com";
    const response = await fetch(`${base}/chat/completions`, { method: "POST", headers: {
      "Content-Type": "application/json", Authorization: `Bearer ${ai.apiKey}` }, body: JSON.stringify({
      model: ai.model, messages: [{ role: "system", content: prompts.system }, { role: "user", content: prompts.user }],
      temperature: 0.3, max_tokens: 1600, response_format: { type: "json_object" }
    }) });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.error?.message || `模型服务返回 HTTP ${response.status}`);
    let generated;
    try { generated = JSON.parse(body.choices[0].message.content); } catch { throw new Error("模型返回内容不是有效 JSON。"); }
    const divergence = { ...(generated.divergence || {}), id: `d_${nodeId}`, ref: nodeId, year: target.year, era: target.era,
      real_title: target.title, real_fact: target.fact, delta: generated.divergence?.delta || generated.divergence?.cost || "未提供代价说明",
      tag: generated.divergence?.tag || "推测" };
    const downstream = (generated.downstream || []).map((event, i) => ({ ...event, id: `d_${bootstrap.timeline.nodes[prompts.index + i + 1].id}`,
      ref: bootstrap.timeline.nodes[prompts.index + i + 1].id, year: bootstrap.timeline.nodes[prompts.index + i + 1].year,
      era: bootstrap.timeline.nodes[prompts.index + i + 1].era, real_title: bootstrap.timeline.nodes[prompts.index + i + 1].title,
      real_fact: bootstrap.timeline.nodes[prompts.index + i + 1].fact, tag: event.tag || "推测" }));
    return { timeline_id: bootstrap.timeline.id, node_id: nodeId, user_text: userText, target_year: target.year, target_title: target.title,
      world_title: generated.world_title || "未命名世界线", divergence, downstream, ending: generated.ending || "", notes: generated.notes || "",
      model: ai.model, seconds: null, usage: {}, prompt: { system: prompts.system, user: prompts.user }, generated: new Date().toISOString(), cached: false, enriched: [], calibration: null };
  }

  window.staticApi = async (path, options = {}) => {
    await init();
    const data = options.body ? JSON.parse(options.body) : {};
    if (path === "/api/bootstrap") return { case: Object.fromEntries(["id", "version", "title", "subtitle", "description"].map(k => [k, bootstrap.game[k]])),
      stats: bootstrap.game.stats, scene_count: bootstrap.game.scenes.length, scenes: bootstrap.game.scenes.map(publicScene),
      initial_state: bootstrap.game.initial_state, max_value: bootstrap.game.max_value, timeline: bootstrap.timeline, presets: bootstrap.presets,
      ai: { enabled: ai.enabled, model: ai.enabled ? ai.model : null } };
    if (path === "/api/decision/start") {
      const id = crypto.randomUUID().replaceAll("-", ""), s = { id, state: clone(bootstrap.game.initial_state), step: 0, history: [], finished: false };
      sessions.set(id, s); return { ...sessionPublic(s), scene: publicScene(bootstrap.game.scenes[0]) };
    }
    if (path === "/api/decision/choose") {
      const s = sessions.get(data.session_id); if (!s) throw new Error("会话不存在，请重新开始。");
      if (s.finished) throw new Error("本局已经结束，请重新开始。");
      const scene = bootstrap.game.scenes[s.step], option = scene.options.find(o => o.key === data.option);
      if (!option) throw new Error("选项必须是当前一幕的 A、B 或 C。");
      const before = clone(s.state); for (const [stat, delta] of Object.entries(option.delta)) s.state[stat] = clamp(s.state[stat] + delta, bootstrap.game.max_value);
      s.history.push({ scene_id: scene.id, year: scene.year, title: scene.title, option: option.key, label: option.label,
        hypothesis: option.hypothesis, delta: clone(option.delta), before, after: clone(s.state), source: scene.source });
      s.step++; s.finished = s.step === bootstrap.game.scenes.length;
      const result = { ...sessionPublic(s) };
      if (s.finished) result.result = await finish(s); else result.scene = publicScene(bootstrap.game.scenes[s.step]);
      return result;
    }
    if (path === "/api/ai/config") {
      if (data.enabled) {
        if (typeof data.api_key !== "string" || !data.api_key.trim()) throw new Error("请输入 API 密钥。");
        ai = { enabled: true, apiKey: data.api_key.trim(), provider: data.provider || data.model || "deepseek",
          model: data.model && !["deepseek", "openai"].includes(data.model) ? data.model : (data.provider === "openai" || data.model === "openai" ? "gpt-4o-mini" : "deepseek-chat") };
      } else ai = { enabled: false, provider: "deepseek", model: "deepseek-chat", apiKey: "" };
      return { ok: true, ai: { mode: "browser-direct", enabled: ai.enabled, model: ai.enabled ? ai.model : null } };
    }
    if (path === "/api/ai/test") {
      if (!ai.enabled) throw new Error("请先连接叙事服务。");
      const endpoint = ai.provider === "openai" ? "https://api.openai.com/v1" : "https://api.deepseek.com";
      const r = await fetch(`${endpoint}/chat/completions`, { method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${ai.apiKey}` },
        body: JSON.stringify({ model: ai.model, messages: [{ role: "user", content: "Reply with OK only." }], max_tokens: 4, temperature: 0 }) });
      if (!r.ok) { const d = await r.json().catch(() => ({})); throw new Error(d.error?.message || `模型服务返回 HTTP ${r.status}`); }
      return { ok: true, ai: { enabled: true, model: ai.model } };
    }
    if (path === "/api/timeline/replay") {
      const nodeId = String(data.node_id || ""), userText = String(data.user_text || "").trim();
      if (!userText) throw new Error("改写内容不能为空。");
      const prompts = promptFor(nodeId, userText), target = prompts.target;
      let archive;
      for (const [id, candidate] of archives) {
        if (candidate.node_id === nodeId && candidate.user_text === userText && candidate.prompt.system === prompts.system && candidate.prompt.user === prompts.user) {
          archive = clone(candidate); archive.archive_id = id; archive.cached = true; break;
        }
      }
      if (!archive) {
        if (!ai.enabled) throw new Error("这条改写还没有对应的预置案卷。连接叙事终端后，可以继续生成。");
        archive = await generate(nodeId, userText, prompts, target);
      }
      validateArchive(archive, bootstrap.timeline.nodes, prompts.index);
      archive.audit = audit(archive);
      archive.replay_fingerprint = await sha256(JSON.stringify([archive.timeline_id, nodeId, userText, prompts.system, prompts.user]));
      archive.provenance_note = archive.model === "offline-authored-demo"
        ? "这是项目内预置的离线演示文本，不是运行时模型生成，也不是现实世界事实。风险标记仅提示人工核对。"
        : "这是原创虚构设定中的模型推演档案，不是现实世界事实。风险标记仅提示人工核对，不能自动证明推演成立。";
      return archive;
    }
    throw new Error("静态版不支持该接口。");
  };
})();
