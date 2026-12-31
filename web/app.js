import { previous, remember } from "./resume.js";
import { fetchStaticJson, staticJsonPath } from "./static-fallback.js";
import { bindShiftStop } from "./audio-stop.js";
import { study } from "./study-log.js";
import {
  applyPageQuery,
  booksMap,
  fillBookSelect,
  fillSeriesSelect,
  hrefWithSelection,
  readSelection,
  rememberSelection,
} from "./catalog.js";

const $ = (sel) => document.querySelector(sel);

const state = {
  series: "2000",
  bookId: 1,
  storeId: "1",
  apiQuery: "book=1",
  pageQuery: "book=1",
  brand: "2000 Core",
  assetsBase: "../books/book1/assets/",
  cues: [],
  words: [],
  wordsByUnit: new Map(),
  units: [], // [{ unit, theme, start }]
  tracks: [],
  audioDir: "",
  bookAudio: null, // if set: single-file mode (Mac pack); else per-track playlist
  totalDuration: 0, // subtitle / track_offsets timeline
  mediaDuration: 0, // actual book.seekable.mp3 length (may differ after re-encode)
  trackIndex: 0,
  activeCue: -1,
  activeUnit: -1,
  activePart: -1,
  selected: null, // selected passage block (sentence group)
  notebook: [],
  clipStopAt: null,
  switching: false,
  uiBound: false,
  unitCount: 16,
  tracksPerUnit: 5,
  introTracks: null,
};

function currentSel() {
  return {
    series: state.series,
    bookId: state.bookId,
    storeId: state.storeId,
    apiQuery: state.apiQuery,
    pageQuery: state.pageQuery,
    assetsBase: state.assetsBase,
    brand: state.brand,
    meta: booksMap(state.series)[state.bookId],
    is4000: state.series === "4000",
  };
}

function applySelection(sel) {
  state.series = sel.series;
  state.bookId = sel.bookId;
  state.storeId = sel.storeId;
  state.apiQuery = sel.apiQuery;
  state.pageQuery = sel.pageQuery;
  state.assetsBase = sel.assetsBase;
  state.brand = sel.brand;
  document.body.dataset.series = sel.series;
  document.body.classList.toggle("series-4000", sel.series === "4000");
  const railLabel = document.querySelector(".unit-rail-label");
  if (railLabel) railLabel.textContent = sel.series === "4000" ? "Unit · 词读" : "Unit · 上下";
}

function nbKey(storeId = state.storeId) {
  return `core2000_notebook_words_v1_book${storeId}`;
}

function isBookMode() {
  return Boolean(state.bookAudio);
}

function readBookId() {
  return readSelection().bookId;
}

const audio = $("#audio");
const playBtn = $("#playBtn");
const playIcon = $("#playIcon");
const seek = $("#seek");
const curTime = $("#curTime");
const durTime = $("#durTime");
const rate = $("#rate");
const cuePrev = $("#cuePrev");
const cueCurrent = $("#cueCurrent");
const cueNext = $("#cueNext");
const cueList = $("#cueList");
const unitRailList = $("#unitRailList");
const wordCard = $("#wordCard");
const nbCount = $("#nbCount");

function notebookFromPayload(data) {
  const rows = Array.isArray(data) ? data : data?.words || [];
  return rows
    .map((p) => {
      const audio = p.audio || {};
      const start = p.start ?? audio.start;
      const end = p.end ?? audio.end;
      const word = (p.word || "").trim();
      if (!word || start == null || end == null) return null;
      return {
        id: p.id || `w_${word}_${Number(start).toFixed(3)}`,
        word,
        description: p.description || "",
        example: p.example || "",
        zh: p.zh || "",
        zhAudio: p.zhAudio || "",
        unit: p.unit || 0,
        part: p.part || 0,
        theme: p.theme || "",
        start: Number(start),
        end: Number(end),
        track: p.track || null,
      };
    })
    .filter(Boolean);
}

function notebookPayload() {
  return {
    book: state.bookId,
    series: state.series,
    type: "words",
    count: state.notebook.length,
    words: state.notebook.map((p) => ({
      id: p.id,
      word: p.word,
      description: p.description,
      example: p.example,
      zh: p.zh || "",
      zhAudio: p.zhAudio || "",
      unit: p.unit,
      part: p.part,
      theme: p.theme,
      track: p.track,
      audio: { start: p.start, end: p.end },
    })),
  };
}

function loadNotebookLocal() {
  try {
    return notebookFromPayload(JSON.parse(localStorage.getItem(nbKey()) || "[]"));
  } catch {
    return [];
  }
}

async function loadNotebook() {
  const local = loadNotebookLocal();
  try {
    const r = await fetch(`/api/notebook?${state.apiQuery}`, { cache: "no-store" });
    if (r.ok) {
      const remote = notebookFromPayload(await r.json());
      if (remote.length) return remote;
      if (local.length) {
        state.notebook = local;
        await persistNotebook();
        return local;
      }
      return [];
    }
  } catch {
    // Static fallback when API is unavailable.
  }
  const staticNotebook = notebookFromPayload(await fetchStaticJson(staticJsonPath("notebooks", state.storeId, state.apiQuery)));
  if (staticNotebook.length) return local.length ? local : staticNotebook;
  return local;
}

async function persistNotebook() {
  try {
    await fetch(`/api/notebook?${state.apiQuery}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(notebookPayload()),
    });
  } catch {
    // Keep localStorage even if the repo file cannot be written.
  }
}

function saveNotebook() {
  localStorage.setItem(nbKey(), JSON.stringify(state.notebook));
  if (nbCount) nbCount.textContent = String(state.notebook.length);
  persistNotebook();
}

function fmt(sec) {
  if (!Number.isFinite(sec)) return "0:00";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

function parseSrt(text) {
  const blocks = text.replace(/\r\n/g, "\n").trim().split(/\n\n+/);
  const cues = [];
  for (const block of blocks) {
    const lines = block.split("\n").filter(Boolean);
    if (lines.length < 2) continue;
    const timeLine = lines.find((l) => l.includes("-->"));
    if (!timeLine) continue;
    const [a, b] = timeLine.split("-->").map((x) => x.trim());
    const toSec = (t) => {
      const [h, m, rest] = t.replace(",", ".").split(":");
      return (+h) * 3600 + (+m) * 60 + parseFloat(rest);
    };
    const idx = lines.indexOf(timeLine);
    const body = lines.slice(idx + 1).join(" ").trim();
    // Skip Whisper punctuation-only junk (".", ",", "...")
    if (!/[A-Za-z0-9\u4e00-\u9fff]/.test(body)) continue;
    cues.push({ start: toSec(a), end: toSec(b), text: body });
  }
  return cues;
}

function tokenize(text) {
  return text.split(/(\s+|[^A-Za-z']+)/).filter((t) => t.length);
}

function normalizeToken(tok) {
  return tok.toLowerCase().replace(/'s$/, "").replace(/[^a-z\-]/g, "");
}

function trackUrl(trackName) {
  const base = state.audioDir.endsWith("/") ? state.audioDir : state.audioDir + "/";
  return new URL(base + trackName, location.href).href;
}

function sameMediaUrl(a, b) {
  if (!a || !b) return false;
  try {
    const ua = new URL(a, location.href);
    const ub = new URL(b, location.href);
    return ua.pathname === ub.pathname;
  } catch {
    return a === b;
  }
}

/**
 * Re-encoded book.seekable.mp3 can be ~14–15s longer than track_offsets total.
 * Drift is linear across the whole book (all units) — map media ↔ content time.
 */
function bookMediaDuration() {
  const live = Number(audio.duration);
  if (live > 1) return live;
  if (state.mediaDuration > 1) return state.mediaDuration;
  return state.totalDuration;
}

function bookTimelineScale() {
  if (!isBookMode()) return 1;
  const content = state.totalDuration;
  const media = bookMediaDuration();
  if (!(content > 1) || !(media > 1)) return 1;
  if (Math.abs(media - content) < 0.5) return 1;
  return media / content;
}

function contentToMedia(contentSec) {
  return contentSec * bookTimelineScale();
}

function mediaToContent(mediaSec) {
  const scale = bookTimelineScale();
  return scale === 1 ? mediaSec : mediaSec / scale;
}

function absoluteTime() {
  if (isBookMode()) return mediaToContent(audio.currentTime || 0);
  const t = state.tracks[state.trackIndex];
  if (!t) return 0;
  return t.start + (audio.currentTime || 0);
}

function findTrackIndex(absSec) {
  const n = state.tracks.length;
  if (!n) return 0;
  if (absSec >= state.tracks[n - 1].end) return n - 1;
  // Prefer the track that owns this timestamp. Exact boundary times belong to the
  // earlier track (its last sample), never the next track's t=0 intro.
  for (let i = 0; i < n - 1; i++) {
    if (Math.abs(absSec - state.tracks[i + 1].start) < 1e-4) return i;
  }
  for (let i = 0; i < n; i++) {
    const t = state.tracks[i];
    const limit = i + 1 < n ? state.tracks[i + 1].start : t.end;
    if (absSec >= t.start && absSec < limit) return i;
  }
  return n - 1;
}

function findTrackIndexByName(trackName) {
  const i = state.tracks.findIndex((t) => t.track === trackName);
  return i >= 0 ? i : 0;
}

let seekGen = 0;

function waitForSeek(targetSec, { timeoutMs = 350 } = {}) {
  return new Promise((resolve) => {
    let done = false;
    const closeEnough = () => Math.abs((audio.currentTime || 0) - targetSec) < 0.55;
    const finish = () => {
      if (done) return;
      done = true;
      audio.removeEventListener("seeked", onSeeked);
      resolve(closeEnough());
    };
    const onSeeked = () => {
      // Ignore spurious seeked(0) from load; only accept when near target
      if (closeEnough() || targetSec < 0.6) finish();
    };
    audio.addEventListener("seeked", onSeeked);
    try {
      audio.currentTime = targetSec;
    } catch {
      finish();
      return;
    }
    if (closeEnough()) {
      finish();
      return;
    }
    setTimeout(finish, timeoutMs);
  });
}

function finishSeekUi({ play = false } = {}) {
  state.switching = false;
  syncCue(true);
  updateChrome();
  if (play) {
    audio.playbackRate = Number(rate.value) || 1;
    const p = audio.play();
    if (p && typeof p.catch === "function") p.catch(() => {});
  }
}

function applyLocalSeek(t, localSec, { play = false, fast = false } = {}) {
  const mediaDur = Number(audio.duration) > 0 ? audio.duration : t.duration;
  const clamped = Math.min(Math.max(0, localSec), Math.max(0, mediaDur - 0.05));
  state.switching = true;
  // Unit jumps land near t=0 of a freshly loaded track — no long seek wait
  if (fast || clamped < 0.45) {
    try {
      audio.currentTime = clamped;
    } catch {}
    finishSeekUi({ play });
    return Promise.resolve(true);
  }
  return waitForSeek(clamped, { timeoutMs: 350 }).then((ok) => {
    if (!ok && clamped > 0.8) return waitForSeek(clamped, { timeoutMs: 250 });
    return ok;
  }).then(() => {
    finishSeekUi({ play });
    return true;
  });
}

function applyBookSeek(absSec, { play = false, fast = false } = {}) {
  // absSec is content/timeline time (matches cues + track_offsets) for every unit
  const content = Math.min(Math.max(0, absSec), Math.max(0, state.totalDuration - 0.05));
  const mediaDur = bookMediaDuration();
  const mediaTarget = Math.min(
    Math.max(0, contentToMedia(content)),
    Math.max(0, mediaDur - 0.05)
  );
  state.switching = true;
  const run = fast
    ? Promise.resolve().then(() => {
        try {
          audio.currentTime = mediaTarget;
        } catch {}
        return true;
      })
    : waitForSeek(mediaTarget, { timeoutMs: 350 }).then((ok) => {
        if (!ok && mediaTarget > 1) return waitForSeek(mediaTarget, { timeoutMs: 250 });
        return ok;
      });
  return run.then(() => {
    if (state.tracks.length) state.trackIndex = findTrackIndex(content);
    finishSeekUi({ play });
    return true;
  });
}

function ensureBookLoaded() {
  if (!isBookMode()) return Promise.resolve(true);
  const want = new URL(state.bookAudio, location.href).href;
  if (audio.readyState >= 1 && sameMediaUrl(audio.src, want)) return Promise.resolve(true);
  state.switching = true;
  return new Promise((resolve) => {
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      state.switching = false;
      resolve(true);
    };
    audio.addEventListener("loadedmetadata", finish, { once: true });
    audio.addEventListener("canplay", finish, { once: true });
    audio.src = want;
    audio.load();
    setTimeout(() => {
      if (!done && audio.readyState >= 1) finish();
    }, 400);
  });
}

function loadTrack(index, localSec = 0, { play = false, fast = false } = {}) {
  if (isBookMode()) {
    const t = state.tracks[index];
    const abs = t ? t.start + localSec : localSec;
    return ensureBookLoaded().then(() => applyBookSeek(abs, { play, fast }));
  }

  const t = state.tracks[index];
  if (!t) return Promise.resolve(false);
  const want = trackUrl(t.track);

  // Same file already loaded: never reload (reload resets to 0 = unit title).
  if (sameMediaUrl(audio.src, want) && audio.readyState >= 1) {
    state.trackIndex = index;
    return applyLocalSeek(t, localSec, { play, fast });
  }

  const gen = ++seekGen;
  state.switching = true;
  state.trackIndex = index;
  return new Promise((resolve) => {
    let done = false;
    const finish = () => {
      if (done || gen !== seekGen) return;
      done = true;
      // metadata is enough to seek; don't wait for a deep buffer (canplay)
      applyLocalSeek(t, localSec, { play, fast: fast || localSec < 0.5 }).then(resolve);
    };
    audio.addEventListener("loadedmetadata", finish, { once: true });
    audio.addEventListener("canplay", finish, { once: true });
    audio.src = want;
    audio.load();
    setTimeout(() => {
      if (!done && gen === seekGen && audio.readyState >= 1) finish();
    }, 120);
  });
}

function seekAbsolute(absSec, { play = true, trackName = null, fast = false } = {}) {
  const target = Math.min(Math.max(0, absSec), Math.max(0, state.totalDuration - 0.05));
  if (isBookMode()) {
    return ensureBookLoaded().then(() => applyBookSeek(target, { play, fast }));
  }
  const idx = trackName ? findTrackIndexByName(trackName) : findTrackIndex(target);
  const t = state.tracks[idx];
  let local = target - t.start;
  local = Math.min(Math.max(0.02, local), Math.max(0.02, t.duration - 0.08));
  return loadTrack(idx, local, { play, fast });
}

function seekToCue(cue, { play = true } = {}) {
  // Jump to the start of this line (not midpoint/end).
  // Tiny lead-in keeps us inside the cue without feeling late.
  const at = cue.start + 0.05;
  return seekAbsolute(at, { play, trackName: cue.track || null });
}

function updateChrome() {
  const abs = absoluteTime();
  curTime.textContent = fmt(abs);
  durTime.textContent = fmt(state.totalDuration);
  if (state.totalDuration > 0) {
    seek.value = String(Math.floor((abs / state.totalDuration) * 1000));
  }
}

/**
 * Book1/2: Track01 intro, units at Track02+ (index 1), 5 tracks/unit.
 * Book3/4: Track00+Track01 intro, units at Track02+ (index 2).
 */
function unitTrackBase() {
  if (state.introTracks != null) return state.introTracks;
  const name = String(state.tracks[0]?.track || "").toLowerCase();
  return name.includes("track00") ? 2 : 1;
}

function unitTrackIndex(unit) {
  return unitTrackBase() + (unit - 1) * state.tracksPerUnit;
}

/** Track intro before units; 2000 uses 5 tracks/unit, 4000 uses 2. */
function unitAtTime(absSec) {
  const base = unitTrackBase();
  if (!state.tracks.length || absSec < (state.tracks[base]?.start ?? 0)) return 0;
  for (let u = 1; u <= state.unitCount; u++) {
    const i = unitTrackIndex(u);
    const first = state.tracks[i];
    const last = state.tracks[i + state.tracksPerUnit - 1];
    if (!first || !last) break;
    if (absSec >= first.start && absSec < last.end - 0.001) return u;
  }
  return state.unitCount;
}

function unitStartTime(unit) {
  if (unit <= 0) return 0;
  return state.tracks[unitTrackIndex(unit)]?.start ?? 0;
}

/** Each unit: Part 1 = first vocab+defs (2 tracks), Part 2 = second vocab+defs + reading. */
function unitPartStartTime(unit, part) {
  if (unit <= 0) return 0;
  const i = unitTrackIndex(unit);
  if (part >= 2) {
    const offset = state.tracksPerUnit === 2 ? 1 : 2;
    return state.tracks[i + offset]?.start ?? unitStartTime(unit);
  }
  return unitStartTime(unit);
}

function unitPartAtTime(absSec) {
  const unit = unitAtTime(absSec);
  if (unit <= 0) return { unit: 0, part: 0 };
  const part2 = unitPartStartTime(unit, 2);
  return { unit, part: absSec + 0.001 >= part2 ? 2 : 1 };
}

function trackForCue(cue) {
  if (cue?.track) {
    const hit = state.tracks.find((t) => t.track === cue.track);
    if (hit) return hit;
  }
  return state.tracks[findTrackIndex(cue?.start ?? 0)] || null;
}

/** Keep cues inside their track window so ASR overrun cannot cover the next part/unit. */
function sanitizeCues() {
  if (!state.tracks.length || !state.cues.length) return;
  const cleaned = [];
  for (const raw of state.cues) {
    const tr = trackForCue(raw);
    if (!tr) {
      cleaned.push({ ...raw });
      continue;
    }
    if (raw.start >= tr.end - 0.02) continue;
    // Whisper often appends repeated junk in the last fraction of a track.
    const remain = tr.end - raw.start;
    const words = String(raw.text || "").trim().split(/\s+/).filter(Boolean);
    const dup = cleaned.some(
      (c) => c.track === tr.track && c.text.toLowerCase() === String(raw.text || "").toLowerCase()
    );
    if (remain <= 0.45 && words.length <= 2 && (dup || raw.end > tr.end + 3)) continue;
    const start = Math.max(raw.start, tr.start);
    const end = Math.min(Math.max(raw.end, start + 0.08), tr.end);
    if (end - start < 0.08) continue;
    cleaned.push({ ...raw, start, end, track: tr.track });
  }
  cleaned.sort((a, b) => a.start - b.start || a.end - b.end);
  for (let i = 0; i < cleaned.length - 1; i++) {
    if (cleaned[i].end > cleaned[i + 1].start) cleaned[i].end = cleaned[i + 1].start;
  }
  state.cues = cleaned.filter((c) => c.end - c.start >= 0.08);
}

const UNIT_WORD_NUM = {
  one: 1,
  two: 2,
  three: 3,
  four: 4,
  five: 5,
  six: 6,
  seven: 7,
  eight: 8,
  nine: 9,
  ten: 10,
  eleven: 11,
  twelve: 12,
  thirteen: 13,
  fourteen: 14,
  fifteen: 15,
  sixteen: 16,
};

/** Prefer words.json themes (Book1); else parse ASR unit announcements. */
function collectUnitThemes() {
  const themes = new Map();
  for (const w of state.words) {
    if (!themes.has(w.unit) && w.theme) themes.set(w.unit, String(w.theme));
  }
  if (themes.size >= 8) return themes;

  const reDigit = /\bunit\s*(\d+)\s*[.:,]?\s*(.*)$/i;
  const reWord = /\bunit\s+(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen)\b\s*[.:,]?\s*(.*)$/i;

  for (let i = 0; i < state.cues.length; i++) {
    const raw = String(state.cues[i].text || "").trim();
    let u = 0;
    let title = "";
    const md = raw.match(reDigit);
    const mw = !md ? raw.match(reWord) : null;
    if (md) {
      u = Number(md[1]);
      title = md[2] || "";
    } else if (mw) {
      u = UNIT_WORD_NUM[mw[1].toLowerCase()] || 0;
      title = mw[2] || "";
    } else continue;

    title = title.replace(/\s+/g, " ").replace(/^[\s.,:\-]+|[\s.,:\-]+$/g, "");
    if (title.split(",").length >= 3) title = ""; // ASR word-list dump
    if (title.length > 40) title = title.slice(0, 40).trim();

    // "Unit 6." with title on next cue: "Money."
    if (!title && i + 1 < state.cues.length) {
      const nxt = String(state.cues[i + 1].text || "").trim();
      const gap = state.cues[i + 1].start - state.cues[i].end;
      if (gap < 8 && nxt.split(/\s+/).length <= 4 && !/\bunit\b/i.test(nxt)) {
        title = nxt.replace(/[.:]+$/g, "").trim();
      }
    }

    if (!u || !title) continue;
    const prev = themes.get(u) || "";
    if (!prev || title.length > prev.length) themes.set(u, title);
  }
  return themes;
}

function buildUnits() {
  const themes = collectUnitThemes();
  const units = [];
  for (let u = 1; u <= state.unitCount; u++) {
    const startTrack = state.tracks[unitTrackIndex(u)];
    if (!startTrack && !themes.has(u)) continue;
    const rawTheme = String(themes.get(u) || "");
    units.push({
      unit: u,
      theme: state.series === "4000" ? rawTheme : rawTheme.toLowerCase(),
      start: startTrack?.start ?? 0,
    });
  }
  // Drop phantom units past last real track block
  state.units = units.filter((u) => state.tracks[unitTrackIndex(u.unit)]);
}

function firstCueIndexForUnit(unit, part = 1) {
  const start = unitPartStartTime(unit, part);
  const nextStart =
    part < 2
      ? unitPartStartTime(unit, 2)
      : unit < state.unitCount && state.tracks[unitTrackIndex(unit + 1)]
        ? unitStartTime(unit + 1)
        : state.totalDuration || Number.POSITIVE_INFINITY;
  let best = -1;
  for (let i = 0; i < state.cues.length; i++) {
    const c = state.cues[i];
    if (c.start + 0.01 >= nextStart) break;
    if (c.start + 0.01 >= start) {
      best = i;
      break;
    }
  }
  return best;
}

function syncUnitRail(unit, part) {
  if (unit == null || part == null) {
    const cur = unitPartAtTime(absoluteTime());
    unit = cur.unit;
    part = cur.part;
  }
  if (unit === state.activeUnit && part === state.activePart) return;
  state.activeUnit = unit;
  state.activePart = part;
  [...unitRailList.children].forEach((btn) => {
    const on = Number(btn.dataset.unit) === unit && Number(btn.dataset.part) === part;
    btn.classList.toggle("current", on);
  });
}

function prefetchUnitStartTracks() {
  if (isBookMode() || !state.audioDir) return;
  for (const u of state.units) {
    const t = state.tracks[unitTrackIndex(u.unit)];
    if (!t) continue;
    const href = trackUrl(t.track);
    if (document.head.querySelector(`link[data-prefetch="${t.track}"]`)) continue;
    const link = document.createElement("link");
    link.rel = "prefetch";
    link.as = "fetch";
    link.href = href;
    link.dataset.prefetch = t.track;
    document.head.appendChild(link);
    // Warm HTTP cache with a cheap range peek when possible
    fetch(href, { method: "HEAD", cache: "force-cache" }).catch(() => {});
  }
}

function renderUnitRail() {
  unitRailList.innerHTML = "";
  for (const u of state.units) {
    for (const part of [1, 2]) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "unit-rail-item";
      btn.dataset.unit = String(u.unit);
      btn.dataset.part = String(part);
      const partLabel = state.series === "4000" ? (part === 1 ? "词" : "读") : part === 1 ? "上" : "下";
      btn.title = `Unit ${u.unit} ${partLabel}${u.theme ? ` · ${u.theme}` : ""}`;
      btn.innerHTML = `<span class="num">${u.unit}${partLabel}</span><span class="theme">${u.theme || `Unit ${u.unit}`} · ${partLabel}</span>`;
      btn.addEventListener("click", () => jumpToUnit(u.unit, part));
      btn.addEventListener(
        "pointerenter",
        () => {
          const t = state.tracks[unitTrackIndex(u.unit) + (part === 2 ? (state.tracksPerUnit === 2 ? 1 : 2) : 0)];
          if (!t || isBookMode()) return;
          const a = new Audio();
          a.preload = "auto";
          a.src = trackUrl(t.track);
        },
        { once: true }
      );
      unitRailList.appendChild(btn);
    }
  }
  state.activeUnit = -1;
  state.activePart = -1;
  syncUnitRail();
  setTimeout(prefetchUnitStartTracks, 400);
}

/** Jump to unit part start: seek only (no autoplay); scroll cue list to that part. */
async function jumpToUnit(unit, part = 1) {
  const start = unitPartStartTime(unit, part);
  if (!Number.isFinite(start)) return;
  clearClipStop();
  syncUnitRail(unit, part);
  const cueIdx = firstCueIndexForUnit(unit, part);
  if (cueIdx >= 0) {
    const passage = expandPassage(cueIdx);
    if (passage) showPassage(passage);
    const row = cueList.querySelector(`[data-cue="${cueIdx}"]`);
    const head = row?.previousElementSibling?.classList?.contains("cue-part")
      ? row.previousElementSibling
      : row;
    if (head) head.scrollIntoView({ block: "start", behavior: "auto" });
  }
  await seekAbsolute(start + 0.05, { play: false, fast: true });
  syncCue(true);
  syncUnitRail(unit, part);
}

function isShortCue(c) {
  return (c?.text || "").trim().split(/\s+/).filter(Boolean).length <= 3;
}

/** Expand clicked line into a teaching block: headword + definition + example. */
function expandPassage(cueIndex) {
  const cur = state.cues[cueIndex];
  if (!cur) return null;
  let lo = cueIndex;
  let hi = cueIndex;

  if (isShortCue(cur)) {
    // Clicked a headword — take following definition/example lines on same track.
    while (hi + 1 < state.cues.length && hi - lo < 2) {
      const n = state.cues[hi + 1];
      if (n.track && cur.track && n.track !== cur.track) break;
      if (n.start - state.cues[hi].end > 1.8) break;
      if (isShortCue(n)) break;
      hi += 1;
    }
  } else {
    // Clicked a sentence — pull previous headword + following example if close.
    if (lo > 0) {
      const p = state.cues[lo - 1];
      if (
        isShortCue(p) &&
        (!p.track || !cur.track || p.track === cur.track) &&
        cur.start - p.end < 1.8
      ) {
        lo -= 1;
      }
    }
    if (hi + 1 < state.cues.length) {
      const n = state.cues[hi + 1];
      if (
        !isShortCue(n) &&
        (!n.track || !cur.track || n.track === cur.track) &&
        n.start - state.cues[hi].end < 1.8
      ) {
        hi += 1;
      }
    }
  }

  const cues = state.cues.slice(lo, hi + 1);
  const head = cues.find((c) => isShortCue(c));
  const lines = cues.map((c) => c.text.trim()).filter(Boolean);
  const unit = unitAtTime(cues[0].start + 0.01);
  const start = cues[0].start;
  const end = cues[cues.length - 1].end;
  const id = `p_${start.toFixed(3)}_${end.toFixed(3)}`;
  return {
    id,
    unit,
    title: head ? head.text : "选中片段",
    text: lines.join("\n"),
    lines,
    start: Number(start.toFixed(3)),
    end: Number(end.toFixed(3)),
    track: cues[0].track || null,
    cueIndex: lo,
    cueEndIndex: hi,
  };
}

function clearClipStop() {
  state.clipStopAt = null;
}

function replaySelectedPassage() {
  const p = state.selected;
  if (!p) return;
  clearClipStop();
  seekAbsolute(p.start + 0.05, { play: true, trackName: p.track }).then(() => {
    state.clipStopAt = p.end;
    $("#cardHint").textContent = `重听这段 ${fmt(p.start)}–${fmt(p.end)}`;
  });
}

function renderTokens(text, mount, cue = null) {
  mount.textContent = "";
  const unitHint = cue ? unitAtTime(cue.start + 0.01) : unitAtTime(absoluteTime());
  const unitWords = state.wordsByUnit.get(unitHint);
  const tokens = tokenize(text);
  for (let i = 0; i < tokens.length; i++) {
    const tok = tokens[i];
    if (/^[A-Za-z][A-Za-z'-]*$/.test(tok)) {
      const span = document.createElement("span");
      span.className = "tok";
      span.textContent = tok;
      const key = normalizeToken(tok);
      const next = tokens[i + 2];
      const pair = next && /^[A-Za-z]/.test(next) ? `${key} ${normalizeToken(next)}` : "";
      if (unitWords?.has(key) || (pair && unitWords?.has(pair))) span.classList.add("vocab");
      mount.appendChild(span);
    } else {
      mount.appendChild(document.createTextNode(tok));
    }
  }
}

function showPassage(passage, { syncList = true } = {}) {
  if (!passage) return;
  state.selected = passage;
  wordCard.hidden = false;
  const unitLabel = passage.unit > 0 ? `Unit ${passage.unit}` : "Book";
  $("#cardTheme").textContent = `${unitLabel} · ${fmt(passage.start)}–${fmt(passage.end)}`;
  $("#cardWord").textContent = passage.title;
  $("#cardPos").textContent = "整段原声";
  $("#cardDef").textContent = passage.lines[0] || passage.text;
  $("#cardEx").textContent = passage.lines.slice(1).join("\n");
  $("#cardHint").textContent = "生词请到单词表加入生词本，这里只听读。";
  study.setContext({
    page: "listen",
    series: state.series,
    bookId: state.bookId,
    unit: passage.unit,
    word: passage.title,
    id: passage.id,
    index: (passage.cueIndex ?? 0) + 1,
    total: state.cues.length,
  });

  if (syncList) {
    document.querySelectorAll(".cue-row.picked").forEach((n) => n.classList.remove("picked"));
    for (let i = passage.cueIndex; i <= passage.cueEndIndex; i++) {
      cueList.children[i]?.classList.add("picked");
    }
  }
}

/** Follow whatever is currently playing — card tracks audio, not clicks. */
function syncPassageFromPlayback() {
  if (state.activeCue < 0) return;
  const passage = expandPassage(state.activeCue);
  if (!passage) return;
  // Avoid rewriting DOM every tick while still inside the same block
  if (
    state.selected &&
    state.selected.id === passage.id
  ) {
    return;
  }
  showPassage(passage);
}

function selectPassage(cueIndex, { play = true } = {}) {
  const passage = expandPassage(cueIndex);
  if (!passage) return;
  showPassage(passage);
  // Continuous play: never auto-pause at block end (only「重听这段原声」会停)
  clearClipStop();
  seekAbsolute(passage.start + 0.05, { play, trackName: passage.track });
}

function currentCueIndex(t) {
  const track = state.tracks[findTrackIndex(t)];
  const trackName = track?.track;
  let lo = 0;
  let hi = state.cues.length - 1;
  let hit = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    const c = state.cues[mid];
    if (t < c.start) hi = mid - 1;
    else if (t >= c.end) lo = mid + 1;
    else {
      hit = mid;
      break;
    }
  }
  if (hit >= 0) {
    if (!trackName || state.cues[hit].track === trackName) return hit;
  }
  for (let i = state.cues.length - 1; i >= 0; i--) {
    const c = state.cues[i];
    if (c.start <= t && (!trackName || c.track === trackName)) return i;
  }
  for (let i = state.cues.length - 1; i >= 0; i--) {
    if (state.cues[i].start <= t) return i;
  }
  return -1;
}

function trackPlayingCue(idx) {
  if (audio.paused || audio.ended) return;
  const cue = state.cues[idx];
  if (!cue) return;
  const { unit } = unitPartAtTime((cue.start ?? 0) + 0.01);
  const bucket = state.wordsByUnit.get(unit);
  if (!bucket) return;
  const tokens = tokenize(cue.text);
  const seen = new Set();
  for (let i = 0; i < tokens.length; i++) {
    const raw = tokens[i];
    if (!/^[A-Za-z][A-Za-z'-]*$/.test(raw)) continue;
    const key = normalizeToken(raw);
    const next = tokens[i + 2];
    const pair = next && /^[A-Za-z]/.test(next) ? `${key} ${normalizeToken(next)}` : "";
    const hit = bucket.get(key) || (pair && bucket.get(pair));
    if (!hit || seen.has(hit.id)) continue;
    seen.add(hit.id);
    study.seeWord(hit, {
      page: "listen",
      series: state.series,
      bookId: state.bookId,
      unit: hit.unit,
    });
  }
}

function syncCue(force = false) {
  const idx = currentCueIndex(absoluteTime());
  const cueChanged = idx !== state.activeCue;
  if (!cueChanged && !force) {
    trackPlayingCue(idx);
    syncUnitRail();
    syncPassageFromPlayback();
    return;
  }
  state.activeCue = idx;
  trackPlayingCue(idx);
  const prev = state.cues[idx - 1];
  const cur = state.cues[idx];
  const next = state.cues[idx + 1];
  cuePrev.textContent = prev ? prev.text : "";
  cueNext.textContent = next ? next.text : "";
  if (cur) {
    renderTokens(cur.text, cueCurrent, cur);
    cueCurrent.classList.remove("current");
    void cueCurrent.offsetWidth;
    cueCurrent.classList.add("current");
  } else {
    cueCurrent.textContent = "准备开始听读…";
  }
  cueList.querySelectorAll(".cue-row").forEach((row) => {
    row.classList.toggle("active", Number(row.dataset.cue) === idx);
  });
  syncUnitRail();
  // Right card always follows where audio is reading
  syncPassageFromPlayback();
}

function cuePartKey(cue) {
  const { unit, part } = unitPartAtTime((cue?.start ?? 0) + 0.01);
  if (unit <= 0) return "intro";
  const readOffset = state.tracksPerUnit === 2 ? 1 : 4;
  const readStart = state.tracks[unitTrackIndex(unit) + readOffset]?.start;
  if (readStart != null && cue.start + 0.01 >= readStart) return `u${unit}-read`;
  return `u${unit}-p${part}`;
}

function cuePartLabel(key) {
  if (key === "intro") return "Intro";
  const m = key.match(/^u(\d+)-(p[12]|read)$/);
  if (!m) return key;
  const unit = m[1];
  const theme = state.units.find((u) => String(u.unit) === String(unit))?.theme || "";
  const named = theme ? `Unit ${unit} · ${theme}` : `Unit ${unit}`;
  if (m[2] === "read") return `${named} · 阅读`;
  if (state.series === "4000") return `${named} · 词表`;
  return `${named} · ${m[2] === "p1" ? "上" : "下"}`;
}

function renderCueList() {
  cueList.innerHTML = "";
  let lastKey = "";
  state.cues.forEach((c, idx) => {
    const key = cuePartKey(c);
    if (key !== lastKey) {
      const head = document.createElement("div");
      head.className = "cue-part";
      head.textContent = cuePartLabel(key);
      cueList.appendChild(head);
      lastKey = key;
    }
    const row = document.createElement("div");
    row.className = "cue-row";
    row.dataset.cue = String(idx);
    row.setAttribute("role", "button");
    row.tabIndex = 0;
    row.innerHTML = `<span class="t">${fmt(c.start)}</span><span class="txt"></span>`;
    renderTokens(c.text, row.querySelector(".txt"), c);
    const pick = () => selectPassage(idx, { play: true });
    row.addEventListener("click", pick);
    row.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        pick();
      }
    });
    cueList.appendChild(row);
  });
}

function renderNotebook() {
  const list = $("#nbList");
  list.innerHTML = "";
  if (!state.notebook.length) {
    list.innerHTML = `<li class="nb-item"><p>还没有单词。打开单词表，把需要的词加入生词本。</p></li>`;
    return;
  }
  for (const p of state.notebook) {
    const li = document.createElement("li");
    li.className = "nb-item";
    li.innerHTML = `
      <div class="row">
        <strong>${p.word || "单词"}</strong>
        <button type="button" data-id="${p.id}">移除</button>
      </div>
      ${p.zh ? `<p class="vocab-zh">${p.zh}</p>` : ""}
      <p>Unit ${p.unit || "-"} · ${fmt(p.start)}–${fmt(p.end)}</p>
      <p>${p.description || ""}</p>
    `;
    li.querySelector("button").addEventListener("click", () => {
      state.notebook = state.notebook.filter((x) => x.id !== p.id);
      saveNotebook();
    });
    list.appendChild(li);
  }
}

function openNotebook(open) {
  $("#notebook").classList.toggle("open", open);
  $("#notebook").setAttribute("aria-hidden", open ? "false" : "true");
  $("#drawerBackdrop").hidden = !open;
  $("#openNotebook").setAttribute("aria-expanded", open ? "true" : "false");
}

function exportNotebook() {
  const payload = {
    ...notebookPayload(),
    exportedAt: new Date().toISOString(),
  };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `notebook-book${state.bookId}-${new Date().toISOString().slice(0, 10)}.json`;
  a.click();
  URL.revokeObjectURL(a.href);
}

function resolveAssetUrl(rel) {
  if (!rel) return null;
  if (/^https?:\/\//i.test(rel) || rel.startsWith("/")) return rel;
  if (rel.startsWith("./") || rel.startsWith("../")) {
    // Paths in audio_config are relative to the book assets folder
    return state.assetsBase + rel.replace(/^\.\//, "");
  }
  return state.assetsBase + rel;
}

function bindUiOnce() {
  if (state.uiBound) return;
  state.uiBound = true;

  playBtn.addEventListener("click", async () => {
    if (audio.paused) {
      audio.playbackRate = Number(rate.value) || 1;
      await audio.play();
    } else audio.pause();
  });
  audio.addEventListener("play", () => {
    playIcon.textContent = "❚❚";
  });
  audio.addEventListener("pause", () => {
    playIcon.textContent = "▶";
  });
  audio.addEventListener("ended", () => {
    if (isBookMode()) return;
    if (state.trackIndex < state.tracks.length - 1) {
      loadTrack(state.trackIndex + 1, 0, { play: true });
    }
  });
  audio.addEventListener("loadedmetadata", () => {
    if (!isBookMode()) return;
    const live = Number(audio.duration);
    if (live > 1) state.mediaDuration = live;
    syncCue(true);
    updateChrome();
  });
  audio.addEventListener("timeupdate", () => {
    if (state.switching) return;
    updateChrome();
    syncCue();
    if (state.clipStopAt != null && absoluteTime() >= state.clipStopAt) {
      audio.pause();
      clearClipStop();
    }
  });
  seek.addEventListener("input", () => {
    if (!state.totalDuration) return;
    const abs = (seek.value / 1000) * state.totalDuration;
    seekAbsolute(abs, { play: !audio.paused });
  });
  rate.addEventListener("change", () => {
    audio.playbackRate = Number(rate.value);
  });

  $("#replayWord").addEventListener("click", () => {
    replaySelectedPassage();
  });

  cueCurrent.addEventListener("click", () => {
    if (state.activeCue >= 0) selectPassage(state.activeCue, { play: true });
  });

  bindShiftStop(() => {
    audio.pause();
    clearClipStop();
  });
  const seriesSelect = $("#seriesSelect");
  if (seriesSelect) {
    seriesSelect.addEventListener("change", async (e) => {
      const series = e.target.value === "4000" ? "4000" : "2000";
      if (series === state.series) return;
      audio.pause();
      clearClipStop();
      const next = readSelection();
      next.series = series;
      const books = booksMap(series);
      const savedKey = series === "4000" ? "eew4000_selected_book" : "core2000_selected_book";
      const saved = localStorage.getItem(savedKey);
      const bookId = saved && books[saved] ? Number(saved) : 1;
      applyPageQuery(series, bookId);
      await loadBook(readSelection());
    });
  }
  $("#bookSelect").addEventListener("change", async (e) => {
    const id = Number(e.target.value);
    const books = booksMap(state.series);
    if (!books[id] || id === state.bookId) return;
    audio.pause();
    clearClipStop();
    applyPageQuery(state.series, id);
    await loadBook(readSelection());
  });
}

async function loadBook(sel = readSelection()) {
  applySelection(sel);
  study.setContext({ page: "listen", series: sel.series, bookId: sel.bookId });
  rememberSelection(sel);
  applyPageQuery(sel.series, sel.bookId);
  state.activeCue = -1;
  state.selected = null;
  state.trackIndex = 0;
  state.cues = [];
  clearClipStop();
  audio.removeAttribute("src");
  audio.load();

  const meta = sel.meta;
  const brandMark = document.querySelector(".brand-mark");
  if (brandMark) brandMark.textContent = sel.brand;
  $("#brandSub").textContent = `English Words · ${meta.short}`;
  fillSeriesSelect($("#seriesSelect"), sel.series);
  fillBookSelect($("#bookSelect"), sel.series, sel.bookId);
  $("#wordsLink").href = hrefWithSelection("./words.html", sel);
  const cardsLink = $("#cardsLink");
  if (cardsLink) cardsLink.href = hrefWithSelection("./cards.html", sel);
  const reviewLink = $("#reviewLink");
  if (reviewLink) reviewLink.href = hrefWithSelection("./review.html", sel);
  const notebookLink = $("#notebookLink");
  if (notebookLink) notebookLink.href = hrefWithSelection("./notebook.html", sel);
  const openWords = $("#openWords");
  if (openWords) openWords.href = hrefWithSelection("./words.html", sel);
  document.title = `${sel.brand} — ${meta.short}`;

  const base = state.assetsBase;
  const [srtText, wordsData, tracks, config, transcript] = await Promise.all([
    fetch(`${base}book.srt`).then((r) => (r.ok ? r.text() : "")),
    fetch(`${base}words.json`).then((r) => (r.ok ? r.json() : { words: [] })),
    fetch(`${base}track_offsets.json`).then((r) => (r.ok ? r.json() : [])),
    fetch(`${base}audio_config.json`).then((r) => (r.ok ? r.json() : {})),
    fetch(`${base}transcript_segments.json`)
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null),
  ]);

  state.tracks = tracks;
  state.totalDuration =
    config.totalDuration ||
    tracks[tracks.length - 1]?.end ||
    0;
  state.mediaDuration = Number(config.mediaDuration) > 1 ? Number(config.mediaDuration) : 0;
  if (sel.series === "4000" || Number(config.unitCount) === 30) {
    state.unitCount = Number(config.unitCount) || 30;
    state.tracksPerUnit = Number(config.tracksPerUnit) || 2;
    state.introTracks = Number(config.introTracks) || 0;
  } else {
    state.unitCount = 16;
    state.tracksPerUnit = 5;
    state.introTracks = null;
  }

  // Prefer per-track playlist when tracks are available (accurate click-seek).
  // Mac pack ships only book.seekable.mp3 → bookAudio mode.
  const configuredDir = config.audioDir
    ? resolveAssetUrl(config.audioDir.endsWith("/") ? config.audioDir : config.audioDir + "/")
    : "";
  const guessedDir = resolveAssetUrl("../tracks/");
  let audioDir = "";
  if (configuredDir) {
    const probe = tracks[0]?.track || "Track01.mp3";
    const ok = await fetch(new URL(configuredDir + probe, location.href).href, { method: "HEAD" })
      .then((r) => r.ok)
      .catch(() => false);
    if (ok) audioDir = configuredDir;
  }
  if (!audioDir) {
    const probe = tracks[0]?.track || "Track01.mp3";
    const ok = await fetch(new URL(guessedDir + probe, location.href).href, { method: "HEAD" })
      .then((r) => r.ok)
      .catch(() => false);
    if (ok) audioDir = guessedDir;
  }

  state.audioDir = audioDir;
  if (audioDir) {
    state.bookAudio = null;
  } else {
    const rawBookAudio = config.bookAudio || "./book.seekable.mp3";
    state.bookAudio = resolveAssetUrl(rawBookAudio);
  }

  state.words = wordsData.words || [];
  state.wordsByUnit = new Map();
  for (const w of state.words) {
    if (!state.wordsByUnit.has(w.unit)) state.wordsByUnit.set(w.unit, new Map());
    const bucket = state.wordsByUnit.get(w.unit);
    const keys = [w.word, ...(w.aliases || [])];
    for (const raw of keys) {
      const key = String(raw || "").toLowerCase().trim();
      if (key) bucket.set(key, w);
    }
  }

  if (Array.isArray(transcript) && transcript.length) {
    state.cues = transcript
      .filter((c) => /[A-Za-z0-9\u4e00-\u9fff]/.test(c.text || ""))
      .map((c) => ({
        start: c.start,
        end: c.end,
        text: c.text,
        track: c.track,
      }));
    const deduped = [];
    for (const c of state.cues) {
      const prev = deduped[deduped.length - 1];
      if (
        prev &&
        prev.text.toLowerCase() === c.text.toLowerCase() &&
        c.start - prev.start < 3 &&
        c.text.split(/\s+/).length <= 3
      ) {
        prev.end = Math.max(prev.end, c.end);
        continue;
      }
      deduped.push({ ...c });
    }
    state.cues = deduped;
  } else if (srtText.trim()) {
    state.cues = parseSrt(srtText);
  } else {
    cueCurrent.textContent = "字幕生成中…识别完成后刷新页面即可。";
  }
  sanitizeCues();

  state.notebook = await loadNotebook();
  wordCard.hidden = true;
  buildUnits();
  renderUnitRail();
  renderCueList();
  saveNotebook();
  const savedTime = previous?.book === state.storeId ? Number(previous.seconds) : 0;
  if (savedTime > 0 && savedTime < state.totalDuration) {
    await seekAbsolute(savedTime, { play: false });
  } else {
    await loadTrack(0, 0, { play: false });
  }
  const saveTime = () => remember({ book: state.storeId, seconds: absoluteTime() });
  audio.ontimeupdate = saveTime;
  saveTime();
  updateChrome();
  syncCue(true);
}

async function boot() {
  bindUiOnce();
  await loadBook(readSelection());
}

boot().catch((err) => {
  console.error(err);
  cueCurrent.textContent = "加载失败：请从 web 目录的上级启动服务，或检查 books/bookN 资源。";
});
