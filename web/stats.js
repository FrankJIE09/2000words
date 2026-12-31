const $ = (sel) => document.querySelector(sel);

const PAGE_LABELS = {
  listen: "听读",
  cards: "翻卡",
  review: "复习",
  words: "单词表",
  notebook: "生词本",
  roots: "词根",
};

let allDays = [];
let dayMap = new Map();

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
  ));
}

function localDate(ms) {
  const d = new Date(ms);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function dateFromStr(dateStr) {
  const [y, m, d] = String(dateStr).split("-").map(Number);
  return new Date(y || 1970, (m || 1) - 1, d || 1);
}

function addDays(dateStr, delta) {
  const d = dateFromStr(dateStr);
  d.setDate(d.getDate() + delta);
  return localDate(d.getTime());
}

function fmtDuration(sec) {
  const n = Math.max(0, Number(sec) || 0);
  if (n <= 0) return "0 分钟";
  if (n < 60) return `${Math.max(1, Math.round(n))} 秒`;
  const minutes = Math.round(n / 60);
  if (minutes < 60) return `${minutes} 分钟`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `${h} 小时 ${m} 分钟` : `${h} 小时`;
}

function fmtClock(ms) {
  const d = new Date(Number(ms) || 0);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

function dayLabel(dateStr) {
  const today = localDate(Date.now());
  if (dateStr === today) return "今天";
  if (dateStr === addDays(today, -1)) return "昨天";
  const d = dateFromStr(dateStr);
  return `${d.getMonth() + 1}/${d.getDate()}`;
}

function aggregate(doc) {
  const rawSessions = Array.isArray(doc?.sessions) ? doc.sessions : [];
  const sessions = rawSessions
    .filter((s) => (Number(s.durationSec) || 0) >= 1 || Object.keys(s.words || {}).length > 0)
    .slice()
    .sort((a, b) => (Number(a.startedAt) || 0) - (Number(b.startedAt) || 0));
  const words = new Map();
  let durationSec = 0;
  const pages = {};
  for (const s of sessions) {
    durationSec += Number(s.durationSec) || 0;
    for (const [page, entry] of Object.entries(s.pages || {})) {
      pages[page] = (pages[page] || 0) + (Number(entry?.sec) || 0);
    }
    for (const [key, word] of Object.entries(s.words || {})) {
      if (!words.has(key)) words.set(key, word);
    }
  }
  return { date: doc?.date || "", sessions, durationSec, words: [...words.values()], pages };
}

function unitLabel(word) {
  if (!word) return "";
  if (word.series === "roots") return "词根";
  const series = word.series === "4000" ? "4000" : "2000";
  const book = Number(word.book) ? `Book ${word.book}` : "";
  const unit = Number(word.unit) ? `Unit ${word.unit}` : "";
  return [series, book, unit].filter(Boolean).join(" · ");
}

function sessionPagesText(session) {
  const rows = Object.entries(session.pages || {})
    .map(([page, entry]) => [page, Number(entry?.sec) || 0])
    .filter(([, sec]) => sec > 0)
    .sort((a, b) => b[1] - a[1]);
  if (!rows.length) return "";
  return rows.map(([page, sec]) => `${PAGE_LABELS[page] || page} ${fmtDuration(sec)}`).join(" · ");
}

function sessionWordsMeta(session) {
  const words = Object.values(session.words || {}).sort((a, b) => (Number(a.at) || 0) - (Number(b.at) || 0));
  const units = [];
  const seen = new Set();
  for (const word of words) {
    const label = unitLabel(word);
    if (!label || seen.has(label)) continue;
    seen.add(label);
    units.push(label);
  }
  return { words, first: words[0] || null, last: words[words.length - 1] || null, units };
}

function latestLocation(sessions) {
  let best = null;
  for (const session of sessions) {
    for (const loc of Object.values(session.locations || {})) {
      if (!best || (Number(loc.at) || 0) > (Number(best.at) || 0)) best = loc;
    }
  }
  return best;
}

function renderToday() {
  const root = $("#statsToday");
  if (!root) return;
  const today = localDate(Date.now());
  const stats = aggregate(dayMap.get(today));
  if (!stats.sessions.length) {
    root.innerHTML = `<p class="study-panel-title">今天</p>
      <p class="study-empty">今天还没有学习记录。打开听读、翻卡、复习、单词表或词根页面后会自动计时。</p>`;
    return;
  }
  const firstStart = fmtClock(stats.sessions[0].startedAt);
  const lastSession = stats.sessions[stats.sessions.length - 1];
  const lastEndMs = Number(lastSession.lastActiveAt) || (Number(lastSession.startedAt) || 0) + (Number(lastSession.durationSec) || 0) * 1000;
  const loc = latestLocation(stats.sessions);
  const locText = loc
    ? `${PAGE_LABELS[loc.page] || loc.page || "学习"}${loc.word ? ` · ${loc.word}` : ""}${Number(loc.index) && Number(loc.total) ? `（${loc.index}/${loc.total}）` : ""}`
    : "";
  const unitChips = [...new Set(stats.words.map(unitLabel).filter(Boolean))];
  root.innerHTML = `
    <p class="study-panel-title">今天</p>
    <div class="study-today-grid">
      <article class="study-stat">
        <p>学习时长</p>
        <strong>${escapeHtml(fmtDuration(stats.durationSec))}</strong>
      </article>
      <article class="study-stat">
        <p>看了几个词</p>
        <strong>${stats.words.length}<small> 个</small></strong>
      </article>
      <article class="study-stat">
        <p>学习段数</p>
        <strong>${stats.sessions.length}<small> 段</small></strong>
      </article>
    </div>
    <p class="study-today-note">今天从 ${escapeHtml(firstStart)} 学到 ${escapeHtml(fmtClock(lastEndMs))}，共 ${stats.sessions.length} 段。</p>
    ${locText ? `<p class="study-today-loc">最近位置：<span>${escapeHtml(locText)}</span></p>` : ""}
    ${unitChips.length ? `<div class="study-chip-row">${unitChips.map((u) => `<span class="study-chip">${escapeHtml(u)}</span>`).join("")}</div>` : ""}
  `;
}

function renderWeek() {
  const root = $("#statsWeek");
  if (!root) return;
  const today = localDate(Date.now());
  const rows = [];
  for (let i = 6; i >= 0; i--) {
    const date = addDays(today, -i);
    const stats = aggregate(dayMap.get(date));
    rows.push({ date, durationSec: stats.durationSec, words: stats.words.length });
  }
  const maxSec = Math.max(1, ...rows.map((row) => row.durationSec));
  root.innerHTML = rows.map((row) => {
    const pct = row.durationSec > 0 ? Math.max(4, Math.round((row.durationSec / maxSec) * 100)) : 0;
    return `<button type="button" class="study-week-row${row.date === today ? " is-today" : ""}" data-date="${escapeHtml(row.date)}">
      <span class="study-week-day">${escapeHtml(dayLabel(row.date))}</span>
      <span class="study-week-bar"><i style="width:${pct}%"></i></span>
      <span class="study-week-val">${escapeHtml(row.durationSec > 0 ? fmtDuration(row.durationSec) : "—")}</span>
      <span class="study-week-words">${row.words ? `${row.words} 词` : ""}</span>
    </button>`;
  }).join("");
  root.querySelectorAll(".study-week-row").forEach((btn) => {
    btn.addEventListener("click", () => {
      const input = $("#statsDate");
      if (input) input.value = btn.dataset.date || today;
      renderDetail(btn.dataset.date || today);
    });
  });
}

function renderDetail(date) {
  const root = $("#statsDetail");
  if (!root) return;
  const stats = aggregate(dayMap.get(date));
  if (!stats.sessions.length) {
    root.innerHTML = `<p class="study-empty">${escapeHtml(dayLabel(date))}（${escapeHtml(date)}）没有学习记录。</p>`;
    return;
  }
  const pageText = Object.entries(stats.pages)
    .map(([page, sec]) => [page, Number(sec) || 0])
    .filter(([, sec]) => sec > 0)
    .sort((a, b) => b[1] - a[1])
    .map(([page, sec]) => `<span class="study-chip">${escapeHtml(PAGE_LABELS[page] || page)} ${escapeHtml(fmtDuration(sec))}</span>`)
    .join("");
  const sessionHtml = stats.sessions.map((session) => {
    const startMs = Number(session.startedAt) || 0;
    const endMs = Number(session.lastActiveAt) || startMs + (Number(session.durationSec) || 0) * 1000;
    const meta = sessionWordsMeta(session);
    const pages = sessionPagesText(session);
    const pathHtml = meta.first && meta.last
      ? meta.first.word !== meta.last.word
        ? `从 <b>${escapeHtml(meta.first.word)}</b> 到 <b>${escapeHtml(meta.last.word)}</b>`
        : `停在 <b>${escapeHtml(meta.first.word)}</b>`
      : "";
    const wordSample = meta.words.slice(0, 40).map((word) => `<span class="study-word">${escapeHtml(word.word)}</span>`).join("");
    const more = meta.words.length > 40 ? `<span class="study-word study-word-more">+${meta.words.length - 40}</span>` : "";
    return `<article class="study-session">
      <header class="study-session-head">
        <strong>${escapeHtml(fmtClock(startMs))}–${escapeHtml(fmtClock(endMs))}</strong>
        <span>${escapeHtml(fmtDuration(session.durationSec))} · ${meta.words.length} 词</span>
      </header>
      ${pages ? `<p class="study-session-pages">${escapeHtml(pages)}</p>` : ""}
      ${meta.units.length ? `<div class="study-chip-row">${meta.units.map((u) => `<span class="study-chip">${escapeHtml(u)}</span>`).join("")}</div>` : ""}
      ${pathHtml ? `<p class="study-session-path">${pathHtml}</p>` : ""}
      ${meta.words.length ? `<div class="study-word-row">${wordSample}${more}</div>` : ""}
    </article>`;
  }).join("");
  root.innerHTML = `
    <p class="study-detail-summary">${escapeHtml(dayLabel(date))}（${escapeHtml(date)}）共 ${escapeHtml(fmtDuration(stats.durationSec))} · ${stats.words.length} 词 · ${stats.sessions.length} 段</p>
    ${pageText ? `<div class="study-chip-row">${pageText}</div>` : ""}
    <div class="study-session-list">${sessionHtml}</div>
  `;
}

function fallbackLocalDays() {
  try {
    const session = JSON.parse(localStorage.getItem("core2000_study_session_v1") || "null");
    if (
      session &&
      typeof session === "object" &&
      session.id &&
      /^\d{4}-\d{2}-\d{2}$/.test(String(session.date || ""))
    ) {
      return [{ date: session.date, sessions: [session] }];
    }
  } catch {
    // Ignore malformed local session.
  }
  return [];
}

async function loadDays() {
  try {
    const r = await fetch("/api/study?limit=60", { cache: "no-store" });
    if (r.ok) {
      const data = await r.json();
      if (Array.isArray(data.days)) return data.days;
    }
  } catch {
    // Static fallback below.
  }
  return fallbackLocalDays();
}

async function refresh() {
  allDays = await loadDays();
  dayMap = new Map(allDays.map((doc) => [doc.date, doc]));
  const input = $("#statsDate");
  const today = localDate(Date.now());
  if (input) {
    if (!input.value) input.value = today;
    input.max = today;
  }
  renderToday();
  renderWeek();
  const selected = input?.value || today;
  renderDetail(selected);
}

function bind() {
  $("#statsRefresh")?.addEventListener("click", () => {
    refresh();
  });
  $("#statsDate")?.addEventListener("change", (e) => {
    const value = e.target.value || localDate(Date.now());
    renderDetail(value);
  });
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState !== "hidden") refresh();
  });
  window.setInterval(() => {
    if (document.visibilityState !== "hidden") refresh();
  }, 30000);
}

bind();
refresh();
