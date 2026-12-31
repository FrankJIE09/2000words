// Compact "today" summary shown on the listening home page.

const $ = (sel) => document.querySelector(sel);

function localDate(ms) {
  const d = new Date(ms);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function fmtDuration(sec) {
  const n = Math.max(0, Number(sec) || 0);
  if (n < 60) return n > 0 ? `${Math.max(1, Math.round(n))} 秒` : "0 分钟";
  const minutes = Math.round(n / 60);
  if (minutes < 60) return `${minutes} 分钟`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `${h} 小时 ${m} 分钟` : `${h} 小时`;
}

function summarize(doc) {
  const sessions = (doc?.sessions || []).filter(
    (s) => (Number(s.durationSec) || 0) >= 1 || Object.keys(s.words || {}).length > 0
  );
  const words = new Set();
  let durationSec = 0;
  for (const s of sessions) {
    durationSec += Number(s.durationSec) || 0;
    for (const key of Object.keys(s.words || {})) words.add(key);
  }
  return { durationSec, words: words.size, sessions: sessions.length };
}

function paint(summary, error) {
  const root = $("#todaySummary");
  if (!root) return;
  if (error) {
    root.innerHTML = `<a class="today-card" href="./stats.html"><span class="today-card-kicker">今日学习</span><strong class="today-card-main">学习记录</strong><span class="today-card-sub">查看今天学了多久、看了哪些词 →</span></a>`;
    return;
  }
  const main = summary.durationSec > 0
    ? `已学 ${fmtDuration(summary.durationSec)}`
    : summary.words > 0
      ? `看了 ${summary.words} 个词`
      : "今天还没开始";
  const sub = summary.durationSec > 0 || summary.words > 0
    ? `${summary.words} 词${summary.sessions ? ` · ${summary.sessions} 段` : ""} · 查看记录 →`
    : "打开听读、翻卡或复习开始计时 →";
  root.innerHTML = `<a class="today-card" href="./stats.html">
    <span class="today-card-kicker">今日学习</span>
    <strong class="today-card-main">${main}</strong>
    <span class="today-card-sub">${sub}</span>
  </a>`;
}

async function refresh() {
  try {
    const r = await fetch(`/api/study?date=${localDate(Date.now())}`, { cache: "no-store" });
    if (!r.ok) throw new Error("study api failed");
    paint(summarize(await r.json()), false);
  } catch {
    try {
      const session = JSON.parse(localStorage.getItem("core2000_study_session_v1") || "null");
      if (session && session.id) {
        paint(summarize({ sessions: [session] }), false);
        return;
      }
    } catch {
      // Fall through to link-only card.
    }
    paint(null, true);
  }
}

refresh();
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState !== "hidden") refresh();
});
window.setInterval(() => {
  if (document.visibilityState !== "hidden") refresh();
}, 20000);
