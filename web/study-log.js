// Study session tracker: accumulates active time, viewed words and positions,
// persists the current session in localStorage and upserts it to /api/study.

const SESSION_KEY = "core2000_study_session_v1";
const GAP_MS = 5 * 60 * 1000; // idle gap that starts a new session
const IDLE_MS = 90 * 1000; // no interaction for this long pauses the clock (unless audio plays)
const TICK_MS = 5000;
const FLUSH_MS = 15000;

export const STUDY_PAGE_LABELS = {
  listen: "听读",
  cards: "翻卡",
  review: "复习",
  words: "单词表",
  notebook: "生词本",
  roots: "词根",
};

function detectPage() {
  const explicit = document.body?.dataset?.page;
  if (explicit) return explicit;
  const path = location.pathname;
  if (/\/stats(?:\.html)?$/.test(path)) return "stats";
  if (/\/start(?:\.html)?$/.test(path)) return "start";
  return "listen";
}

const PAGE = detectPage();
const TRACKING = Object.prototype.hasOwnProperty.call(STUDY_PAGE_LABELS, PAGE);

function localDate(ms) {
  const d = new Date(ms);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function round1(n) {
  return Math.round(n * 10) / 10;
}

function emptySession(now) {
  return {
    id: `s_${now.toString(36)}_${Math.random().toString(36).slice(2, 8)}`,
    date: localDate(now),
    startedAt: now,
    updatedAt: now,
    lastActiveAt: now,
    durationSec: 0,
    pages: {},
    locations: {},
    words: {},
  };
}

function normalizeSession(raw) {
  const now = Date.now();
  const session = emptySession(now);
  if (!raw || typeof raw !== "object") return session;
  return {
    id: String(raw.id || session.id),
    date: String(raw.date || session.date),
    startedAt: Number(raw.startedAt) || now,
    updatedAt: Number(raw.updatedAt) || now,
    lastActiveAt: Number(raw.lastActiveAt) || Number(raw.updatedAt) || now,
    durationSec: Number(raw.durationSec) > 0 ? Number(raw.durationSec) : 0,
    pages: raw.pages && typeof raw.pages === "object" ? raw.pages : {},
    locations: raw.locations && typeof raw.locations === "object" ? raw.locations : {},
    words: raw.words && typeof raw.words === "object" ? raw.words : {},
  };
}

function loadStored() {
  try {
    const raw = JSON.parse(localStorage.getItem(SESSION_KEY) || "null");
    if (raw && typeof raw === "object" && raw.id && raw.date) return normalizeSession(raw);
  } catch {
    // Ignore malformed or unavailable storage.
  }
  return null;
}

function saveLocal() {
  try {
    localStorage.setItem(SESSION_KEY, JSON.stringify(session));
  } catch {
    // Storage may be disabled in private browsing.
  }
}

let session = null;
let dirty = false;
let lastTick = Date.now();
let lastInteraction = Date.now();
let lastFlush = Date.now();
let flushInFlight = false;

function pageEntry() {
  if (!session.pages[PAGE]) {
    session.pages[PAGE] = { sec: 0, series: "", book: 0, unit: 0, word: "" };
  }
  return session.pages[PAGE];
}

function sendSession(target, { beacon = false, force = false } = {}) {
  if (!target) return;
  const isCurrent = target === session;
  if (!force && isCurrent && !dirty) return;
  const wordCount = target.words ? Object.keys(target.words).length : 0;
  if (!(Number(target.durationSec) > 0) && wordCount === 0) {
    if (isCurrent) dirty = false;
    return;
  }
  const body = JSON.stringify({ date: target.date, session: target });
  if (isCurrent) dirty = false;
  if (beacon && typeof navigator !== "undefined" && typeof navigator.sendBeacon === "function") {
    try {
      if (navigator.sendBeacon("/api/study", new Blob([body], { type: "application/json" }))) return;
    } catch {
      // Fall through to fetch.
    }
  }
  try {
    fetch("/api/study", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body,
      keepalive: beacon,
    })
      .then((r) => {
        if (!r.ok) throw new Error("study save failed");
      })
      .catch(() => {
        if (isCurrent) dirty = true;
      });
  } catch {
    if (isCurrent) dirty = true;
  }
}

function flush({ beacon = false, force = false } = {}) {
  if (!TRACKING) return;
  if (flushInFlight && !beacon && !force) return;
  if (!beacon && !force) flushInFlight = true;
  try {
    sendSession(session, { beacon, force });
  } finally {
    if (!beacon && !force) {
      setTimeout(() => {
        flushInFlight = false;
      }, 300);
    }
  }
}

function rotateIfStale(now) {
  if (!session) return;
  const lastActive = Number(session.lastActiveAt) || Number(session.updatedAt) || Number(session.startedAt) || 0;
  if (session.date === localDate(now) && now - lastActive <= GAP_MS) return;
  sendSession(session, { beacon: true, force: true });
  session = emptySession(now);
  dirty = true;
  saveLocal();
}

function isVisible() {
  return document.visibilityState !== "hidden";
}

function audioPlaying() {
  const nodes = document.querySelectorAll("audio");
  for (const node of nodes) {
    try {
      if (!node.paused && !node.ended && node.readyState >= 2) return true;
    } catch {
      // Ignore audio elements that cannot be inspected.
    }
  }
  return false;
}

function accrue(forceVisible = false) {
  if (!TRACKING || !session) return;
  const now = Date.now();
  const elapsed = Math.max(0, (now - lastTick) / 1000);
  lastTick = now;
  if (elapsed <= 0) return;
  if (!forceVisible && !isVisible()) return;
  const active = now - lastInteraction <= IDLE_MS || audioPlaying();
  if (!active) return;
  rotateIfStale(now);
  const dt = Math.min(elapsed, 60);
  session.durationSec = round1(session.durationSec + dt);
  const entry = pageEntry();
  entry.sec = round1((Number(entry.sec) || 0) + dt);
  session.updatedAt = now;
  session.lastActiveAt = now;
  dirty = true;
  saveLocal();
  if (now - lastFlush >= FLUSH_MS && !flushInFlight) {
    lastFlush = now;
    flush();
  }
}

function markInteraction() {
  lastInteraction = Date.now();
}

function setContext(raw = {}) {
  if (!TRACKING || !session) return;
  const entry = pageEntry();
  const series = String(raw.series ?? entry.series ?? "");
  const book = Number(raw.bookId ?? raw.book ?? entry.book) || 0;
  const unit = Number(raw.unit ?? entry.unit) || 0;
  const word = String(raw.word ?? entry.word ?? "");
  let changed = false;
  if (entry.series !== series) {
    entry.series = series;
    changed = true;
  }
  if (Number(entry.book) !== book) {
    entry.book = book;
    changed = true;
  }
  if (Number(entry.unit) !== unit) {
    entry.unit = unit;
    changed = true;
  }
  if (entry.word !== word) {
    entry.word = word;
    changed = true;
  }
  if (raw.word || raw.id) {
    const loc = {
      page: PAGE,
      at: Date.now(),
      series,
      book,
      unit,
      word,
      id: String(raw.id || ""),
      index: Number(raw.index) || 0,
      total: Number(raw.total) || 0,
    };
    const prev = session.locations[PAGE];
    if (
      !prev ||
      prev.word !== loc.word ||
      prev.id !== loc.id ||
      prev.series !== loc.series ||
      Number(prev.book) !== loc.book ||
      Number(prev.unit) !== loc.unit ||
      Number(prev.index) !== loc.index ||
      Number(prev.total) !== loc.total
    ) {
      session.locations[PAGE] = loc;
      changed = true;
    }
  }
  if (changed) {
    session.updatedAt = Date.now();
    dirty = true;
    saveLocal();
  }
}

function seeWord(item, extra = {}) {
  if (!TRACKING || !session || !item) return;
  const entry = pageEntry();
  const now = Date.now();
  const series = String(item.series ?? extra.series ?? entry.series ?? "2000");
  const book = Number(
    item.bookId ?? (item.book != null ? item.book : extra.bookId ?? extra.book ?? entry.book)
  ) || 0;
  const id = String(item.id ?? extra.id ?? "").trim();
  const word = String(item.word ?? item.title ?? extra.word ?? "").trim();
  if (!word) return;
  const key = `${series}-${book || 0}-${id || word.toLowerCase()}`;
  if (session.words[key]) return;
  session.words[key] = {
    id,
    word,
    series,
    book,
    unit: Number(item.unit ?? extra.unit ?? entry.unit) || 0,
    page: extra.page || PAGE,
    at: now,
  };
  session.updatedAt = now;
  dirty = true;
  saveLocal();
}

function init() {
  if (!TRACKING) return;
  const now = Date.now();
  const stored = loadStored();
  const lastActive = stored
    ? Number(stored.lastActiveAt) || Number(stored.updatedAt) || Number(stored.startedAt) || 0
    : 0;
  if (!stored || stored.date !== localDate(now) || now - lastActive > GAP_MS) {
    if (stored) sendSession(stored, { beacon: true, force: true });
    session = emptySession(now);
    dirty = true;
    saveLocal();
  } else {
    session = stored;
  }
  lastTick = now;
  lastInteraction = now;
  lastFlush = now;

  const interactionEvents = ["pointerdown", "keydown", "wheel", "scroll", "touchstart", "input"];
  for (const name of interactionEvents) {
    window.addEventListener(name, markInteraction, { passive: true, capture: true });
  }
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") {
      accrue(true);
      saveLocal();
      flush({ beacon: true });
    } else {
      lastTick = Date.now();
      lastInteraction = Date.now();
    }
  });
  window.addEventListener("pagehide", () => {
    accrue(true);
    saveLocal();
    flush({ beacon: true });
  });
  window.addEventListener("focus", () => {
    lastInteraction = Math.max(lastInteraction, Date.now());
  });
  window.setInterval(() => {
    accrue();
  }, TICK_MS);
}

init();

export const study = {
  page: PAGE,
  tracking: TRACKING,
  setContext,
  seeWord,
  flush,
};
