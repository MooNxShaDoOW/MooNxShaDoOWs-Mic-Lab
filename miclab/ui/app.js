// MooNxShaDoOW's Mic Lab - the window. Talks to the app on this PC only.
"use strict";
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
let S = null;          // last full state
let LANG = "en";

// ------------------------------------------------------------------ words (English + Saudi Arabic)
const AR = {
  "Mic Lab": "مختبر المايك",
  "One-time step: the virtual mic": "خطوة وحدة بس: المايك الافتراضي",
  "cable_why": "ديسكورد و OBS والألعاب يسمعون مختبر المايك عن طريق مايك افتراضي مجاني اسمه VB-CABLE. ثبّته مرة وحدة:",
  "cable_1": "اضغط <b>نزّل VB-CABLE</b> ونزّل الملف من موقعه الرسمي.",
  "cable_2": "فك الضغط، كلك يمين على <b>VBCABLE_Setup_x64</b> ← تشغيل كمسؤول ← Install Driver.",
  "cable_3": "أعد تشغيل الجهاز، وبعدها افتح مختبر المايك مرة ثانية.",
  "Get VB-CABLE": "نزّل VB-CABLE",
  "Check again": "شيّك مرة ثانية",
  "No microphone found": "ما نقدر نسمع المايك",
  "upd_title": "فيه تحديث جديد",
  "upd_get": "وش الجديد",
  "upd_later": "بعدين",
  "updates_on": "علّمني إذا نزل تحديث (يشيّك على GitHub مرة باليوم)",
  "bt_title": "مايك سماعة بلوتوث",
  "bt_txt": "لما يكون مايك سماعة البلوتوث شغّال، ويندوز يحوّل السماعة لوضع المكالمات، فيصير صوتها مثل الراديو القديم في كل البرامج. إذا عندك مايك ثاني (USB، سلك السماعة، الكاميرا)، اختاره من <b>مايكك</b> تحت.",
  "nomic_txt": "وصّل مايك، وتأكد إن ويندوز يسمح للبرامج تستخدمه: الإعدادات ← الخصوصية والأمان ← الميكروفون ← فعّل <b>السماح لتطبيقات سطح المكتب بالوصول للميكروفون</b>. وبعدها اضغط شيّك مرة ثانية.",
  "Your mic": "مايكك",
  "Others hear": "اللي يسمعونه",
  "Voice": "صوت",
  "Mute": "كتم",
  "Unmute": "فك الكتم",
  "Voice cleaner": "منظّف الصوت",
  "clean_sub": "يشيل صوت الكيبورد والمراوح والمكيف والشارع والغرفة - ويخلي صوتك.",
  "Light": "خفيف",
  "Strong": "قوي",
  "Voice tone": "نبرة الصوت",
  "Reset": "رجّعها",
  "Bass": "باس",
  "Clarity": "وضوح",
  "Air": "صفاء",
  "low_cut": "شيل الهدير (تحت 80 هرتز - خبطات المكتب والسيارات)",
  "Pitch": "طبقة الصوت",
  "Normal": "طبيعي",
  "Deeper": "أعمق",
  "Higher": "أحدّ",
  "pitch_sub": "يحافظ على طابع صوتك - الأعمق يطلع كأنه صوت أعمق، مو شريط بطيء.",
  "Level": "المستوى",
  "auto_level": "توازن تلقائي - نفس العلو سواء همست أو صرخت",
  "silence": "صمت تام بين الكلام - ما يطلع أي صوت وانت ساكت",
  "Mic boost": "تقوية المايك",
  "Volume": "الصوت",
  "Hear yourself": "اسمع نفسك",
  "mon_sub": "اسمع المايك بعد التنظيف مباشرة. استخدم سماعات - السماعات الخارجية ترجّع صدى للمايك.",
  "Setup": "الإعداد",
  "Microphone": "المايك",
  "howto": "في ديسكورد أو OBS أو لعبتك، اختر <b>CABLE Output</b> كمايك.",
  "howto_vm": "يمر الصوت عبر فويس ميتر: في ديسكورد أو OBS اختر <b>Voicemeeter Out B1</b> كمايك (وفعّل B1 على خانة Voicemeeter Input).",
  "autostart": "شغّله مع ويندوز (في شريط المهام جنب الساعة)",
  "Windows sound settings": "إعدادات الصوت في ويندوز",
  "Quit": "اقفل",
  "Live": "شغّال", "Muted": "مكتوم", "Setup needed": "يحتاج إعداد", "Not running": "متوقف",
  "Too quiet - raise Mic boost": "واطي - ارفع تقوية المايك",
  "Too loud - lower Mic boost": "عالي - نزّل تقوية المايك",
  "Clipping! Lower Mic boost": "يتقطّع! نزّل تقوية المايك",
  "Good level": "مستوى ممتاز",
  "removed": "انشال {0} ديسيبل من الضجة",
  "cpu": "المعالج {0}٪",
  "Default speakers / headphones": "السماعات الافتراضية",
  "Windows default mic": "مايك ويندوز الافتراضي",
  "natural": "طبيعي", "warm": "دافي", "clear": "واضح", "radio": "راديو", "podcast": "بودكاست", "phone": "تلفون",
  "studio": "ستوديو", "broadcast": "إذاعة",
  "Studio sound": "صوت ستوديو",
  "studio_sub": "ضغطة وحدة: سلسلة صوت احترافية - نظيف، دافي، واضح، متوازن",
  "On": "شغّال",
  "Mic quality": "جودة المايك",
  "Gate": "بوابة", "Compressor": "ضاغط", "De-esser": "مخفف السين", "Warmth": "دفا",
  "gate open": "البوابة مفتوحة", "gate closed": "البوابة مسكّرة",
  "comp": "ضغط {0} ديسيبل", "deess": "السين {0} ديسيبل",
  "q_sub": "البوابة تسكّر المايك بين الكلام · الضاغط يوازن كل جملة · مخفف السين ينعّم حرف السين الحاد · الدفا يضيف غنى مثل الشريط.",
  "Accent": "لون التطبيق",
  "tip": "دبل كلك على أي شريط يرجّعه · Ctrl+M يكتم",
};
const EN = { "removed": "{0} dB of noise removed", "cpu": "CPU {0}%", natural: "Natural", warm: "Warm", clear: "Clear",
  radio: "Radio", podcast: "Podcast", phone: "Phone", studio: "Studio", broadcast: "Broadcast",
  comp: "comp {0} dB", deess: "s {0} dB" };
function T(k, ...a) {
  let s = LANG === "ar" ? (AR[k] ?? EN[k] ?? k) : (EN[k] ?? k);
  a.forEach((v, i) => { s = s.replace("{" + i + "}", v); });
  return s;
}
function translate() {
  document.documentElement.lang = LANG;
  document.documentElement.dir = LANG === "ar" ? "rtl" : "ltr";
  $$("[data-t]").forEach(el => {
    if (!el.dataset.en) el.dataset.en = el.innerHTML;
    el.innerHTML = LANG === "ar" && AR[el.dataset.t] ? AR[el.dataset.t] : el.dataset.en;
  });
  $("#lang").textContent = LANG === "ar" ? "EN" : "ع";
  $("#tb-lang").textContent = LANG === "ar" ? "EN" : "ع";
  if (S) draw(S);
}

// ------------------------------------------------------------------ talking to the app
async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json", "X-Mic-Lab": "1" }, body: JSON.stringify(body) });
  return r.json();
}
let pending = {}, timer = null;
function set(k, v) {
  pending[k] = v;
  clearTimeout(timer);
  timer = setTimeout(async () => { const p = pending; pending = {}; S = await api("/api/set", p); draw(S); }, 120);
}

// ------------------------------------------------------------------ drawing
const SLIDERS = {
  strength: v => Math.round(v * 100) + "%",
  bass: v => (v > 0 ? "+" : "") + v + " dB", clarity: v => (v > 0 ? "+" : "") + v + " dB", air: v => (v > 0 ? "+" : "") + v + " dB",
  pitch: v => (v > 0 ? "+" : "") + v + (LANG === "ar" ? "" : " st"),
  input_gain: v => (v > 0 ? "+" : "") + v + " dB", output_gain: v => (v > 0 ? "+" : "") + v + " dB",
  monitor_volume: v => Math.round(v * 100) + "%",
  gate: v => Math.round(v * 100) + "%", compressor: v => Math.round(v * 100) + "%",
  deess: v => Math.round(v * 100) + "%", warmth: v => Math.round(v * 100) + "%",
};
const ACCENT_COLORS = { default: ["#8b5cf6", "#22d3ee"], sunset: ["#f97316", "#ec4899"], lime: ["#84cc16", "#22d3ee"],
  ice: ["#60a5fa", "#a78bfa"], gold: ["#f59e0b", "#fde68a"] };
function fillRange(el) {
  const v = (el.value - el.min) / (el.max - el.min) * 100;
  el.style.setProperty("--v", v + "%");
}
function studioOn(st) {
  return Object.entries(st.studio).every(([k, v]) => typeof v === "number" ? Math.abs(st.settings[k] - v) < 0.011 : st.settings[k] === v);
}
function fill(sel, items, current, defLabel) {
  const el = $(sel);
  const opts = [`<option value="">${defLabel}</option>`].concat(items.map(n => `<option>${n.replace(/</g, "&lt;")}</option>`));
  const html = opts.join("");
  if (el.dataset.h !== html) { el.innerHTML = html; el.dataset.h = html; }
  el.value = items.includes(current) ? current : "";
}
function draw(st) {
  const s = st.settings;
  for (const k of Object.keys(SLIDERS)) {
    const el = $("#" + k);
    if (document.activeElement !== el) el.value = s[k];
    $("#o_" + k).textContent = SLIDERS[k](+el.value);
    fillRange(el);
  }
  for (const k of ["clean_on", "low_cut", "auto_level", "monitor", "silence"]) $("#" + k).checked = !!s[k];
  $("#autostart").checked = !!st.autostart;
  document.body.dataset.accent = s.accent || "default";
  $("#accents").innerHTML = st.accents.map(a => `<button class="${(s.accent || "default") === a ? "on" : ""}" data-accent="${a}" title="${a}"
    style="background:linear-gradient(135deg,${ACCENT_COLORS[a][0]},${ACCENT_COLORS[a][1]})"></button>`).join("");
  $$("#accents [data-accent]").forEach(b => b.onclick = () => { document.body.dataset.accent = b.dataset.accent; set("accent", b.dataset.accent); });
  $("#studio").classList.toggle("on", studioOn(st));
  $("#tones").innerHTML = st.tones.map(t => `<button class="chip ${s.tone === t ? "on" : ""}" data-tone="${t}">${T(t)}</button>`).join("");
  $$("[data-tone]").forEach(b => b.onclick = () => set("tone", b.dataset.tone));
  fill("#mic", st.mics, s.mic, T("Windows default mic"));
  fill("#monitor_device", st.outputs, s.monitor_device, T("Default speakers / headphones"));
  $("#cable").classList.toggle("hidden", !!st.cable_found);
  const micErr = st.status.error === "no_mic" || String(st.status.error).startsWith("mic_failed");
  $("#nomic").classList.toggle("hidden", !micErr);
  $("#btmic").classList.toggle("hidden", !(st.status.running && st.status.handsfree));
  const up = st.update || {};
  $("#upd").classList.toggle("hidden", !up.available);
  txt($("#upd_v"), up.available ? "v" + up.version : "");
  $("#updates_on").checked = up.on !== false;
  $("#howto").classList.toggle("hidden", !st.cable_found);
  $("#howto").innerHTML = st.cable_kind === "voicemeeter"
    ? (LANG === "ar" ? AR.howto_vm : "Going through Voicemeeter: in Discord or OBS choose <b>Voicemeeter Out B1</b> as the mic (and turn on B1 on the Voicemeeter Input strip).")
    : (LANG === "ar" ? AR.howto : "In Discord, OBS or your game, choose <b>CABLE Output</b> as the microphone.");
  liveState(st.status, s.mute, st.cable_found);
}
function liveState(status, mute, cable) {
  const p = $("#live");
  let cls = "on", txt = "Live";
  if (!status.running) { cls = "need"; txt = "Not running"; }
  else if (!cable) { cls = "need"; txt = "Setup needed"; }
  if (mute) { cls = "mute"; txt = "Muted"; }
  if (p.dataset.k !== cls + txt + LANG) {                          // only when it changes (was every 60 ms)
    p.dataset.k = cls + txt + LANG;
    p.className = "pill " + cls;
    p.innerHTML = "<i></i><b></b>";
    p.querySelector("b").textContent = T(txt);
  }
  // the title bar chip: Live · your mic
  const chip = $("#tb-live");
  if (chip.className !== "tb-chip " + cls) chip.className = "tb-chip " + cls;
  const mic = status.input ? status.input.replace(/^Microphone \((.*)\)$/, "$1") : "";
  txt_($("#tb-live-t"), T(txt) + (cls === "on" && mic ? " · " + mic : ""));
  const m = $("#mute");
  m.classList.toggle("on", !!mute);
  txt_(m, T(mute ? "Unmute" : "Mute"));
}

// meters: -60 dB .. 0 dB -> 0..100 %
const pct = d => Math.max(0, Math.min(100, (d + 60) / 60 * 100));
const hold = { in: -90, out: -90 }, holdT = { in: 0, out: 0 };
let voiceRms = -90, clipSeen = 0;
// 22 Dec ("can we optimize it"): the meters only touch the page when something visibly changed, never ask the page
// for its layout, and stop completely while the window is minimised or hidden behind others
const shown = {};
function txt_(el, val) { txt(el, val); }
function txt(el, val) { val = String(val); if (el.textContent !== val) el.textContent = val; }
function put(el, key, prop, val) {
  if (shown[key] === val) return;
  shown[key] = val;
  if (prop === "text") el.textContent = val; else el.style.setProperty(prop, val);
}
let barW = 0;
function meter(which, rms, peak) {
  const bar = $("#m_" + which), pk = $("#p_" + which);
  if (!barW) barW = bar.parentElement.clientWidth;
  put(bar, "w" + which, "--w", barW + "px");
  put(bar, "b" + which, "width", (Math.round(pct(rms + 6) * 2) / 2) + "%");   // rms + 6 dB reads like a peak-ish VU
  const now = performance.now();
  if (peak > hold[which] || now - holdT[which] > 1200) { hold[which] = peak; holdT[which] = now; }
  const rtl = document.documentElement.dir === "rtl";
  if (shown["dir" + which] !== rtl) { shown["dir" + which] = rtl; pk.style[rtl ? "left" : "right"] = ""; delete shown["p" + which + rtl]; }
  put(pk, "p" + which + rtl, rtl ? "right" : "left", (Math.round(pct(hold[which]) * 2) / 2) + "%");
  put($("#v_" + which), "v" + which, "text", rms < -85 ? "-∞" : Math.round(rms) + " dB");
}
window.addEventListener("resize", () => { barW = 0; });
async function tick() {
  if (document.hidden) { setTimeout(tick, 500); return; }          // minimised / hidden: no meters, nearly no work
  try {
    const m = await api("/api/meter");
    const st = m.stats;
    meter("in", st.in_rms, st.in_peak);
    meter("out", st.out_rms, st.out_peak);
    $("#voice").classList.toggle("on", !!st.voice);
    if (st.voice) voiceRms = voiceRms < -85 ? st.in_rms : voiceRms * 0.9 + st.in_rms * 0.1;
    const h = $("#hint");
    if (st.clips > clipSeen) { clipSeen = st.clips; h.className = "hint bad"; txt(h, T("Clipping! Lower Mic boost")); h.dataset.t0 = performance.now(); }
    else if (!h.dataset.t0 || performance.now() - h.dataset.t0 > 2500) {
      if (voiceRms < -85) { txt(h, ""); }
      else if (voiceRms < -42) { h.className = "hint warn"; txt(h, T("Too quiet - raise Mic boost")); }
      else if (st.in_peak > -2) { h.className = "hint warn"; txt(h, T("Too loud - lower Mic boost")); }
      else { h.className = "hint good"; txt(h, T("Good level")); }
    }
    txt($("#removed"), st.removed > 0.5 ? T("removed", st.removed.toFixed(0)) : "");
    if (S) {
      const g = $("#a_gate");
      txt(g, S.settings.gate > 0.001 ? T(st.gate_open ? "gate open" : "gate closed") : "");
      g.classList.toggle("hot", S.settings.gate > 0.001 && !st.gate_open);
      const c = $("#a_comp");
      txt(c, S.settings.compressor > 0.001 ? T("comp", st.comp_db > 0.05 ? (-st.comp_db).toFixed(1) : "0.0") : "");
      c.classList.toggle("hot", st.comp_db > 1);
      const d = $("#a_deess");
      txt(d, S.settings.deess > 0.001 ? T("deess", st.deess_db > 0.05 ? "-" + Math.abs(st.deess_db).toFixed(1) : "0.0") : "");
      d.classList.toggle("hot", st.deess_db > 1);
    }
    txt($("#foot"), `v${S ? S.version : ""} · ${T("cpu", m.status.cpu)}`);
    if (S) liveState(m.status, m.mute, S.cable_found);
  } catch (e) {
    $("#live").className = "pill need"; txt($("#live"), T("Not running")); delete $("#live").dataset.k;
    $("#tb-live").className = "tb-chip need"; $("#tb-live-t").textContent = T("Not running");
  }
  setTimeout(tick, 60);
}

// ------------------------------------------------------------------ wiring
function wire() {
  for (const k of Object.keys(SLIDERS)) {
    const el = $("#" + k);
    el.addEventListener("input", e => {
      $("#o_" + k).textContent = SLIDERS[k](+e.target.value);
      fillRange(el);
      set(k, +e.target.value);
    });
    el.addEventListener("dblclick", () => {             // double-click = back to the default
      if (!S) return;
      el.value = S.defaults[k];
      el.dispatchEvent(new Event("input"));
    });
  }
  $("#studio").onclick = () => { if (S) for (const [k, v] of Object.entries(S.studio)) set(k, v); };
  $("#q_reset").onclick = () => { if (S) for (const k of ["gate", "silence", "compressor", "deess", "warmth"]) set(k, S.defaults[k]); };
  for (const k of ["clean_on", "low_cut", "auto_level", "monitor", "silence"]) $("#" + k).onchange = e => set(k, e.target.checked);
  $("#mic").onchange = e => set("mic", e.target.value);
  $("#monitor_device").onchange = e => set("monitor_device", e.target.value);
  $("#mute").onclick = () => set("mute", !(S && S.settings.mute));
  $("#tone_reset").onclick = () => { set("tone", "natural"); set("bass", 0); set("clarity", 0); set("air", 0); set("low_cut", true); };
  $("#pitch_reset").onclick = () => set("pitch", 0);
  $("#autostart").onchange = async e => { S = await api("/api/autostart", { on: e.target.checked }); draw(S); };
  $("#getcable").onclick = () => api("/api/get_cable", {});
  $$("#rescan, .rescan2").forEach(b => b.onclick = async () => { b.disabled = true; S = await api("/api/rescan", {}); draw(S); b.disabled = false; });
  $("#soundset").onclick = () => api("/api/open_sound_settings", {});
  $("#upd_get").onclick = async () => { S = await api("/api/update", { open: true }); draw(S); };
  $("#upd_later").onclick = async () => { S = await api("/api/update", { later: true }); draw(S); };
  $("#updates_on").onchange = async e => { S = await api("/api/update", { on: e.target.checked }); draw(S); };
  $("#quit").onclick = async () => { await api("/api/quit", {}); if (HOST) host("exit"); else window.close(); };
  $("#lang").onclick = () => { LANG = LANG === "ar" ? "en" : "ar"; set("lang", LANG); translate(); };
  $("#tb-lang").onclick = () => $("#lang").click();
  nativeWindow();
  document.addEventListener("keydown", e => { if (e.ctrlKey && e.key.toLowerCase() === "m") { e.preventDefault(); $("#mute").click(); } });
}

// ------------------------------------------------------------------ inside MicLab.exe: its own title bar
const HOST = window.chrome && window.chrome.webview;
const host = m => { try { HOST && HOST.postMessage(m); } catch (e) {} };
function nativeWindow() {
  if (!HOST) return;
  document.body.classList.add("native");
  HOST.addEventListener("message", e => {
    const d = String(e.data || "");
    if (!d.startsWith("state:")) return;
    const [pin, act] = d.slice(6).split(",").map(Number);
    document.body.classList.toggle("inactive", !act);
    $("#tb-pin").classList.toggle("on", !!pin);
    $("#tb-pin").title = pin ? "Stop keeping on top" : "Keep on top";
  });
  $("#tb-min").onclick = () => host("min");
  $("#tb-close").onclick = () => host("close");
  $("#tb-pin").onclick = () => host("pin");
  // dragging, where the WebView2 runtime can't do it from the CSS app-region itself
  $("#tbar").addEventListener("mousedown", e => { if (e.button === 0 && !e.target.closest("button") && e.detail === 1) host("drag"); });
  host("hello");
}

(async function start() {
  wire();
  S = await api("/api/state");
  LANG = S.settings.lang === "ar" ? "ar" : "en";
  translate();
  draw(S);
  tick();
  setInterval(async () => { try { S = await api("/api/state"); draw(S); } catch (e) {} }, 4000);
})();
