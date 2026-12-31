import { previous, remember } from "./resume.js";
import { fetchStaticJson, staticJsonPath } from "./static-fallback.js";
import { study } from "./study-log.js";
import {
  bindStarButtons,
  loadStars,
  persistStars,
  starButtonsHtml,
  starOf,
  starsAfterClick,
} from "./stars.js";
import { bindShiftStop } from "./audio-stop.js";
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
const PAGE = document.body.dataset.page || "words";
const STAR_KEY = "core2000_words_star";

const state = {
  series: "2000",
  bookId: 1,
  storeId: "1",
  apiQuery: "book=1",
  pageQuery: "book=1",
  brand: "2000 Core",
  assetsBase: "../books/book1/assets/",
  words: [],
  tracks: [],
  audioDir: "",
  bookAudio: null,
  totalDuration: 0,
  mediaDuration: 0,
  trackIndex: 0,
  notebook: [],
  stars: {},
  clipStopAt: null,
  afterClip: null,
  playGen: 0,
  switching: false,
  uiBound: false,
};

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
  if (railLabel) railLabel.textContent = sel.series === "4000" ? "Unit" : "Unit · 上下";
}

function isPlaceholderTheme(theme) {
  return !theme || /^unit\s*\d+$/i.test(String(theme).trim());
}

function resolvedTheme(vocabTheme, storedTheme) {
  if (!isPlaceholderTheme(vocabTheme)) return vocabTheme;
  if (!isPlaceholderTheme(storedTheme)) return storedTheme;
  return vocabTheme || storedTheme || "";
}

const audio = $("#audio");
const zhAudio = $("#zhAudio");
const nbCount = $("#nbCount");
const wordsRoot = $("#wordsRoot");
const wordsStatus = $("#wordsStatus");
const unitRailList = $("#unitRailList");

function nbKey(storeId = state.storeId) {
  return `core2000_notebook_words_v1_book${storeId}`;
}

function isBookMode() {
  return Boolean(state.bookAudio);
}

function readBookId() {
  return readSelection().bookId;
}

function notebookFromPayload(data) {
  const rows = Array.isArray(data) ? data : data?.words || [];
  return rows
    .map((p) => {
      const audioInfo = p.audio || {};
      const start = p.start ?? audioInfo.start;
      const end = p.end ?? audioInfo.end;
      const word = (p.word || "").trim();
      if (!word || start == null || end == null) return null;
      return {
        id: p.id || `w_${word}_${Number(start).toFixed(3)}`,
        word,
        description: p.description || "",
        example: p.example || "",
        zh: p.zh || "",
        zhAudio: p.zhAudio || "",
        phonetic: p.phonetic || p.phoneticUS || "",
        phoneticUS: p.phoneticUS || p.phonetic || "",
        phoneticUK: p.phoneticUK || "",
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
      phonetic: p.phoneticUS || p.phonetic || "",
      phoneticUS: p.phoneticUS || p.phonetic || "",
      phoneticUK: p.phoneticUK || "",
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

function isNotebookPage() {
  return PAGE === "notebook";
}

function saveNotebook() {
  localStorage.setItem(nbKey(), JSON.stringify(state.notebook));
  if (nbCount) nbCount.textContent = String(state.notebook.length);
  if (isNotebookPage()) renderWords();
  persistNotebook();
  markAddedButtons();
}

function fmt(sec) {
  if (!Number.isFinite(sec)) return "0:00";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

function resolveAssetUrl(rel) {
  if (!rel) return null;
  if (/^https?:\/\//i.test(rel) || rel.startsWith("/")) return rel;
  if (rel.startsWith("./") || rel.startsWith("../")) {
    return state.assetsBase + rel.replace(/^\.\//, "");
  }
  return state.assetsBase + rel;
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
  if (play) {
    const p = audio.play();
    if (p && typeof p.catch === "function") p.catch(() => {});
  }
}

function applyLocalSeek(t, localSec, { play = false } = {}) {
  const mediaDur = Number(audio.duration) > 0 ? audio.duration : t.duration;
  const clamped = Math.min(Math.max(0, localSec), Math.max(0, mediaDur - 0.05));
  state.switching = true;
  return waitForSeek(clamped, { timeoutMs: 350 }).then((ok) => {
    if (!ok && clamped > 0.8) return waitForSeek(clamped, { timeoutMs: 250 });
    return ok;
  }).then(() => {
    finishSeekUi({ play });
    return true;
  });
}

function applyBookSeek(absSec, { play = false } = {}) {
  const content = Math.min(Math.max(0, absSec), Math.max(0, state.totalDuration - 0.05));
  const mediaDur = bookMediaDuration();
  const mediaTarget = Math.min(Math.max(0, contentToMedia(content)), Math.max(0, mediaDur - 0.05));
  state.switching = true;
  return waitForSeek(mediaTarget, { timeoutMs: 350 }).then((ok) => {
    if (!ok && mediaTarget > 1) return waitForSeek(mediaTarget, { timeoutMs: 250 });
    return ok;
  }).then(() => {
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

function loadTrack(index, localSec = 0, { play = false } = {}) {
  if (isBookMode()) {
    const t = state.tracks[index];
    const abs = t ? t.start + localSec : localSec;
    return ensureBookLoaded().then(() => applyBookSeek(abs, { play }));
  }
  const t = state.tracks[index];
  if (!t) return Promise.resolve(false);
  const want = trackUrl(t.track);
  if (sameMediaUrl(audio.src, want) && audio.readyState >= 1) {
    state.trackIndex = index;
    return applyLocalSeek(t, localSec, { play });
  }
  state.switching = true;
  state.trackIndex = index;
  return new Promise((resolve) => {
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      applyLocalSeek(t, localSec, { play }).then(resolve);
    };
    audio.addEventListener("loadedmetadata", finish, { once: true });
    audio.addEventListener("canplay", finish, { once: true });
    audio.src = want;
    audio.load();
    setTimeout(() => {
      if (!done && audio.readyState >= 1) finish();
    }, 120);
  });
}

function seekAbsolute(absSec, { play = true, trackName = null } = {}) {
  const target = Math.min(Math.max(0, absSec), Math.max(0, state.totalDuration - 0.05));
  if (isBookMode()) {
    return ensureBookLoaded().then(() => applyBookSeek(target, { play }));
  }
  const idx = trackName ? findTrackIndexByName(trackName) : findTrackIndex(target);
  const t = state.tracks[idx];
  let local = target - t.start;
  local = Math.min(Math.max(0.02, local), Math.max(0.02, t.duration - 0.08));
  return loadTrack(idx, local, { play });
}

function clearClipStop() {
  state.clipStopAt = null;
  state.afterClip = null;
}

function escapeHtml(value) {
  return String(value || "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[ch]));
}

function phoneticHtml(item) {
  const us = item.phoneticUS || item.phonetic || "";
  const uk = item.phoneticUK || "";
  if (!us && !uk) return "";
  const parts = [];
  if (uk) parts.push(`<span class="vocab-phonetic"><span class="accent">英</span>${escapeHtml(uk)}</span>`);
  if (us) parts.push(`<span class="vocab-phonetic"><span class="accent">美</span>${escapeHtml(us)}</span>`);
  return ` ${parts.join(" ")}`;
}

function lookupWord(item) {
  if (!item) return null;
  return state.words.find((w) => w.id === item.id) || item;
}

function stopZhAudio() {
  zhAudio.pause();
  zhAudio.removeAttribute("src");
  zhAudio.load();
}

function stopPlayback() {
  state.playGen += 1;
  audio.pause();
  stopZhAudio();
  clearClipStop();
  clearPlayingMarks();
}

function clearPlayingMarks() {
  document.querySelectorAll(".vocab-item.playing").forEach((n) => n.classList.remove("playing"));
}

function playZhThenFinish(item, gen) {
  if (gen !== state.playGen) return;
  const srcItem = lookupWord(item) || item;
  const rel = srcItem.zhAudio || item.zhAudio;
  const url = resolveAssetUrl(rel);
  if (!url) {
    clearPlayingMarks();
    return;
  }
  const finish = () => {
    if (gen !== state.playGen) return;
    clearPlayingMarks();
  };
  zhAudio.onended = finish;
  zhAudio.onerror = finish;
  zhAudio.src = url;
  const p = zhAudio.play();
  if (p && typeof p.catch === "function") p.catch(finish);
}

async function playWord(item) {
  if (!item) return;
  study.setContext({
    page: PAGE,
    series: state.series,
    bookId: state.bookId,
    unit: item.unit,
    word: item.word,
    id: item.id,
  });
  study.seeWord(item, { page: PAGE, series: state.series, bookId: state.bookId });
  const start = Number(item.audio?.start ?? item.start);
  const end = Number(item.audio?.end ?? item.end);
  if (!Number.isFinite(start) || !Number.isFinite(end)) return;
  const gen = ++state.playGen;
  stopZhAudio();
  state.clipStopAt = end;
  state.afterClip = () => playZhThenFinish(item, gen);
  clearPlayingMarks();
  const card = wordsRoot.querySelector(`[data-id="${item.id}"]`);
  if (card) card.classList.add("playing");
  await seekAbsolute(start + 0.04, { play: true, trackName: item.track || null });
}

function partLabel(part) {
  return part === 2 ? "下" : "上";
}

function currentStarFilter() {
  const value = $("#starSelect")?.value;
  return value === "one" || value === "two" ? value : "all";
}

function starFilterCount() {
  const filter = currentStarFilter();
  if (filter === "one") return 1;
  if (filter === "two") return 2;
  return 0;
}

function matchesStarFilter(id) {
  const want = starFilterCount();
  return !want || starOf(state.stars, id) === want;
}

function groupedWords() {
  const source = isNotebookPage() ? state.notebook : state.words;
  const groups = [];
  const units = [...new Set(source.map((w) => Number(w.unit) || 0).filter(Boolean))].sort((a, b) => a - b);
  const splitParts = state.series !== "4000";
  for (const unit of units) {
    const parts = splitParts
      ? [...new Set(source.filter((w) => Number(w.unit) === unit).map((w) => Number(w.part || 1)))].sort(
          (a, b) => a - b
        )
      : [1];
    for (const part of parts) {
      let rows = splitParts
        ? source.filter((w) => Number(w.unit) === unit && Number(w.part || 1) === part)
        : source.filter((w) => Number(w.unit) === unit);
      if (starFilterCount()) rows = rows.filter((w) => matchesStarFilter(w.id));
      if (!rows.length) continue;
      groups.push({
        unit,
        part,
        theme: rows[0].theme || "",
        words: rows,
      });
    }
  }
  return groups;
}

function renderUnitRail() {
  unitRailList.innerHTML = "";
  for (const g of groupedWords()) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "unit-rail-item";
    btn.dataset.unit = String(g.unit);
    btn.dataset.part = String(g.part);
    const partText = state.series === "4000" ? "" : ` ${partLabel(g.part)}`;
    btn.title = `Unit ${g.unit}${partText}${g.theme ? ` · ${g.theme}` : ""}`;
    const label = state.series === "4000" ? "" : partLabel(g.part);
    btn.innerHTML = `<span class="num">${g.unit}${label}</span><span class="theme">${g.theme || `Unit ${g.unit}`}${label ? ` · ${label}` : ""}</span>`;
    btn.addEventListener("click", () => {
      const el = document.getElementById(state.series === "4000" ? `unit-${g.unit}` : `unit-${g.unit}-${g.part}`);
      if (el) el.scrollIntoView({ block: "start", behavior: "smooth" });
    });
    unitRailList.appendChild(btn);
  }
}

function markAddedButtons() {
  const ids = new Set(state.notebook.map((x) => x.id));
  wordsRoot.querySelectorAll(".vocab-item").forEach((card) => {
    const added = ids.has(card.dataset.id);
    card.classList.toggle("in-notebook", added);
    const btn = card.querySelector("[data-add]");
    if (btn) btn.textContent = added ? "已在生词本" : "加入生词本";
  });
}

function addWord(item) {
  if (!item) return;
  if (!state.notebook.some((x) => x.id === item.id)) {
    state.notebook.push({
      id: item.id,
      word: item.word,
      description: item.description || "",
      example: item.example || "",
      zh: item.zh || "",
      zhFull: item.zhFull || "",
      zhSenses: item.zhSenses || [],
      nativeView: item.nativeView || "",
      usageNote: item.usageNote || "",
      zhAudio: item.zhAudio || "",
      phonetic: item.phoneticUS || item.phonetic || "",
      phoneticUS: item.phoneticUS || item.phonetic || "",
      phoneticUK: item.phoneticUK || "",
      unit: item.unit,
      part: item.part,
      theme: item.theme || "",
      start: Number(item.audio.start),
      end: Number(item.audio.end),
      track: item.track || null,
    });
    saveNotebook();
  }
}

function removeWord(id) {
  state.notebook = state.notebook.filter((x) => x.id !== id);
  saveNotebook();
}

function renderWords() {
  study.setContext({ page: PAGE, series: state.series, bookId: state.bookId });
  const raw = ($("#wordSearch").value || "").trim();
  const q = raw.toLowerCase();
  wordsRoot.innerHTML = "";
  let shown = 0;
  const notebookPage = isNotebookPage();
  for (const g of groupedWords()) {
    const rows = g.words.filter((w) => {
      if (!q) return true;
      const blob = `${w.word} ${w.phoneticUS || w.phonetic || ""} ${w.phoneticUK || ""} ${w.description || ""} ${w.example || ""} ${w.zhFull || ""} ${w.nativeView || ""}`.toLowerCase();
      return blob.includes(q) || (w.zh || "").includes(raw) || (w.zhFull || "").includes(raw);
    });
    if (!rows.length) continue;
    shown += rows.length;
    const section = document.createElement("section");
    section.className = "unit-block";
    section.id = state.series === "4000" ? `unit-${g.unit}` : `unit-${g.unit}-${g.part}`;
    const partTitle = state.series === "4000" ? "" : ` ${partLabel(g.part)}`;
    const themeText = g.theme && !isPlaceholderTheme(g.theme) ? g.theme : "";
    section.innerHTML = `<header class="unit-block-head"><h2>Unit ${g.unit}${partTitle}</h2><p>${themeText ? `${themeText} · ` : ""}${rows.length} 词</p></header>`;
    const list = document.createElement("div");
    list.className = "vocab-list";
    for (const item of rows) {
      const card = document.createElement("article");
      card.className = "vocab-item";
      card.dataset.id = item.id;
      const zhText = item.zhFull || item.zh || "";
      const senses = Array.isArray(item.zhSenses) ? item.zhSenses.filter(Boolean) : [];
      card.innerHTML = `
        <div class="vocab-main">
          <div class="vocab-title-row">
            <h3>${escapeHtml(item.word)}${phoneticHtml(item)}</h3>
            ${starButtonsHtml(starOf(state.stars, item.id))}
          </div>
          ${zhText ? `<p class="vocab-zh">${escapeHtml(zhText)}</p>` : ""}
          ${senses.length ? `<ul class="vocab-senses">${senses.map((s) => `<li>${escapeHtml(s)}</li>`).join("")}</ul>` : ""}
          <p class="vocab-desc">${escapeHtml(item.description || "暂无描述")}</p>
          ${item.example ? `<p class="vocab-ex">${escapeHtml(item.example)}</p>` : ""}
          ${item.nativeView ? `<div class="native-view"><p class="native-view-label">母语视角</p><p class="native-view-body">${escapeHtml(item.nativeView)}</p></div>` : ""}
          ${item.usageNote ? `<div class="usage-note"><p class="usage-note-label">用法提示</p><p class="usage-note-body">${escapeHtml(item.usageNote)}</p></div>` : ""}
        </div>
        <div class="vocab-actions">
          <button type="button" class="btn ghost" data-play>播放</button>
          ${
            notebookPage
              ? `<button type="button" class="btn primary" data-remove>移除</button>`
              : `<button type="button" class="btn primary" data-add>加入生词本</button>`
          }
        </div>
      `;
      card.querySelector("[data-play]").addEventListener("click", () => playWord(item));
      card.addEventListener("click", () => {
        study.setContext({
          page: PAGE,
          series: state.series,
          bookId: state.bookId,
          unit: item.unit,
          word: item.word,
          id: item.id,
        });
        study.seeWord(item, { page: PAGE, series: state.series, bookId: state.bookId });
      });
      bindStarButtons(card, (clicked) => setWordStars(item.id, starsAfterClick(starOf(state.stars, item.id), clicked)));
      if (notebookPage) {
        card.querySelector("[data-remove]").addEventListener("click", () => removeWord(item.id));
      } else {
        card.querySelector("[data-add]").addEventListener("click", () => addWord(item));
      }
      list.appendChild(card);
    }
    section.appendChild(list);
    wordsRoot.appendChild(section);
  }
  if (notebookPage) {
    wordsStatus.textContent = state.notebook.length
      ? shown
        ? `共 ${state.notebook.length} 个生词，当前显示 ${shown} 个。点「播放」先听原声，再听中文。点星星加星标，最多两星。`
        : (starFilterCount() ? "没有匹配的星标生词。" : "没有匹配的生词。")
      : "还没有单词。到单词表里点「加入生词本」。";
  } else {
    wordsStatus.textContent = shown
      ? `共 ${state.words.length} 个单词，当前显示 ${shown} 个。点「播放」先听原声，再听中文。点星星加星标，最多两星。`
      : (starFilterCount() ? "没有匹配的星标单词。" : "没有匹配的单词。");
  }
  markAddedButtons();
}

async function setWordStars(id, next) {
  if (!id) return;
  const n = Math.max(0, Math.min(2, Number(next) || 0));
  if (n) state.stars[id] = n;
  else delete state.stars[id];
  await persistStars(state.storeId, state.stars, state.apiQuery);
  renderUnitRail();
  renderWords();
}

function exportNotebook() {
  const payload = { ...notebookPayload(), exportedAt: new Date().toISOString() };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `notebook-${state.series === "4000" ? "4000-" : ""}book${state.bookId}-${new Date().toISOString().slice(0, 10)}.json`;
  a.click();
  URL.revokeObjectURL(a.href);
}

function bindUiOnce() {
  if (state.uiBound) return;
  state.uiBound = true;
  audio.addEventListener("timeupdate", () => {
    if (state.switching) return;
    if (state.clipStopAt != null && absoluteTime() >= state.clipStopAt) {
      audio.pause();
      const next = state.afterClip;
      clearClipStop();
      if (next) next();
      else clearPlayingMarks();
    }
  });
  const clearNb = $("#clearNb");
  if (clearNb) {
    clearNb.addEventListener("click", () => {
      if (confirm("清空生词本？")) {
        state.notebook = [];
        saveNotebook();
      }
    });
  }
  const exportNb = $("#exportNb");
  if (exportNb) exportNb.addEventListener("click", exportNotebook);
  $("#wordSearch").addEventListener("input", renderWords);
  const starSelect = $("#starSelect");
  if (starSelect) {
    const savedStar = localStorage.getItem(STAR_KEY);
    if (savedStar === "one" || savedStar === "two" || savedStar === "all") starSelect.value = savedStar;
    starSelect.addEventListener("change", () => {
      localStorage.setItem(STAR_KEY, currentStarFilter());
      renderUnitRail();
      renderWords();
    });
  }
  bindShiftStop(stopPlayback);
  const seriesSelect = $("#seriesSelect");
  if (seriesSelect) {
    seriesSelect.addEventListener("change", async (e) => {
      const series = e.target.value === "4000" ? "4000" : "2000";
      if (series === state.series) return;
      stopPlayback();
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
    stopPlayback();
    applyPageQuery(state.series, id);
    await loadBook(readSelection());
  });
}

async function loadBook(sel = readSelection()) {
  applySelection(sel);
  rememberSelection(sel);
  applyPageQuery(sel.series, sel.bookId);
  state.words = [];
  state.trackIndex = 0;
  clearClipStop();
  audio.pause();
  stopZhAudio();
  state.playGen += 1;
  audio.removeAttribute("src");
  audio.load();

  const meta = sel.meta;
  const notebookPage = isNotebookPage();
  const brandMark = document.querySelector(".brand-mark");
  if (brandMark) brandMark.textContent = sel.brand;
  $("#brandSub").textContent = `${notebookPage ? "生词本" : "单词表"} · ${meta.short}`;
  fillSeriesSelect($("#seriesSelect"), sel.series);
  fillBookSelect($("#bookSelect"), sel.series, sel.bookId);
  $("#pageTitle").textContent = notebookPage ? `${meta.short} 生词本` : `${meta.short} 单元单词`;
  $("#listenLink").href = hrefWithSelection("./index.html", sel);
  const wordsLink = $("#wordsLink");
  if (wordsLink) wordsLink.href = hrefWithSelection("./words.html", sel);
  const cardsLink = $("#cardsLink");
  if (cardsLink) cardsLink.href = hrefWithSelection("./cards.html", sel);
  const reviewLink = $("#reviewLink");
  if (reviewLink) reviewLink.href = hrefWithSelection("./review.html", sel);
  const notebookLink = $("#notebookLink");
  if (notebookLink) notebookLink.href = hrefWithSelection("./notebook.html", sel);
  document.title = `${sel.brand} — ${meta.short} ${notebookPage ? "生词本" : "单词表"}`;
  wordsStatus.textContent = notebookPage ? "正在加载生词本…" : "正在加载单词…";

  const base = state.assetsBase;
  const [vocab, tracks, config] = await Promise.all([
    fetch(`${base}vocab.json`).then((r) => (r.ok ? r.json() : { words: [] })),
    fetch(`${base}track_offsets.json`).then((r) => (r.ok ? r.json() : [])),
    fetch(`${base}audio_config.json`).then((r) => (r.ok ? r.json() : {})),
  ]);

  state.tracks = tracks;
  state.totalDuration = config.totalDuration || tracks[tracks.length - 1]?.end || 0;
  state.mediaDuration = Number(config.mediaDuration) > 1 ? Number(config.mediaDuration) : 0;
  state.words = (vocab.words || []).filter((w) => w && w.word);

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
    state.bookAudio = resolveAssetUrl(config.bookAudio || "./book.seekable.mp3");
    await ensureBookLoaded();
  }

  state.notebook = await loadNotebook();
  state.stars = await loadStars(state.storeId, state.apiQuery);
  const byId = new Map(state.words.map((w) => [w.id, w]));
  state.notebook = state.notebook.map((p) => {
    const w = byId.get(p.id);
    if (!w) return p;
    return {
      ...p,
      word: p.word || w.word,
      description: p.description || w.description || "",
      example: p.example || w.example || "",
      zh: p.zh || w.zh || "",
      zhFull: w.zhFull || p.zhFull || "",
      zhSenses: w.zhSenses || p.zhSenses || [],
      nativeView: w.nativeView || p.nativeView || "",
      usageNote: w.usageNote || p.usageNote || "",
      zhAudio: p.zhAudio || w.zhAudio || "",
      phonetic: w.phoneticUS || w.phonetic || p.phoneticUS || p.phonetic || "",
      phoneticUS: w.phoneticUS || w.phonetic || p.phoneticUS || p.phonetic || "",
      phoneticUK: w.phoneticUK || p.phoneticUK || "",
      unit: p.unit || w.unit,
      part: p.part || w.part,
      theme: resolvedTheme(w.theme, p.theme),
      track: p.track || w.track || null,
      start: w.audio && w.audio.start != null ? Number(w.audio.start) : p.start,
      end: w.audio && w.audio.end != null ? Number(w.audio.end) : p.end,
    };
  });
  renderUnitRail();
  renderWords();
  saveNotebook();
}

async function boot() {
  bindUiOnce();
  await loadBook(readSelection());
  const search = $("#wordSearch");
  if (previous?.query && previous.book === state.storeId) {
    search.value = previous.query;
    renderWords();
  }
  if (previous?.book === state.storeId) window.scrollTo(0, previous.y || 0);
  const savePosition = () => remember({ book: state.storeId, query: search.value, y: window.scrollY });
  window.addEventListener("scroll", savePosition, { passive: true });
  document.addEventListener("input", savePosition);
  document.addEventListener("change", savePosition);
  savePosition();
}

boot().catch((err) => {
  console.error(err);
  wordsStatus.textContent = isNotebookPage()
    ? "加载失败：请从仓库根目录启动 serve.py，并确认 notebooks/bookN.json 存在。"
    : "加载失败：请从仓库根目录启动 serve.py，并确认 books/bookN/assets/vocab.json 存在。";
});
