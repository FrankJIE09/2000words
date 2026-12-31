import { rememberDeck, resumeDeck, restoreOrder } from "./resume.js";
import { study } from "./study-log.js";
let firstDeck = true;
import {
  bindStarButtons,
  loadStars,
  persistStars,
  nextStarCount,
  paintStarButtons,
  starButtonsHtml,
  starOf,
  starsAfterClick,
} from "./stars.js";
import {
  HINT_MAX,
  focusHintInputEnd,
  hintEditDraft,
  hintOf,
  loadHints,
  persistHints,
} from "./hints.js";
import { renderMarkdown } from "./markdown.js";
import { bindShiftStop } from "./audio-stop.js";
import { loadSentences, renderSentencePanelHtml, sentencesOf } from "./sentences.js";
import {
  SERIES_2000,
  SERIES_4000,
  apiQuery,
  assetsBase,
  booksMap,
  catalogFor,
  getImageVersion,
  hrefWithSelection,
  pageQuery,
  readSelection,
  rememberSelection,
  loadScenesFor,
  reloadImageBooks,
  sceneUrl,
  scenesUrl,
  setImageVersion,
  storeId,
} from "./catalog.js";

const $ = (sel) => document.querySelector(sel);
const MODE_KEY = "core2000_review_mode";
const FACE_KEY = "core2000_review_face";
const STAR_KEY = "core2000_review_star";
const AUTOPLAY_KEY = "core2000_review_autoplay";
const BOOKS_KEY = "core2000_review_books";

const state = {
  series: "2000",
  bookId: 1,
  storeId: "1",
  apiQuery: "book=1",
  pageQuery: "book=1",
  brand: "2000 Core",
  scenesUrl: "../scenes/book1.json",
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
  hints: {},
  sentences: {},
  hintEditing: false,
  hintEditId: "",
  hintDraft: "",
  hintOriginal: "",
  hintSaveTimer: 0,
  hintSaveGen: 0,
  clipStopAt: null,
  afterClip: null,
  playGen: 0,
  switching: false,
  uiBound: false,
  scenes: [],
  scenesByWord: new Map(),
  sceneSize: { width: 1280, height: 720 },
  sceneFallback: false,
  deck: [],
  index: 0,
  flipped: false,
  selectedBooks: [],
  books: {},
  bookCounts: {},
  activeBookKey: "",
  navSel: null,
  loadGen: 0,
};

const audio = $("#audio");
const zhAudio = $("#zhAudio");
const nbCount = $("#nbCount");
const cardsStatus = $("#cardsStatus");
const cardFlipper = $("#cardFlipper");
const cardFront = $("#cardFront");
const cardBack = $("#cardBack");
const cardsProgress = $("#cardsProgress");

function applySelection(sel) {
  state.series = sel.series;
  state.bookId = sel.bookId;
  state.storeId = sel.storeId;
  state.apiQuery = sel.apiQuery;
  state.pageQuery = sel.pageQuery;
  state.assetsBase = sel.assetsBase;
  state.brand = sel.brand;
  state.scenesUrl = sel.scenesUrl;
  document.body.dataset.series = sel.series;
  document.body.classList.toggle("series-4000", sel.series === "4000");
}

function packSel(series, bookId) {
  const meta = booksMap(series)[bookId];
  return {
    series,
    bookId,
    storeId: storeId(series, bookId),
    apiQuery: apiQuery(series, bookId),
    pageQuery: pageQuery(series, bookId),
    assetsBase: assetsBase(series, bookId),
    scenesUrl: scenesUrl(series, bookId),
    brand: catalogFor(series).brand,
    meta,
    is4000: series === SERIES_4000,
  };
}

function bookKey(series, bookId) {
  return `${series}-${bookId}`;
}

function allBookKeys() {
  const keys = [];
  for (const series of [SERIES_2000, SERIES_4000]) {
    for (const id of Object.keys(booksMap(series))) {
      keys.push(bookKey(series, Number(id)));
    }
  }
  return keys;
}

function parseBookKey(key) {
  const [series, raw] = String(key || "").split("-");
  const bookId = Number(raw);
  if ((series !== SERIES_2000 && series !== SERIES_4000) || !booksMap(series)[bookId]) return null;
  return { series, bookId, key: bookKey(series, bookId) };
}

function bookLabel(key) {
  const parsed = parseBookKey(key);
  if (!parsed) return key;
  const brand = parsed.series === SERIES_4000 ? "4000" : "2000";
  return `${brand} Book ${parsed.bookId}`;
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
        audio: { start: Number(start), end: Number(end) },
      };
    })
    .filter(Boolean);
}

function loadNotebookLocal(sel) {
  try {
    return notebookFromPayload(JSON.parse(localStorage.getItem(nbKey(sel.storeId)) || "[]"));
  } catch {
    return [];
  }
}

async function loadNotebook(sel) {
  const local = loadNotebookLocal(sel);
  try {
    const r = await fetch(`/api/notebook?${sel.apiQuery}`, { cache: "no-store" });
    if (r.ok) {
      const remote = notebookFromPayload(await r.json());
      if (remote.length) return remote;
      if (local.length) return local;
      return [];
    }
  } catch {
    // Static fallback when API is unavailable.
  }
  return local;
}

function currentMode() {
  if ($("#modeSelect").value === "hints") return "hints";
  return $("#modeSelect").value === "notebook" ? "notebook" : "all";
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

function starsForItem(item) {
  const book = item?.bookKey ? state.books[item.bookKey] : null;
  return book?.stars || state.stars;
}

function matchesStarFilter(item) {
  const want = starFilterCount();
  const id = item && typeof item === "object" ? item.id : item;
  const stars = item && typeof item === "object" ? starsForItem(item) : state.stars;
  return !want || starOf(stars, id) === want;
}

function starFilterEmptyText() {
  const filter = currentStarFilter();
  if (filter === "one") return "当前没有一星单词。按 Ctrl 可加星。";
  if (filter === "two") return "当前没有二星单词。按 Ctrl 可加星。";
  return "";
}

function currentFace() {
  return $("#faceSelect")?.value === "open" ? "open" : "flip";
}

function isOpenFace() {
  return currentFace() === "open";
}

function meaningHtml(item) {
  const zhText = item.zhFull || item.zh || "";
  const senses = Array.isArray(item.zhSenses) ? item.zhSenses.filter(Boolean) : [];
  return `
      ${zhText ? `<p class="card-zh">${escapeHtml(zhText)}</p>` : ""}
      ${senses.length ? `<ul class="card-senses">${senses.map((s) => `<li>${escapeHtml(s)}</li>`).join("")}</ul>` : ""}
      ${item.description ? `<p class="card-def">${escapeHtml(item.description)}</p>` : ""}
      ${item.example ? `<p class="card-ex">${escapeHtml(item.example)}</p>` : ""}
      ${item.nativeView ? `<div class="native-view"><p class="native-view-label">母语视角</p><p class="native-view-body">${escapeHtml(item.nativeView)}</p></div>` : ""}
      ${item.usageNote ? `<div class="usage-note"><p class="usage-note-label">用法提示</p><p class="usage-note-body">${escapeHtml(item.usageNote)}</p></div>` : ""}
  `;
}

let hintWriteQueue = Promise.resolve();

function enqueueHintWrite(task) {
  hintWriteQueue = hintWriteQueue.then(task, task);
  return hintWriteQueue;
}

function captureHintDraft() {
  if (!state.hintEditing) return;
  const input = document.querySelector("[data-hint-input]");
  if (input) state.hintDraft = input.value;
}

function clearHintSaveTimer() {
  if (!state.hintSaveTimer) return;
  clearTimeout(state.hintSaveTimer);
  state.hintSaveTimer = 0;
}

function setHintSaveStatus(text) {
  const node = document.querySelector("[data-hint-status]");
  if (node) node.textContent = text;
}

function cancelHintEdit() {
  clearHintSaveTimer();
  state.hintSaveGen += 1;
  state.hintEditing = false;
  state.hintEditId = "";
  state.hintDraft = "";
  state.hintOriginal = "";
}

function hintTextOf(value) {
  return String(value || "").replace(/\r\n/g, "\n").trim().slice(0, HINT_MAX);
}

function hintBagFor(item) {
  const book = item ? state.books[item.bookKey] : null;
  return { book, hints: { ...((book?.hints) || state.hints) } };
}

function applyHintTextTo(hints, item, text) {
  if (text) hints[item.id] = text;
  else delete hints[item.id];
}

function takeHintSnapshot() {
  if (!state.hintEditing) return null;
  captureHintDraft();
  const item = currentItem();
  const snapshot = item && item.id === state.hintEditId
    ? {
        item,
        text: hintTextOf(state.hintDraft),
        storeId: item.storeId || state.storeId,
        apiQuery: item.apiQuery || state.apiQuery,
      }
    : null;
  cancelHintEdit();
  return snapshot;
}

async function commitHintSnapshot(snapshot) {
  if (!snapshot) return;
  const { item, text } = snapshot;
  const { book, hints } = hintBagFor(item);
  applyHintTextTo(hints, item, text);
  if (book) book.hints = hints;
  const current = currentItem();
  if (!current || current.storeId === snapshot.storeId) state.hints = hints;
  return enqueueHintWrite(async () => {
    const saved = await persistHints(snapshot.storeId, (book?.hints) || hints, snapshot.apiQuery);
    if (book) book.hints = saved;
    const now = currentItem();
    if (!now || now.storeId === snapshot.storeId) state.hints = saved;
  });
}

function flushHintEdit() {
  const snapshot = takeHintSnapshot();
  if (!snapshot) return Promise.resolve();
  return commitHintSnapshot(snapshot);
}

function scheduleHintAutosave() {
  clearHintSaveTimer();
  setHintSaveStatus("保存中…");
  state.hintSaveTimer = setTimeout(() => {
    state.hintSaveTimer = 0;
    persistHintInPlace();
  }, 400);
}

async function persistHintInPlace() {
  if (!state.hintEditing) return;
  const item = currentItem();
  if (!item || item.id !== state.hintEditId) return;
  const editId = state.hintEditId;
  await activateItemBook(item);
  if (!state.hintEditing || state.hintEditId !== editId) return;
  captureHintDraft();
  const text = hintTextOf(state.hintDraft);
  const { book, hints } = hintBagFor(item);
  const current = hintTextOf(hintOf(hints, item.id));
  if (text === current) {
    setHintSaveStatus("已自动保存");
    return;
  }
  const gen = ++state.hintSaveGen;
  applyHintTextTo(hints, item, text);
  if (book) book.hints = hints;
  state.hints = hints;
  setHintSaveStatus("已自动保存");
  const storeId = item.storeId || state.storeId;
  const apiQuery = item.apiQuery || state.apiQuery;
  await enqueueHintWrite(async () => {
    if (gen !== state.hintSaveGen) return;
    const saved = await persistHints(storeId, (book?.hints) || hints, apiQuery);
    if (gen !== state.hintSaveGen) return;
    if (book) book.hints = saved;
    const now = currentItem();
    if (!now || now.storeId === storeId) state.hints = saved;
  });
}

function hintPanelHtml(item) {
  const raw = hintOf(state.hints, item.id);
  if (state.hintEditing && state.hintEditId === item.id) {
    const draft = state.hintDraft ?? raw;
    return `<div class="memory-hint editing" data-hint-panel>
      <div class="memory-hint-head">
        <p class="memory-hint-label">记忆提示</p>
        <span data-hint-status>支持 Markdown · 自动保存</span>
      </div>
      <textarea class="memory-hint-input" data-hint-input rows="5" maxlength="${HINT_MAX}" placeholder="写下联想、拆词或对比。支持 **粗体**、列表和链接。">${escapeHtml(draft)}</textarea>
      ${draft.trim() ? `<div class="memory-hint-body memory-hint-preview">${renderMarkdown(draft)}</div>` : ""}
      <div class="memory-hint-actions">
        <button type="button" class="btn primary" data-hint-save>完成</button>
        <button type="button" class="btn ghost" data-hint-cancel>取消</button>
      </div>
    </div>`;
  }
  if (raw) {
    return `<div class="memory-hint" data-hint-panel>
      <div class="memory-hint-head">
        <p class="memory-hint-label">记忆提示</p>
        <button type="button" class="btn ghost" data-hint-edit>编辑</button>
      </div>
      <div class="memory-hint-body">${renderMarkdown(raw)}</div>
    </div>`;
  }
  return `<div class="memory-hint empty" data-hint-panel>
    <button type="button" class="btn ghost" data-hint-edit>添加记忆提示</button>
  </div>`;
}

function bindHintPanel(root, item) {
  const panel = root.querySelector("[data-hint-panel]");
  if (!panel || !item) return;
  panel.addEventListener("click", (e) => {
    e.stopPropagation();
  });
  panel.querySelector("[data-hint-edit]")?.addEventListener("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    state.hintEditing = true;
    state.hintEditId = item.id;
    const raw = hintOf(state.hints, item.id);
    state.hintDraft = hintEditDraft(raw);
    state.hintOriginal = raw;
    renderCard({ play: false });
  });
  panel.querySelector("[data-hint-save]")?.addEventListener("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    saveCurrentHint();
  });
  panel.querySelector("[data-hint-cancel]")?.addEventListener("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    revertCurrentHint();
  });
  const input = panel.querySelector("[data-hint-input]");
  if (!input) return;
  input.addEventListener("click", (e) => e.stopPropagation());
  input.addEventListener("keydown", (e) => {
    e.stopPropagation();
    if (e.key === "Escape") {
      e.preventDefault();
      revertCurrentHint();
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      saveCurrentHint();
    }
  });
  input.addEventListener("input", () => {
    state.hintDraft = input.value;
    const preview = panel.querySelector(".memory-hint-preview");
    if (state.hintDraft.trim()) {
      if (preview) preview.innerHTML = renderMarkdown(state.hintDraft);
      else {
        const box = document.createElement("div");
        box.className = "memory-hint-body memory-hint-preview";
        box.innerHTML = renderMarkdown(state.hintDraft);
        input.insertAdjacentElement("afterend", box);
      }
    } else if (preview) {
      preview.remove();
    }
    scheduleHintAutosave();
  });
  input.addEventListener("blur", () => {
    clearHintSaveTimer();
    persistHintInPlace();
  });
  focusHintInputEnd(input, input.closest(".card-face"), "bottom");
}

function applyFaceChrome() {
  const open = isOpenFace();
  document.body.classList.toggle("is-open", open);
  const lead = $("#pageLead");
  const flipBtn = $("#flipBtn");
  if (lead) {
    lead.textContent = open
      ? "正面显示单词、配图和翻译。空格回到配图顶部，左右键换词，Shift 停止播放。"
      : "勾选要复习的册，打乱后正面只显示单词，翻面再看配图和意思。空格翻卡，左右键换词。Shift 停止播放。";
  }
  if (flipBtn) flipBtn.hidden = open;
  cardFlipper.setAttribute("aria-label", open ? "卡片" : "翻卡");
}

function autoPlayOn() {
  return $("#autoPlay").checked;
}

function sentencesForItem(item) {
  if (!item) return [];
  const book = item.bookKey ? state.books[item.bookKey] : null;
  const map = book?.sentences || state.sentences || {};
  return sentencesOf(map, item.id);
}

function updateSentencePanel(item) {
  const panel = $("#sentencePanel");
  if (!panel) return;
  if (!item) {
    panel.innerHTML = renderSentencePanelHtml({ hasCurrent: false });
    return;
  }
  panel.innerHTML = renderSentencePanelHtml({
    word: item.word,
    sentences: sentencesForItem(item),
    revealed: isOpenFace() || state.flipped,
    hasCurrent: true,
  });
}

function tagWord(word, sel) {
  return {
    ...word,
    series: sel.series,
    book: sel.bookId,
    bookKey: bookKey(sel.series, sel.bookId),
    storeId: sel.storeId,
    apiQuery: sel.apiQuery,
    assetsBase: sel.assetsBase,
  };
}

function selectedWordCount() {
  return state.selectedBooks.reduce((sum, key) => sum + (state.books[key]?.words.length || state.bookCounts[key] || 0), 0);
}

function selectedNotebookCount() {
  return state.selectedBooks.reduce((sum, key) => sum + (state.books[key]?.notebook.length || 0), 0);
}

function shuffleList(list) {
  const out = list.slice();
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

function readSavedBooks() {
  try {
    const raw = JSON.parse(localStorage.getItem(BOOKS_KEY) || "[]");
    return Array.isArray(raw) ? raw.map((key) => parseBookKey(key)?.key).filter(Boolean) : [];
  } catch {
    return [];
  }
}

function readInitialBooks() {
  const q = new URLSearchParams(location.search);
  const fromQuery = String(q.get("books") || "")
    .split(",")
    .map((key) => parseBookKey(key.trim())?.key)
    .filter(Boolean);
  if (fromQuery.length) return [...new Set(fromQuery)];
  if (q.get("book")) {
    const sel = readSelection();
    return [bookKey(sel.series, sel.bookId)];
  }
  const saved = readSavedBooks();
  if (saved.length) return saved;
  const sel = readSelection();
  return [bookKey(sel.series, sel.bookId)];
}

function persistSelectedBooks() {
  localStorage.setItem(BOOKS_KEY, JSON.stringify(state.selectedBooks));
  const url = new URL(location.href);
  url.searchParams.delete("series");
  url.searchParams.delete("book");
  if (state.selectedBooks.length) url.searchParams.set("books", state.selectedBooks.join(","));
  else url.searchParams.delete("books");
  history.replaceState(null, "", url);
}

function navSelection() {
  const first = parseBookKey(state.selectedBooks[0]);
  if (first) return packSel(first.series, first.bookId);
  return state.navSel || readSelection();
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
  return parts.join(" ");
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

function stopAllAudio() {
  state.playGen += 1;
  audio.pause();
  stopZhAudio();
  clearClipStop();
}

function playZh(item, gen) {
  if (gen !== state.playGen) return;
  const srcItem = lookupWord(item) || item;
  const rel = srcItem.zhAudio || item.zhAudio;
  const url = resolveAssetUrl(rel);
  if (!url) return;
  zhAudio.onended = null;
  zhAudio.onerror = null;
  zhAudio.src = url;
  const p = zhAudio.play();
  if (p && typeof p.catch === "function") p.catch(() => {});
}

async function playEnglish(item, { thenZh = false } = {}) {
  if (!item) return;
  const start = Number(item.audio?.start ?? item.start);
  const end = Number(item.audio?.end ?? item.end);
  if (!Number.isFinite(start) || !Number.isFinite(end)) return;
  const gen = ++state.playGen;
  stopZhAudio();
  state.clipStopAt = end;
  state.afterClip = thenZh ? () => playZh(item, gen) : null;
  await seekAbsolute(start + 0.04, { play: true, trackName: item.track || null });
}

async function playCurrent({ thenZh = false, zhOnly = false } = {}) {
  const item = currentItem();
  if (!item) return;
  await activateItemBook(item);
  if (zhOnly) {
    stopAllAudio();
    playZh(item, state.playGen);
    return;
  }
  playEnglish(item, { thenZh });
}

function sceneForWord(word, item = null) {
  const book = item?.bookKey ? state.books[item.bookKey] : null;
  const map = book?.scenesByWord || state.scenesByWord;
  return map.get(String(word || "").toLowerCase()) || null;
}

function sceneFallbackFor(item) {
  const book = item?.bookKey ? state.books[item.bookKey] : null;
  return Boolean(book ? book.sceneFallback : state.sceneFallback);
}

function sceneCatalogFor(item) {
  const book = item?.bookKey ? state.books[item.bookKey] : null;
  return {
    scenes: book?.scenes || state.scenes,
    sceneSize: book?.sceneSize || state.sceneSize,
  };
}

function sceneOrder(scene, item = null) {
  if (!scene) return Number.POSITIVE_INFINITY;
  const scenes = sceneCatalogFor(item).scenes;
  const index = scenes.indexOf(scene);
  return index >= 0 ? index : Number.POSITIVE_INFINITY;
}

function wordOrderInScene(scene, word) {
  if (!scene) return Number.POSITIVE_INFINITY;
  const needle = String(word || "").toLowerCase();
  const index = (scene.words || []).findIndex((w) => String(w).toLowerCase() === needle);
  return index >= 0 ? index : Number.POSITIVE_INFINITY;
}

function usesUnitGroupScenes(item) {
  return item?.bookKey === "4000-2" && getImageVersion() === "new";
}

function unitMateItems(item) {
  if (!item || !usesUnitGroupScenes(item)) return null;
  const book = item?.bookKey ? state.books[item.bookKey] : null;
  const orderWords = book?.words || state.words;
  const order = new Map(orderWords.map((w, i) => [String(w.word || "").toLowerCase(), i]));
  const mates = [];
  const seen = new Set();
  for (const row of state.deck) {
    if (row.bookKey !== item.bookKey) continue;
    if (Number(row.unit) !== Number(item.unit)) continue;
    const key = String(row.word || "").toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    mates.push(row);
  }
  mates.sort((a, b) => {
    const ia = order.get(String(a.word || "").toLowerCase());
    const ib = order.get(String(b.word || "").toLowerCase());
    return (ia ?? Number.POSITIVE_INFINITY) - (ib ?? Number.POSITIVE_INFINITY);
  });
  return mates;
}

function sceneMateItems(item) {
  const unitMates = unitMateItems(item);
  if (unitMates) return unitMates;
  const scene = sceneForWord(item?.word, item);
  if (!scene) return [];
  const mates = [];
  const seen = new Set();
  for (const row of state.deck) {
    if (row.bookKey !== item.bookKey) continue;
    const mateScene = sceneForWord(row.word, row);
    if (!mateScene || mateScene.id !== scene.id) continue;
    const key = String(row.word || "").toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    mates.push(row);
  }
  mates.sort((a, b) => wordOrderInScene(scene, a.word) - wordOrderInScene(scene, b.word));
  return mates;
}

function sceneWordsHtml(item) {
  const scene = sceneForWord(item?.word, item);
  if (!usesUnitGroupScenes(item) && (!scene || (scene.words || []).length < 2)) return "";
  const mates = sceneMateItems(item);
  if (mates.length < 2) return "";
  const current = String(item.word || "").toLowerCase();
  return `<div class="scene-words" data-scene-words>
    <div class="scene-word-chips">
      ${mates.map((row) => {
        const on = String(row.word || "").toLowerCase() === current;
        return `<button type="button" class="scene-word-chip${on ? " current" : ""}" data-scene-word="${escapeHtml(row.word)}" aria-current="${on ? "true" : "false"}">${escapeHtml(row.word)}</button>`;
      }).join("")}
    </div>
  </div>`;
}

function bindSceneWords(root) {
  const panel = root.querySelector("[data-scene-words]");
  if (!panel) return;
  panel.addEventListener("click", (e) => e.stopPropagation());
  panel.querySelectorAll("[data-scene-word]").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const word = String(btn.getAttribute("data-scene-word") || "").toLowerCase();
      const current = currentItem();
      const next = state.deck.findIndex((row) => (
        String(row.word || "").toLowerCase() === word
        && (!current?.bookKey || !row.bookKey || row.bookKey === current.bookKey)
      ));
      if (next >= 0 && next !== state.index) {
        showIndex(next, { keepFlipped: state.flipped });
      }
    });
  });
}

function highlightSvg(box, item = null, holeId = "sceneHole") {
  if (!box || box.length < 4) return "";
  const [x0, y0, x1, y1] = box;
  const w = Math.max(1, x1 - x0);
  const h = Math.max(1, y1 - y0);
  const size = sceneCatalogFor(item).sceneSize;
  const sw = size.width;
  const sh = size.height;
  return `<svg class="scene-highlight" viewBox="0 0 ${sw} ${sh}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
    <defs>
      <mask id="${holeId}">
        <rect x="0" y="0" width="${sw}" height="${sh}" fill="#fff" />
        <rect x="${x0}" y="${y0}" width="${w}" height="${h}" fill="#000" />
      </mask>
    </defs>
    <rect x="0" y="0" width="${sw}" height="${sh}" fill="rgba(12,18,16,0.38)" mask="url(#${holeId})" />
    <rect x="${x0}" y="${y0}" width="${w}" height="${h}" fill="none" stroke="#e0a45a" stroke-width="6" />
  </svg>`;
}

function sceneHtml(item, holeId = "sceneHole") {
  const scene = sceneForWord(item.word, item);
  if (!scene) {
    return `<div class="scene-fallback">
      <p class="scene-fallback-kicker">${escapeHtml(item.theme || `Unit ${item.unit || ""}`)}</p>
      <p class="scene-fallback-note">这一册暂无配图</p>
    </div>`;
  }
  const box = (scene.boxes || {})[item.word] || (scene.boxes || {})[String(item.word).toLowerCase()];
  return `<div class="scene-viewport">
    <img src="${escapeHtml(sceneUrl(scene.image))}" alt="${escapeHtml(scene.title || item.word)}" />
    ${highlightSvg(box, item, holeId)}
    <p class="scene-caption">${escapeHtml(scene.title || "")}</p>
  </div>`;
}

function sceneNoteHtml(item) {
  const scene = sceneForWord(item.word, item);
  if (!scene) return "";
  const notes = scene.notes || {};
  const note = String(notes[item.word] || notes[String(item.word || "").toLowerCase()] || "").trim();
  if (!note) return "";
  return `<p class="scene-note"><span class="scene-note-tag">图解</span>${escapeHtml(note)}</p>`;
}

function currentItem() {
  return state.deck[state.index] || null;
}

function syncFlipperHeight() {
  cardFlipper.style.minHeight = "";
  const height = state.flipped ? cardBack.scrollHeight : cardFront.offsetHeight;
  if (height) cardFlipper.style.minHeight = `${height}px`;
}

function deckProgressLabel() {
  if (!state.deck.length) return "";
  return `${state.index + 1} / ${state.deck.length}`;
}

function cardKickerHtml(kicker) {
  const progress = escapeHtml(deckProgressLabel());
  return `<div class="card-kicker-row">
      <p class="card-kicker">${kicker}</p>
      <p class="card-deck-progress" aria-label="当前进度">${progress}</p>
    </div>`;
}

function renderBookRange() {
  const fill = (root, series) => {
    if (!root) return;
    root.innerHTML = Object.keys(booksMap(series)).map((id) => {
      const key = bookKey(series, Number(id));
      const on = state.selectedBooks.includes(key);
      const count = state.books[key]?.words.length || state.bookCounts[key];
      const countLabel = count ? `${count} 词` : "…";
      return `<button type="button" class="book-tile${on ? " on" : ""}" data-book-key="${key}" aria-pressed="${on ? "true" : "false"}">
        <span class="book-tile-name">${escapeHtml(booksMap(series)[id].short)}</span>
        <span class="book-tile-count">${escapeHtml(countLabel)}</span>
      </button>`;
    }).join("");
  };
  fill($("#books2000"), SERIES_2000);
  fill($("#books4000"), SERIES_4000);
  const summary = $("#bookRangeSummary");
  if (!summary) return;
  if (!state.selectedBooks.length) {
    summary.textContent = "请至少选一册。";
    return;
  }
  const labels = state.selectedBooks.map(bookLabel).join("、");
  const words = selectedWordCount();
  summary.textContent = `已选 ${state.selectedBooks.length} 册：${labels} · ${words} 词`;
}

function collectSource() {
  const mode = currentMode();
  const source = [];
  for (const key of state.selectedBooks) {
    const book = state.books[key];
    if (!book) continue;
    if (mode === "notebook") {
      const byId = new Map(book.words.map((w) => [w.id, w]));
      for (const p of book.notebook) {
        const w = byId.get(p.id);
        source.push(w ? {
          ...w,
          start: w.audio?.start != null ? Number(w.audio.start) : p.start,
          end: w.audio?.end != null ? Number(w.audio.end) : p.end,
          audio: w.audio || p.audio,
        } : tagWord(p, book.sel));
      }
    } else {
      source.push(...(mode === "hints"
        ? book.words.filter((w) => hintOf(book.hints, w.id).trim() || starOf(book.stars, w.id) > 0)
        : book.words));
    }
  }
  return source;
}

function buildDeck({ shuffle = true } = {}) {
  let source = collectSource();
  if (starFilterCount()) source = source.filter((w) => matchesStarFilter(w));
  state.deck = shuffle ? shuffleList(source) : source;
  if (state.index >= state.deck.length) state.index = Math.max(0, state.deck.length - 1);
}

function renderCard({ play = false } = {}) {
  rememberDeck(state, null, true);
  captureHintDraft();
  const item = currentItem();
  const open = isOpenFace();
  applyFaceChrome();
  if (open) state.flipped = false;
  cardFlipper.classList.toggle("flipped", state.flipped);
  if (!item) {
    const empty = currentMode() === "hints"
      ? "当前筛选下没有带记忆提示或星标的单词。"
      : starFilterEmptyText()
      || "这一组还没有单词。可到单词表加入生词本，或改成「全部单元词」。";
    cardFront.innerHTML = `<div class="card-empty">${empty}</div>`;
    cardBack.innerHTML = cardFront.innerHTML;
    cardsProgress.textContent = "";
    updateSentencePanel(null);
    syncFlipperHeight();
    if (!state.selectedBooks.length) {
      cardsStatus.textContent = "请至少选一册。";
    } else if (starFilterCount()) {
      cardsStatus.textContent = starFilterEmptyText();
    } else {
      cardsStatus.textContent = currentMode() === "notebook"
        ? (selectedNotebookCount() ? "当前筛选下没有生词。" : "所选册的生词本是空的。可到单词表加入生词本。")
        : currentMode() === "hints" ? empty : "当前筛选下没有单词。";
    }
    return;
  }
  const bookBit = bookLabel(item.bookKey);
  const unitLabel = item.unit
    ? item.series === "4000"
      ? `Unit ${item.unit}`
      : `Unit ${item.unit}${item.part === 2 ? " 下" : item.part === 1 ? " 上" : ""}`
    : "";
  const kicker = escapeHtml([bookBit, unitLabel, item.theme].filter(Boolean).join(" · "));
  const stars = starButtonsHtml(starOf(starsForItem(item), item.id));
  const prompt = `
    <div class="card-copy">
      ${cardKickerHtml(kicker)}
      <div class="card-word-row">
        <h2 class="card-word">${escapeHtml(item.word)}</h2>
        ${stars}
      </div>
      <p class="card-ipa">${phoneticHtml(item)}</p>
      <p class="card-hint">点卡片看配图和意思 · 按 Ctrl 加星</p>
    </div>
  `;
  const answer = `
    ${sceneHtml(item, "sceneHoleBack")}
    ${sceneNoteHtml(item)}
    <div class="card-copy back-copy">
      ${cardKickerHtml(kicker)}
      <div class="card-word-row">
        <h2 class="card-word">${escapeHtml(item.word)}</h2>
        ${stars}
      </div>
      <p class="card-ipa">${phoneticHtml(item)}</p>
      ${sceneWordsHtml(item)}
      ${meaningHtml(item)}
      ${hintPanelHtml(item)}
      <p class="card-hint">${open ? "" : "点卡片翻回正面 · "}空格滚到配图顶部 · 左右键换词 · 按 Ctrl 加星</p>
    </div>
  `;
  cardFront.innerHTML = open ? answer : prompt;
  cardBack.innerHTML = open ? "" : answer;
  const pickStar = (clicked) => setCurrentStars(starsAfterClick(starOf(state.stars, item.id), clicked));
  bindStarButtons(cardFront, pickStar);
  bindStarButtons(cardBack, pickStar);
  const answerFace = open ? cardFront : cardBack;
  bindSceneWords(answerFace);
  bindHintPanel(answerFace, item);
  const scene = sceneForWord(item.word, item);
  const mates = sceneMateItems(item);
  const mateIndex = mates.findIndex((row) => String(row.word || "").toLowerCase() === String(item.word || "").toLowerCase());
  const box = scene ? ((scene.boxes || {})[item.word] || (scene.boxes || {})[String(item.word).toLowerCase()]) : null;
  if (state.flipped || open) {
    const samePicture = mates.length >= 2 ? ` · ${usesUnitGroupScenes(item) ? "同单元" : "同一张图"} ${Math.max(1, mateIndex + 1)} / ${mates.length}` : "";
    const fallbackNote = sceneFallbackFor(item) ? " · 新图尚未生成，暂用旧图" : "";
    cardsStatus.textContent = scene
      ? `${scene.title}${samePicture}${box ? " · 黄框标出当前词" : ""}${fallbackNote}。`
      : "这一册还没有场景图，先用单词和音标记。";
  } else {
    cardsStatus.textContent = "正面只显示单词。点卡片或按空格看配图和意思。";
  }
  cardsProgress.textContent = deckProgressLabel();
  updateSentencePanel(item);
  syncFlipperHeight();
  study.setContext({
    page: "review",
    series: item.series || state.series,
    bookId: item.book || item.bookId || state.bookId,
    unit: item.unit,
    word: item.word,
    id: item.id,
    index: state.index + 1,
    total: state.deck.length,
  });
  study.seeWord(item, {
    page: "review",
    series: item.series || state.series,
    bookId: item.book || item.bookId || state.bookId,
  });
  if (play && autoPlayOn()) {
    if (open) playCurrent({ thenZh: true });
    else if (state.flipped) playCurrent({ zhOnly: true });
    else playCurrent();
  }
}

async function showIndex(nextIndex, { play = true, keepFlipped = false } = {}) {
  if (!state.deck.length) {
    state.index = 0;
    state.flipped = false;
    flushHintEdit();
    renderCard();
    return;
  }
  const n = state.deck.length;
  state.index = ((nextIndex % n) + n) % n;
  flushHintEdit();
  state.flipped = keepFlipped && !isOpenFace();
  stopAllAudio();
  await activateItemBook(currentItem());
  renderCard({ play });
  if (state.flipped) scrollSceneToStudyPosition();
}

function flipCard() {
  if (!currentItem() || isOpenFace()) return;
  if (state.hintEditing) persistHintInPlace();
  state.flipped = !state.flipped;
  stopAllAudio();
  renderCard({ play: autoPlayOn() });
  if (state.flipped) scrollSceneToStudyPosition();
}

function sceneAnchor() {
  return (
    (isOpenFace() ? cardFront : cardBack).querySelector(".scene-viewport, .scene-fallback") ||
    document.querySelector("#cardContainer")
  );
}

const SCENE_TOP_GAP = 2;

function sceneStudyOffset() {
  const scene = sceneAnchor();
  if (!scene) return SCENE_TOP_GAP;
  return scene.getBoundingClientRect().top;
}

function maxScrollY() {
  return Math.max(0, document.documentElement.scrollHeight - window.innerHeight);
}

function sceneStudyScrollTop() {
  const scene = sceneAnchor();
  if (!scene) return window.scrollY;
  const desired = scene.getBoundingClientRect().top + window.scrollY - SCENE_TOP_GAP;
  return Math.max(0, Math.min(maxScrollY(), desired));
}

function sceneIsAtStudyPosition() {
  if (Math.abs(sceneStudyOffset() - SCENE_TOP_GAP) <= 2) return true;
  return Math.abs(window.scrollY - sceneStudyScrollTop()) <= 2;
}

function scrollSceneToStudyPosition() {
  window.scrollTo({ top: sceneStudyScrollTop(), behavior: "auto" });
}

function handleSpaceKey() {
  if (isOpenFace()) {
    scrollSceneToStudyPosition();
    return;
  }
  if (!state.flipped) {
    flipCard();
    return;
  }
  if (!sceneIsAtStudyPosition()) {
    scrollSceneToStudyPosition();
    return;
  }
  flipCard();
}

async function setCurrentStars(next) {
  const item = currentItem();
  if (!item) return;
  await activateItemBook(item);
  const book = state.books[item.bookKey];
  const stars = book?.stars || state.stars;
  const n = Math.max(0, Math.min(2, Number(next) || 0));
  if (n) stars[item.id] = n;
  else delete stars[item.id];
  if (book) book.stars = stars;
  state.stars = stars;
  await persistStars(item.storeId || state.storeId, stars, item.apiQuery || state.apiQuery);
  if (starFilterCount() && !matchesStarFilter(item)) {
    await rebuildDeck({ play: true });
    return;
  }
  const count = starOf(stars, item.id);
  paintStarButtons(cardFront, count);
  paintStarButtons(cardBack, count);
}

async function cycleCurrentStars() {
  const item = currentItem();
  if (!item) return;
  await setCurrentStars(nextStarCount(starOf(starsForItem(item), item.id)));
}

async function saveCurrentHint() {
  if (!state.hintEditing) return;
  clearHintSaveTimer();
  await persistHintInPlace();
  cancelHintEdit();
  renderCard({ play: false });
}

async function revertCurrentHint() {
  if (!state.hintEditing) return;
  const item = currentItem();
  const original = hintTextOf(state.hintOriginal);
  const snapshot = item && item.id === state.hintEditId
    ? {
        item,
        text: original,
        storeId: item.storeId || state.storeId,
        apiQuery: item.apiQuery || state.apiQuery,
      }
    : null;
  cancelHintEdit();
  if (snapshot) await commitHintSnapshot(snapshot);
  renderCard({ play: false });
}

async function rebuildDeck({ play = true, shuffle = true } = {}) {
  const restoring = firstDeck && resumeDeck(state, null);
  firstDeck = false;
  buildDeck({ shuffle });
  flushHintEdit();
  state.index = 0;
  if (restoring) {
    restoreOrder(state);
    play = false;
  }
  state.flipped = false;
  stopAllAudio();
  await activateItemBook(currentItem());
  renderCard({ play: play && autoPlayOn() && Boolean(currentItem()) });
}

async function probeAudio(sel, tracks, config) {
  const configuredDir = config.audioDir
    ? sel.assetsBase + String(config.audioDir).replace(/^\.\//, "").replace(/\/?$/, "/")
    : "";
  const guessedDir = sel.assetsBase + "../tracks/";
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
  return {
    audioDir,
    bookAudio: audioDir ? null : sel.assetsBase + String(config.bookAudio || "./book.seekable.mp3").replace(/^\.\//, ""),
    totalDuration: config.totalDuration || tracks[tracks.length - 1]?.end || 0,
    mediaDuration: Number(config.mediaDuration) > 1 ? Number(config.mediaDuration) : 0,
  };
}

async function loadOneBook(key) {
  if (state.books[key]?.ready) return state.books[key];
  const parsed = parseBookKey(key);
  if (!parsed) return null;
  const sel = packSel(parsed.series, parsed.bookId);
  const base = sel.assetsBase;
  const [vocab, tracks, config, scenePack, notebook, stars, hints, sentences] = await Promise.all([
    fetch(`${base}vocab.json`).then((r) => (r.ok ? r.json() : { words: [] })),
    fetch(`${base}track_offsets.json`).then((r) => (r.ok ? r.json() : [])),
    fetch(`${base}audio_config.json`).then((r) => (r.ok ? r.json() : {})),
    loadScenesFor(sel),
    loadNotebook(sel),
    loadStars(sel.storeId, sel.apiQuery),
    loadHints(sel.storeId, sel.apiQuery),
    loadSentences(key),
  ]);
  const words = (vocab.words || []).filter((w) => w && w.word).map((w) => tagWord(w, sel));
  const audio = await probeAudio(sel, tracks, config);
  const book = {
    key,
    sel,
    ready: true,
    words,
    tracks,
    notebook: notebook.map((p) => tagWord(p, sel)),
    stars,
    hints,
    sentences: sentences || {},
    scenes: scenePack.scenes,
    scenesByWord: scenePack.scenesByWord,
    sceneSize: scenePack.sceneSize,
    sceneFallback: Boolean(scenePack.fallback),
    ...audio,
  };
  state.books[key] = book;
  state.bookCounts[key] = words.length;
  return book;
}

async function activateBook(key) {
  const book = state.books[key] || await loadOneBook(key);
  if (!book) return;
  const same = state.activeBookKey === key && Boolean(state.bookAudio || state.audioDir);
  applySelection(book.sel);
  state.words = book.words;
  state.tracks = book.tracks;
  state.audioDir = book.audioDir;
  state.bookAudio = book.bookAudio;
  state.totalDuration = book.totalDuration;
  state.mediaDuration = book.mediaDuration;
  state.notebook = book.notebook;
  state.stars = book.stars;
  state.hints = book.hints;
  state.sentences = book.sentences || {};
  state.scenes = book.scenes;
  state.scenesByWord = book.scenesByWord;
  state.sceneSize = book.sceneSize;
  state.sceneFallback = Boolean(book.sceneFallback);
  state.activeBookKey = key;
  if (!same) {
    audio.removeAttribute("src");
    audio.load();
    if (state.bookAudio) await ensureBookLoaded();
  }
}

async function activateItemBook(item) {
  if (!item?.bookKey) return;
  await activateBook(item.bookKey);
}

let imageSwitchGen = 0;

async function onImageVersionChange(value) {
  const gen = ++imageSwitchGen;
  const prevFlipped = state.flipped;
  setImageVersion(value);
  await flushHintEdit();
  if (gen !== imageSwitchGen) return;
  stopAllAudio();
  await reloadImageBooks(state.books, () => gen === imageSwitchGen);
  if (gen !== imageSwitchGen) return;
  const item = currentItem();
  await activateItemBook(item);
  if (gen !== imageSwitchGen) return;
  state.flipped = isOpenFace() ? false : prevFlipped;
  renderCard({ play: false });
  if (state.flipped) scrollSceneToStudyPosition();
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
    }
  });
  cardFlipper.addEventListener("click", (e) => {
    if (e.target.closest("[data-hint-panel], a, button, textarea, input, label")) return;
    flipCard();
  });
  $("#flipBtn").addEventListener("click", flipCard);
  $("#prevBtn").addEventListener("click", () => showIndex(state.index - 1));
  $("#nextBtn").addEventListener("click", () => showIndex(state.index + 1));
  $("#playEnBtn").addEventListener("click", () => playCurrent());
  $("#playZhBtn").addEventListener("click", () => playCurrent({ zhOnly: true }));
  $("#modeSelect").addEventListener("change", () => {
    localStorage.setItem(MODE_KEY, currentMode());
    rebuildDeck();
  });
  $("#faceSelect").addEventListener("change", () => {
    localStorage.setItem(FACE_KEY, currentFace());
    flushHintEdit();
    state.flipped = false;
    stopAllAudio();
    renderCard({ play: autoPlayOn() && Boolean(currentItem()) });
  });
  $("#starSelect").addEventListener("change", () => {
    localStorage.setItem(STAR_KEY, currentStarFilter());
    rebuildDeck();
  });
  const imageVersionSelect = $("#imageVersionSelect");
  if (imageVersionSelect) {
    imageVersionSelect.addEventListener("change", () => {
      onImageVersionChange(imageVersionSelect.value);
    });
  }
  $("#autoPlay").addEventListener("change", () => {
    localStorage.setItem(AUTOPLAY_KEY, autoPlayOn() ? "1" : "0");
  });
  $("#shuffleBtn").addEventListener("click", () => rebuildDeck({ shuffle: true }));
  $("#pick2000Btn").addEventListener("click", () => setSelectedBooks(allBookKeys().filter((key) => key.startsWith("2000-"))));
  $("#pick4000Btn").addEventListener("click", () => setSelectedBooks(allBookKeys().filter((key) => key.startsWith("4000-"))));
  $("#pickAllBtn").addEventListener("click", () => setSelectedBooks(allBookKeys()));
  document.querySelector(".book-range")?.addEventListener("click", (e) => {
    const tile = e.target.closest("[data-book-key]");
    if (!tile) return;
    toggleBook(tile.getAttribute("data-book-key"));
  });
  bindShiftStop(stopAllAudio);
  let ctrlAlone = false;
  document.addEventListener("keydown", (e) => {
    const tag = (e.target && e.target.tagName) || "";
    if (e.key === "Control") {
      if (!e.repeat) ctrlAlone = true;
      return;
    }
    if (e.ctrlKey || e.metaKey) {
      ctrlAlone = false;
      return;
    }
    if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;
    if (e.code === "Space") {
      e.preventDefault();
      handleSpaceKey();
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      showIndex(state.index - 1);
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      showIndex(state.index + 1);
    } else if (e.key === "e" || e.key === "E") {
      playCurrent();
    } else if (e.key === "z" || e.key === "Z") {
      playCurrent({ zhOnly: true });
    } else if (e.key === "1" || e.key === "2") {
      const item = currentItem();
      if (!item) return;
      setCurrentStars(starsAfterClick(starOf(starsForItem(item), item.id), Number(e.key)));
    } else if (e.key === "0") {
      setCurrentStars(0);
    }
  });
  document.addEventListener("keyup", (e) => {
    if (e.key !== "Control") return;
    const alone = ctrlAlone;
    ctrlAlone = false;
    if (!alone) return;
    const tag = (e.target && e.target.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA") return;
    e.preventDefault();
    cycleCurrentStars();
  });
}

function updateNavLinks() {
  const sel = navSelection();
  state.navSel = sel;
  rememberSelection(sel);
  const mixedSeries = new Set(state.selectedBooks.map((key) => parseBookKey(key)?.series).filter(Boolean)).size > 1;
  const brandMark = document.querySelector(".brand-mark");
  if (brandMark) brandMark.textContent = mixedSeries ? "2000 / 4000" : sel.brand;
  $("#brandSub").textContent = state.selectedBooks.length > 1
    ? `复习 · ${state.selectedBooks.length} 册`
    : `复习 · ${bookLabel(state.selectedBooks[0] || bookKey(sel.series, sel.bookId))}`;
  $("#pageTitle").textContent = "混册复习";
  $("#listenLink").href = hrefWithSelection("./index.html", sel);
  $("#wordsLink").href = hrefWithSelection("./words.html", sel);
  $("#cardsLink").href = hrefWithSelection("./cards.html", sel);
  const reviewLink = $("#reviewLink");
  if (reviewLink) reviewLink.href = `./review.html?books=${encodeURIComponent(state.selectedBooks.join(","))}`;
  $("#notebookLink").href = hrefWithSelection("./notebook.html", sel);
  document.title = mixedSeries ? "混册复习" : `${sel.brand} — 复习`;
}

async function setSelectedBooks(keys) {
  const next = [...new Set(keys.map((key) => parseBookKey(key)?.key).filter(Boolean))];
  if (!next.length) {
    renderBookRange();
    cardsStatus.textContent = "请至少选一册。";
    return;
  }
  state.selectedBooks = next;
  persistSelectedBooks();
  await loadSelectedBooks();
}

async function toggleBook(key) {
  const parsed = parseBookKey(key);
  if (!parsed) return;
  const has = state.selectedBooks.includes(parsed.key);
  if (has && state.selectedBooks.length === 1) {
    cardsStatus.textContent = "请至少选一册。";
    return;
  }
  const next = has
    ? state.selectedBooks.filter((item) => item !== parsed.key)
    : [...state.selectedBooks, parsed.key];
  await setSelectedBooks(next);
}

async function prefetchBookCounts() {
  await Promise.all(allBookKeys().map(async (key) => {
    if (state.bookCounts[key]) return;
    const parsed = parseBookKey(key);
    if (!parsed) return;
    const sel = packSel(parsed.series, parsed.bookId);
    try {
      const vocab = await fetch(`${sel.assetsBase}vocab.json`).then((r) => (r.ok ? r.json() : { words: [] }));
      state.bookCounts[key] = (vocab.words || []).filter((w) => w && w.word).length;
    } catch {
      state.bookCounts[key] = 0;
    }
  }));
  renderBookRange();
}

async function loadSelectedBooks() {
  const gen = ++state.loadGen;
  state.trackIndex = 0;
  state.index = 0;
  state.flipped = false;
  stopAllAudio();
  flushHintEdit();
  updateNavLinks();
  renderBookRange();
  cardsStatus.textContent = "正在加载所选册…";
  await Promise.all(state.selectedBooks.map((key) => loadOneBook(key)));
  if (gen !== state.loadGen) return;
  if (nbCount) nbCount.textContent = String(selectedNotebookCount());
  renderBookRange();
  await rebuildDeck({ play: true, shuffle: true });
}

document.addEventListener("word-search:select", (e) => {
  const target = e.detail.target;
  const index = state.deck.findIndex((row) =>
    row.bookKey === target.bookKey && String(row.id) === String(target.id)
  );
  if (index < 0) return;
  e.detail.handled = true;
  e.detail.promise = (async () => {
    await showIndex(index);
    scrollSceneToStudyPosition();
  })();
});

document.addEventListener("word-search:leave", (e) => {
  e.detail.promise = (async () => {
    await flushHintEdit();
    await hintWriteQueue;
    clearHintSaveTimer();
    stopAllAudio();
  })();
});

async function boot() {
  const savedMode = localStorage.getItem(MODE_KEY);
  if (["all", "notebook", "hints"].includes(savedMode)) $("#modeSelect").value = savedMode;
  else $("#modeSelect").value = "all";
  const savedFace = localStorage.getItem(FACE_KEY);
  if (savedFace === "open" || savedFace === "flip") $("#faceSelect").value = savedFace;
  const savedStar = localStorage.getItem(STAR_KEY);
  if (savedStar === "one" || savedStar === "two" || savedStar === "all") $("#starSelect").value = savedStar;
  applyFaceChrome();
  const savedAuto = localStorage.getItem(AUTOPLAY_KEY);
  if (savedAuto === "0") $("#autoPlay").checked = false;
  const imageVersionSelect = $("#imageVersionSelect");
  if (imageVersionSelect) imageVersionSelect.value = getImageVersion();
  state.selectedBooks = readInitialBooks();
  persistSelectedBooks();
  bindUiOnce();
  renderBookRange();
  prefetchBookCounts();
  await loadSelectedBooks();
}

boot().catch((err) => {
  console.error(err);
  cardsStatus.textContent = "加载失败：请从仓库根目录启动 serve.py，并确认 books/bookN/assets/vocab.json 存在。";
});
