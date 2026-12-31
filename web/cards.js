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
  apiQuery,
  applyPageQuery,
  assetsBase,
  booksMap,
  catalogFor,
  fillBookSelect,
  fillSeriesSelect,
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
const MODE_KEY = "core2000_cards_mode";
const FACE_KEY = "core2000_cards_face";
const STAR_KEY = "core2000_cards_star";
const AUTOPLAY_KEY = "core2000_cards_autoplay";
const SORT_KEY = "core2000_cards_sort";
const ALL_KEY = "core2000_cards_all";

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
  hintTipSuppressAuto: false,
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
  allBooks: false,
  books: {},
  activeBookKey: "",
};

const audio = $("#audio");
const zhAudio = $("#zhAudio");
const nbCount = $("#nbCount");
const cardsStatus = $("#cardsStatus");
const cardFlipper = $("#cardFlipper");
const cardFront = $("#cardFront");
const cardBack = $("#cardBack");
const cardMedia = $("#cardMedia");
const cardsProgress = $("#cardsProgress");
const hintTip = $("#hintTip");
const hintTipToggle = $("#hintTipToggle");
const hintTipPanel = $("#hintTipPanel");
const hintTipClose = $("#hintTipClose");
const hintTipBody = $("#hintTipBody");
const hintTipWord = $("#hintTipWord");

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
    is4000: series === "4000",
  };
}

function bookKeyOf(series, bookId) {
  return `${series}-${bookId}`;
}

function seriesBookIds(series = state.series) {
  return Object.keys(booksMap(series)).map(Number);
}

function tagWord(word, sel) {
  return {
    ...word,
    bookKey: bookKeyOf(sel.series, sel.bookId),
    bookId: sel.bookId,
    series: sel.series,
    storeId: sel.storeId,
    apiQuery: sel.apiQuery,
    assetsBase: sel.assetsBase,
  };
}

function currentSort() {
  return $("#sortSelect")?.value === "random" ? "random" : "scene";
}

function shuffleInPlace(rows) {
  for (let i = rows.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [rows[i], rows[j]] = [rows[j], rows[i]];
  }
  return rows;
}

function applyCardsQuery(series, bookId, allBooks) {
  const url = new URL(location.href);
  if (series === "4000") url.searchParams.set("series", "4000");
  else url.searchParams.delete("series");
  url.searchParams.set("book", allBooks ? "all" : String(bookId));
  history.replaceState(null, "", url);
}

function rememberCardsScope(series, allBooks) {
  localStorage.setItem(`${ALL_KEY}_${series}`, allBooks ? "1" : "0");
}

function wantsAllBooks(series) {
  const q = new URLSearchParams(location.search);
  const querySeries = q.get("series") === "4000" ? "4000" : "2000";
  if (querySeries !== series) return localStorage.getItem(`${ALL_KEY}_${series}`) === "1";
  const raw = q.get("book");
  if (raw === "all") return true;
  if (raw && booksMap(series)[raw]) return false;
  return localStorage.getItem(`${ALL_KEY}_${series}`) === "1";
}

function starsForItem(item) {
  const book = item?.bookKey ? state.books[item.bookKey] : null;
  return book?.stars || state.stars;
}

function hintsForItem(item) {
  const book = item?.bookKey ? state.books[item.bookKey] : null;
  return book?.hints || state.hints;
}

function scenePackFor(item) {
  const book = item?.bookKey ? state.books[item.bookKey] : null;
  return book || state;
}

function sceneFallbackFor(item) {
  const book = item?.bookKey ? state.books[item.bookKey] : null;
  return Boolean(book ? book.sceneFallback : state.sceneFallback);
}

function sentencesForItem(item) {
  if (!item) return [];
  const book = item?.bookKey ? state.books[item.bookKey] : null;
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

function loadNotebookLocal(sel = null) {
  try {
    return notebookFromPayload(JSON.parse(localStorage.getItem(nbKey(sel?.storeId || state.storeId)) || "[]"));
  } catch {
    return [];
  }
}

async function loadNotebook(sel = null) {
  const local = loadNotebookLocal(sel);
  const query = sel?.apiQuery || state.apiQuery;
  try {
    const r = await fetch(`/api/notebook?${query}`, { cache: "no-store" });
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
  return $("#modeSelect").value === "all" ? "all" : "notebook";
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

function matchesStarFilter(item) {
  const want = starFilterCount();
  if (!want) return true;
  const row = typeof item === "string" ? { id: item } : item;
  return starOf(starsForItem(row), row.id) === want;
}

function hasHintOrStar(item, hints) {
  return Boolean(hintOf(hints, item.id).trim()) || starOf(starsForItem(item), item.id) > 0;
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

function applyHintText(item, text) {
  const hints = hintsForItem(item);
  if (text) hints[item.id] = text;
  else delete hints[item.id];
  const book = item?.bookKey ? state.books[item.bookKey] : null;
  if (book) book.hints = hints;
  if (!item?.storeId || item.storeId === state.storeId) state.hints = hints;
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
        bookKey: item.bookKey || state.activeBookKey,
      }
    : null;
  cancelHintEdit();
  return snapshot;
}

async function commitHintSnapshot(snapshot) {
  if (!snapshot) return;
  applyHintText(snapshot.item || { id: snapshot.id, bookKey: snapshot.bookKey, storeId: snapshot.storeId }, snapshot.text);
  const book = snapshot.bookKey ? state.books[snapshot.bookKey] : null;
  return enqueueHintWrite(async () => {
    const saved = await persistHints(snapshot.storeId, hintsForItem(snapshot.item || snapshot), snapshot.apiQuery);
    if (book) book.hints = saved;
    if (!snapshot.storeId || snapshot.storeId === state.storeId) state.hints = saved;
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
  captureHintDraft();
  const text = hintTextOf(state.hintDraft);
  const current = hintTextOf(hintOf(hintsForItem(item), item.id));
  if (text === current) {
    setHintSaveStatus("已自动保存");
    return;
  }
  const gen = ++state.hintSaveGen;
  applyHintText(item, text);
  setHintSaveStatus("已自动保存");
  const storeIdValue = item.storeId || state.storeId;
  const apiQueryValue = item.apiQuery || state.apiQuery;
  const book = item.bookKey ? state.books[item.bookKey] : null;
  await enqueueHintWrite(async () => {
    if (gen !== state.hintSaveGen) return;
    const saved = await persistHints(storeIdValue, hintsForItem(item), apiQueryValue);
    if (gen !== state.hintSaveGen) return;
    if (book) book.hints = saved;
    if (!item.storeId || item.storeId === state.storeId) state.hints = saved;
  });
}

function hintPanelHtml(item) {
  const raw = hintOf(hintsForItem(item), item.id);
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

function rawSetHintTipOpen(next) {
  if (!hintTip) return;
  hintTip.classList.toggle("is-open", next);
  if (hintTipPanel) hintTipPanel.inert = !next;
  if (hintTipToggle) {
    hintTipToggle.setAttribute("aria-expanded", String(next));
    hintTipToggle.setAttribute("aria-label", next ? "收起记忆提示" : "展开记忆提示");
  }
}

function setHintTipOpen(next) {
  if (!hintTip) return;
  const wasOpen = hintTip.classList.contains("is-open");
  if (next === wasOpen) return;
  if (!next && state.hintEditing) {
    state.hintTipSuppressAuto = true;
    clearHintSaveTimer();
    persistHintInPlace();
    cancelHintEdit();
    rawSetHintTipOpen(false);
    updateHintTip(currentItem());
    return;
  }
  rawSetHintTipOpen(next);
  if (next && !wasOpen) {
    state.hintTipSuppressAuto = false;
    setTimeout(maybeAutoEditHint, 0);
  }
}

function maybeAutoEditHint() {
  if (!hintTip || !hintTip.classList.contains("is-open")) return;
  if (state.hintTipSuppressAuto || state.hintEditing) return;
  const item = currentItem();
  if (!item) return;
  if (!(isOpenFace() || state.flipped)) return;
  if (hintOf(hintsForItem(item), item.id).trim()) return;
  state.hintEditing = true;
  state.hintEditId = item.id;
  state.hintDraft = "";
  state.hintOriginal = "";
  renderCard({ play: false });
  requestAnimationFrame(() => {
    const input = hintTipBody?.querySelector("[data-hint-input]");
    if (input) focusHintInputEnd(input, hintTipBody, "top");
  });
}

function syncHintTipBounds() {
  if (!hintTipPanel) return;
  const main = document.querySelector(".card-main");
  if (!main) return;
  const left = Math.max(8, Math.round(main.getBoundingClientRect().left));
  hintTipPanel.style.setProperty("--hint-tip-left", `${left}px`);
}

function updateHintTip(item) {
  syncHintTipBounds();
  if (!hintTipBody) return;
  if (hintTipWord) hintTipWord.textContent = "";
  if (!item) {
    hintTipBody.innerHTML = `<p class="hint-tip-empty">当前没有卡片。</p>`;
    return;
  }
  const revealed = isOpenFace() || state.flipped;
  if (!revealed) {
    hintTipBody.innerHTML = `<div class="hint-tip-locked">
      <span class="hint-tip-locked-mark" aria-hidden="true">?</span>
      <p class="hint-tip-locked-text">翻面后显示记忆提示</p>
    </div>`;
    return;
  }
  if (hintTipWord) hintTipWord.textContent = item.word || "";
  hintTipBody.innerHTML = hintPanelHtml(item);
  bindHintPanel(hintTipBody, item);
  setTimeout(maybeAutoEditHint, 0);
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
    const raw = hintOf(hintsForItem(item), item.id);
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
      setHintTipOpen(false);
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
  focusHintInputEnd(input, hintTipBody, "top");
}

function applyFaceChrome() {
  const open = isOpenFace();
  document.body.classList.toggle("is-open", open);
  const lead = $("#pageLead");
  const flipBtn = $("#flipBtn");
  if (lead) {
    const orderNote = currentSort() === "random" ? "当前按随机顺序。" : "同一张图的单词排在一起。";
    lead.textContent = open
      ? `正面直接显示翻译、释义和例句。${orderNote}空格滚到配图顶部，左右键换词。Shift 停止播放。`
      : `正面看图和单词，翻面看意思。${orderNote}空格滚到配图顶部，左右键换词。Shift 停止播放。`;
  }
  if (flipBtn) flipBtn.hidden = open;
  cardFlipper.setAttribute("aria-label", open ? "卡片" : "翻卡");
}

function currentUnit() {
  return Number($("#unitSelect").value) || 0;
}

function autoPlayOn() {
  return $("#autoPlay").checked;
}

function resolveAssetUrl(rel, item = null) {
  if (!rel) return null;
  if (/^https?:\/\//i.test(rel) || rel.startsWith("/")) return rel;
  const base = item?.assetsBase || state.assetsBase;
  if (rel.startsWith("./") || rel.startsWith("../")) {
    return base + rel.replace(/^\.\//, "");
  }
  return base + rel;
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
  const url = resolveAssetUrl(rel, srcItem);
  if (!url) return;
  zhAudio.onended = null;
  zhAudio.onerror = null;
  zhAudio.src = url;
  const p = zhAudio.play();
  if (p && typeof p.catch === "function") p.catch(() => {});
}

async function playEnglish(item, { thenZh = false } = {}) {
  if (!item) return;
  await activateItemBook(item);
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
  const pack = scenePackFor(item);
  return pack.scenesByWord.get(String(word || "").toLowerCase()) || null;
}

function sceneOrder(scene, item = null) {
  if (!scene) return Number.POSITIVE_INFINITY;
  const pack = scenePackFor(item);
  const index = pack.scenes.indexOf(scene);
  const local = index >= 0 ? index : Number.POSITIVE_INFINITY;
  if (!state.allBooks) return local;
  return (Number(item?.bookId) || 0) * 10000 + local;
}

function wordOrderInScene(scene, item) {
  if (!scene) return Number.POSITIVE_INFINITY;
  const needle = String(item.word || "").toLowerCase();
  const index = (scene.words || []).findIndex((w) => String(w).toLowerCase() === needle);
  if (index < 0) return Number.POSITIVE_INFINITY;
  return standaloneCards.has(item.id) ? scene.words.length + index : index;
}

function usesUnitGroupScenes(item) {
  const series = item?.series || state.series;
  const bookId = Number(item?.bookId ?? state.bookId);
  return series === "4000" && bookId === 2 && getImageVersion() === "new";
}

function unitMateItems(item) {
  if (!item || !usesUnitGroupScenes(item)) return null;
  const book = item.bookKey ? state.books[item.bookKey] : null;
  const orderWords = book?.words || state.words;
  const order = new Map(orderWords.map((w, i) => [String(w.word || "").toLowerCase(), i]));
  const mates = [];
  const seen = new Set();
  for (const row of state.deck) {
    if (item?.bookKey && row.bookKey && row.bookKey !== item.bookKey) continue;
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
    if (item?.bookKey && row.bookKey && row.bookKey !== item.bookKey) continue;
    const mateScene = sceneForWord(row.word, row);
    if (!mateScene || mateScene.id !== scene.id) continue;
    const key = String(row.word || "").toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    mates.push(row);
  }
  mates.sort((a, b) => wordOrderInScene(scene, a) - wordOrderInScene(scene, b));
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
  if (!root) return;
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
      if (next >= 0 && next !== state.index) showIndex(next);
    });
  });
}

function highlightSvg(box) {
  if (!box || box.length < 4) return "";
  const [x0, y0, x1, y1] = box;
  const w = Math.max(1, x1 - x0);
  const h = Math.max(1, y1 - y0);
  const sw = state.sceneSize.width;
  const sh = state.sceneSize.height;
  return `<svg class="scene-highlight" viewBox="0 0 ${sw} ${sh}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">
    <defs>
      <mask id="sceneHole">
        <rect x="0" y="0" width="${sw}" height="${sh}" fill="#fff" />
        <rect x="${x0}" y="${y0}" width="${w}" height="${h}" fill="#000" />
      </mask>
    </defs>
    <rect x="0" y="0" width="${sw}" height="${sh}" fill="rgba(12,18,16,0.38)" mask="url(#sceneHole)" />
    <rect x="${x0}" y="${y0}" width="${w}" height="${h}" fill="none" stroke="#e0a45a" stroke-width="6" />
  </svg>`;
}

const standaloneCards = new Set([
  "e4b1_u5p2_increase",
  "e4b1_u11p2_fact",
  "e4b3_u6p1_bump",
  "e4b4_u4p1_equal",
  "e4b5_u6p1_buzz",
  "e4b6_u4p2_fast",
  "e4b1_u1p1_august",
  "e4b1_u6p2_natural",
  "e4b1_u16p1_december",
  "e4b1_u16p2_january",
  "e4b2_u19p2_tongue",
  "e4b2_u21p1_gravity",
  "e4b3_u11p2_july",
  "e4b3_u15p1_diameter",
  "e4b3_u20p1_hail",
  "e4b3_u30p2_shoulder",
  "e4b5_u9p2_wage",
  "e4b5_u12p1_belly",
  "e4b5_u12p2_rescue",
  "e4b5_u20p1_calendar",
  "e4b6_u17p2_thigh",
]);

function sceneAllowsStandalone(item, scene = sceneForWord(item?.word, item)) {
  if (!standaloneCards.has(item?.id)) return false;
  return !scene?.image?.includes("-new/");
}

function bindStandaloneCard(item) {
  if (!sceneAllowsStandalone(item)) return;
  const button = cardMedia?.querySelector("[data-switch-scene]") || cardFront.querySelector("[data-switch-scene]");
  if (!button) return;
  const viewport = button.parentElement;
  const img = viewport.querySelector("img");
  const highlight = viewport.querySelector(".scene-highlight");
  const original = img.getAttribute("src");
  const title = img.alt;
  let single = false;
  function show(useSingle) {
    single = useSingle;
    img.alt = single ? item.word : title;
    if (highlight) highlight.style.display = single ? "none" : "";
    button.textContent = single ? "查看单元图" : "查看单词图";
    img.src = single ? sceneUrl(`scenes/standalone/${item.id}.png`) : original;
  }
  img.addEventListener("error", () => {
    if (!single) return;
    show(false);
    button.remove();
  });
  button.addEventListener("click", () => show(!single));
  show(true);
}

function sceneHtml(item) {
  const scene = sceneForWord(item.word, item);
  if (!scene) {
    return `<div class="scene-fallback">
      <p class="scene-fallback-kicker">${escapeHtml(item.theme || `Unit ${item.unit || ""}`)}</p>
      <p class="scene-fallback-note">这一册暂无配图</p>
    </div>`;
  }
  const box = (scene.boxes || {})[item.word] || (scene.boxes || {})[String(item.word).toLowerCase()];
  const pack = scenePackFor(item);
  const prevSize = state.sceneSize;
  state.sceneSize = pack.sceneSize || prevSize;
  const html = `<div class="scene-viewport">
    <img src="${escapeHtml(sceneUrl(scene.image))}" alt="${escapeHtml(scene.title || item.word)}" />
    ${highlightSvg(box)}
    ${sceneAllowsStandalone(item, scene)
      ? '<button type="button" class="scene-caption" data-switch-scene>查看单元图</button>'
      : `<p class="scene-caption">${escapeHtml(scene.title || "")}</p>`}
  </div>`;
  state.sceneSize = prevSize;
  return html;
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

function fillUnitSelect() {
  const select = $("#unitSelect");
  const keep = currentUnit();
  const units = [...new Set(state.words.map((w) => Number(w.unit) || 0).filter(Boolean))].sort((a, b) => a - b);
  select.innerHTML = `<option value="0">全部单元</option>` + units.map((u) => {
    const theme = state.allBooks ? "" : (state.words.find((w) => Number(w.unit) === u)?.theme || "");
    const label = theme ? `Unit ${u} · ${theme}` : `Unit ${u}`;
    return `<option value="${u}">${escapeHtml(label)}</option>`;
  }).join("");
  if ([...select.options].some((o) => Number(o.value) === keep)) select.value = String(keep);
  else select.value = "0";
}

function buildDeck() {
  const mode = currentMode();
  const unit = currentUnit();
  const byId = new Map(state.words.map((w) => [w.id, w]));
  let source;
  if (mode === "notebook") {
    source = state.notebook.map((p) => {
      const w = byId.get(p.id);
      if (!w) return p;
      return {
        ...w,
        start: w.audio?.start != null ? Number(w.audio.start) : p.start,
        end: w.audio?.end != null ? Number(w.audio.end) : p.end,
        audio: w.audio || p.audio,
      };
    });
  } else {
    source = state.words.slice();
  }
  if (mode === "hints") source = source.filter((w) => hasHintOrStar(w, hintsForItem(w)));
  if (unit) source = source.filter((w) => Number(w.unit) === unit);
  if (starFilterCount()) source = source.filter((w) => matchesStarFilter(w));
  source.sort((a, b) => {
    if (state.allBooks) {
      const bookDiff = Number(a.bookId) - Number(b.bookId);
      if (bookDiff && currentSort() !== "random") return bookDiff;
    }
    const sa = sceneForWord(a.word, a);
    const sb = sceneForWord(b.word, b);
    const sceneDiff = sceneOrder(sa, a) - sceneOrder(sb, b);
    if (sceneDiff) return sceneDiff;
    if (sa && sb) {
      const wordDiff = wordOrderInScene(sa, a) - wordOrderInScene(sb, b);
      if (wordDiff) return wordDiff;
    }
    const ua = Number(a.unit) - Number(b.unit);
    if (ua) return ua;
    const pa = Number(a.part || 1) - Number(b.part || 1);
    if (pa) return pa;
    return String(a.word).localeCompare(String(b.word));
  });
  if (currentSort() === "random") shuffleInPlace(source);
  state.deck = source;
  if (state.index >= state.deck.length) state.index = Math.max(0, state.deck.length - 1);
}

function renderCard({ play = false } = {}) {
  rememberDeck(state, $("#unitSelect"), currentSort() === "random");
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
    if (cardMedia) cardMedia.innerHTML = "";
    updateHintTip(null);
    cardFront.innerHTML = `<div class="card-empty">${empty}</div>`;
    cardBack.innerHTML = cardFront.innerHTML;
    cardsProgress.textContent = "";
    updateSentencePanel(null);
    if (starFilterCount()) {
      cardsStatus.textContent = starFilterEmptyText();
    } else {
      cardsStatus.textContent = currentMode() === "notebook"
        ? (state.notebook.length ? "当前筛选下没有生词。" : "生词本是空的。可到单词表加入生词本。")
        : currentMode() === "hints" ? empty : "当前筛选下没有单词。";
    }
    return;
  }
  const unitLabel = item.unit
    ? (item.series || state.series) === "4000"
      ? `Unit ${item.unit}`
      : `Unit ${item.unit}${item.part === 2 ? " 下" : item.part === 1 ? " 上" : ""}`
    : "";
  const bookLabel = state.allBooks && item.bookId ? `Book ${item.bookId}` : "";
  const kicker = escapeHtml([bookLabel, unitLabel, item.theme].filter(Boolean).join(" · "));
  const stars = starButtonsHtml(starOf(starsForItem(item), item.id));
  if (cardMedia) {
    cardMedia.innerHTML = `
      <div class="card-scene">${sceneHtml(item)}${sceneNoteHtml(item)}</div>
      <div class="card-media-meta">
        ${cardKickerHtml(kicker)}
        ${sceneWordsHtml(item)}
        <p class="card-hint">${open ? "空格翻卡 · 按 Ctrl 加星 · 左右键换词" : "点卡片看意思 · 空格翻卡 · 左右键换词 · 按 Ctrl 加星"}</p>
      </div>
    `;
  }
  cardFront.innerHTML = `
    <div class="card-copy">
      <div class="card-word-row">
        <h2 class="card-word">${escapeHtml(item.word)}</h2>
        ${stars}
      </div>
      <p class="card-ipa">${phoneticHtml(item)}</p>
      ${open ? meaningHtml(item) : ""}
    </div>
  `;
  cardBack.innerHTML = `
    <div class="card-copy back-copy">
      <div class="card-word-row">
        <h2 class="card-word">${escapeHtml(item.word)}</h2>
        ${stars}
      </div>
      <p class="card-ipa">${phoneticHtml(item)}</p>
      ${meaningHtml(item)}
    </div>
  `;
  const pickStar = (clicked) => setCurrentStars(starsAfterClick(starOf(starsForItem(item), item.id), clicked));
  bindStarButtons(cardFront, pickStar);
  bindStarButtons(cardBack, pickStar);
  bindSceneWords(cardMedia);
  bindStandaloneCard(item);
  updateHintTip(item);
  const scene = sceneForWord(item.word, item);
  const mates = sceneMateItems(item);
  const mateIndex = mates.findIndex((row) => String(row.word || "").toLowerCase() === String(item.word || "").toLowerCase());
  const box = scene ? ((scene.boxes || {})[item.word] || (scene.boxes || {})[String(item.word).toLowerCase()]) : null;
  const sameGroup = mates.length >= 2 ? ` · 同组词 ${Math.max(1, mateIndex + 1)} / ${mates.length}` : "";
  const fallbackNote = sceneFallbackFor(item) ? " · 新图尚未生成，暂用旧图" : "";
  cardsStatus.textContent = scene
    ? `${scene.title}${sameGroup}${box ? " · 单元图黄框标出当前词" : ""}${fallbackNote}。`
    : "这一册还没有场景图，先用单词和音标记。";
  cardsProgress.textContent = deckProgressLabel();
  updateSentencePanel(item);
  study.setContext({
    page: "cards",
    series: item.series || state.series,
    bookId: item.bookId || state.bookId,
    unit: item.unit,
    word: item.word,
    id: item.id,
    index: state.index + 1,
    total: state.deck.length,
  });
  study.seeWord(item, {
    page: "cards",
    series: item.series || state.series,
    bookId: item.bookId || state.bookId,
  });
  if (play && autoPlayOn()) {
    if (open) playCurrent({ thenZh: true });
    else if (state.flipped) playCurrent({ zhOnly: true });
    else playCurrent();
  }
}

function closeHintTipForWordChange() {
  if (!hintTip) return;
  state.hintTipSuppressAuto = true;
  if (hintTip.classList.contains("is-open")) rawSetHintTipOpen(false);
}

async function showIndex(nextIndex, { play = true } = {}) {
  flushHintEdit();
  closeHintTipForWordChange();
  if (!state.deck.length) {
    state.index = 0;
    state.flipped = false;
    renderCard();
    return;
  }
  const n = state.deck.length;
  state.index = ((nextIndex % n) + n) % n;
  state.flipped = false;
  stopAllAudio();
  await activateItemBook(currentItem());
  renderCard({ play });
  scrollSceneToStudyPosition();
}

function flipCard() {
  if (!currentItem() || isOpenFace()) return;
  if (state.hintEditing) persistHintInPlace();
  state.flipped = !state.flipped;
  stopAllAudio();
  renderCard({ play: autoPlayOn() });
}

function sceneAnchor() {
  return (
    document.querySelector("#cardMedia .scene-viewport") ||
    document.querySelector("#cardMedia .scene-fallback") ||
    document.querySelector(".card-front .scene-viewport") ||
    document.querySelector(".card-front .scene-fallback") ||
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
  const stars = starsForItem(item);
  const n = Math.max(0, Math.min(2, Number(next) || 0));
  if (n) stars[item.id] = n;
  else delete stars[item.id];
  const book = item.bookKey ? state.books[item.bookKey] : null;
  if (book) book.stars = stars;
  state.stars = stars;
  await persistStars(item.storeId || state.storeId, stars, item.apiQuery || state.apiQuery);
  if (starFilterCount() && !matchesStarFilter(item)) {
    rebuildDeck({ play: true });
    return;
  }
  paintStarButtons(cardFront, starOf(stars, item.id));
  paintStarButtons(cardBack, starOf(stars, item.id));
}

async function cycleCurrentStars() {
  const item = currentItem();
  if (!item) return;
  await setCurrentStars(nextStarCount(starOf(state.stars, item.id)));
}

async function saveCurrentHint() {
  if (!state.hintEditing) return;
  clearHintSaveTimer();
  await persistHintInPlace();
  state.hintTipSuppressAuto = true;
  cancelHintEdit();
  renderCard({ play: false });
}

async function revertCurrentHint() {
  if (!state.hintEditing) return;
  state.hintTipSuppressAuto = true;
  const item = currentItem();
  const original = hintTextOf(state.hintOriginal);
  if (item && item.id === state.hintEditId) applyHintText(item, original);
  cancelHintEdit();
  if (item) {
    const snapshot = {
      item,
      id: item.id,
      text: original,
      storeId: item.storeId || state.storeId,
      apiQuery: item.apiQuery || state.apiQuery,
      bookKey: item.bookKey || state.activeBookKey,
    };
    await commitHintSnapshot(snapshot);
  }
  renderCard({ play: false });
}

async function rebuildDeck({ play = true } = {}) {
  flushHintEdit();
  closeHintTipForWordChange();
  const restoring = firstDeck && resumeDeck(state, $("#unitSelect"));
  firstDeck = false;
  buildDeck();
  state.index = 0;
  if (restoring) {
    restoreOrder(state);
    play = false;
  }
  state.flipped = false;
  stopAllAudio();
  const shuffleBtn = $("#shuffleBtn");
  if (shuffleBtn) shuffleBtn.hidden = currentSort() !== "random";
  applyFaceChrome();
  await activateItemBook(currentItem());
  renderCard({ play: play && autoPlayOn() && Boolean(currentItem()) && !suppressSearchLoadPlay });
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

async function loadOneBook(sel) {
  const key = bookKeyOf(sel.series, sel.bookId);
  if (state.books[key]?.ready) return state.books[key];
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
  const audioPack = await probeAudio(sel, tracks, config);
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
    ...audioPack,
  };
  state.books[key] = book;
  return book;
}

async function activateBook(key) {
  const parsed = String(key || "").split("-");
  const series = parsed[0];
  const bookId = Number(parsed[1]);
  const book = state.books[key] || await loadOneBook(packSel(series, bookId));
  if (!book) return;
  const same = state.activeBookKey === key && Boolean(state.bookAudio || state.audioDir);
  applySelection(book.sel);
  state.tracks = book.tracks;
  state.audioDir = book.audioDir;
  state.bookAudio = book.bookAudio;
  state.totalDuration = book.totalDuration;
  state.mediaDuration = book.mediaDuration;
  state.stars = book.stars;
  state.hints = book.hints;
  state.sentences = book.sentences || {};
  state.scenes = book.scenes;
  state.scenesByWord = book.scenesByWord;
  state.sceneSize = book.sceneSize;
  state.sceneFallback = Boolean(book.sceneFallback);
  if (!state.allBooks) {
    state.words = book.words;
    state.notebook = book.notebook;
  }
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
  const prevItem = currentItem();
  const prevId = prevItem?.id;
  const prevBookKey = prevItem?.bookKey;
  const prevFlipped = state.flipped;
  setImageVersion(value);
  await flushHintEdit();
  if (gen !== imageSwitchGen) return;
  stopAllAudio();
  await reloadImageBooks(state.books, () => gen === imageSwitchGen);
  if (gen !== imageSwitchGen) return;
  buildDeck();
  if (prevId) {
    const idx = state.deck.findIndex((row) => row.id === prevId && (!prevBookKey || row.bookKey === prevBookKey));
    if (idx >= 0) state.index = idx;
    else state.index = Math.min(state.index, Math.max(0, state.deck.length - 1));
  } else {
    state.index = Math.min(state.index, Math.max(0, state.deck.length - 1));
  }
  state.flipped = isOpenFace() ? false : prevFlipped;
  await activateItemBook(currentItem());
  if (gen !== imageSwitchGen) return;
  renderCard({ play: false });
  if (state.flipped) scrollSceneToStudyPosition();
  if (nbCount) nbCount.textContent = String(state.notebook.length);
}

function mergedSeriesRows(series) {
  const words = [];
  const notebook = [];
  const sentences = {};
  for (const bookId of seriesBookIds(series)) {
    const book = state.books[bookKeyOf(series, bookId)];
    if (!book) continue;
    words.push(...book.words);
    notebook.push(...book.notebook);
    Object.assign(sentences, book.sentences || {});
  }
  return { words, notebook, sentences };
}

function fillCardsChrome(sel, { allBooks = false } = {}) {
  const brandMark = document.querySelector(".brand-mark");
  if (brandMark) brandMark.textContent = sel.brand;
  const short = allBooks ? "全部" : sel.meta.short;
  $("#brandSub").textContent = `翻卡 · ${short}`;
  fillSeriesSelect($("#seriesSelect"), sel.series);
  fillBookSelect($("#bookSelect"), sel.series, allBooks ? "all" : sel.bookId, { includeAll: true });
  $("#pageTitle").textContent = `${short} 翻卡`;
  const linkSel = allBooks ? packSel(sel.series, sel.bookId) : sel;
  $("#listenLink").href = hrefWithSelection("./index.html", linkSel);
  $("#wordsLink").href = hrefWithSelection("./words.html", linkSel);
  $("#cardsLink").href = `./cards.html?${allBooks ? `${sel.series === "4000" ? "series=4000&" : ""}book=all` : sel.pageQuery}`;
  const reviewLink = $("#reviewLink");
  if (reviewLink) reviewLink.href = hrefWithSelection("./review.html", linkSel);
  $("#notebookLink").href = hrefWithSelection("./notebook.html", linkSel);
  document.title = `${sel.brand} — ${short} 翻卡`;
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
  $("#unitSelect").addEventListener("change", () => rebuildDeck());
  $("#sortSelect")?.addEventListener("change", () => {
    localStorage.setItem(SORT_KEY, currentSort());
    rebuildDeck();
  });
  $("#shuffleBtn")?.addEventListener("click", () => {
    if (currentSort() !== "random") return;
    rebuildDeck();
  });
  $("#autoPlay").addEventListener("change", () => {
    localStorage.setItem(AUTOPLAY_KEY, autoPlayOn() ? "1" : "0");
  });
  const seriesSelect = $("#seriesSelect");
  if (seriesSelect) {
    seriesSelect.addEventListener("change", async (e) => {
      const series = e.target.value === "4000" ? "4000" : "2000";
      if (series === state.series) return;
      stopAllAudio();
      flushHintEdit();
      const books = booksMap(series);
      const savedKey = series === "4000" ? "eew4000_selected_book" : "core2000_selected_book";
      const saved = localStorage.getItem(savedKey);
      const bookId = saved && books[saved] ? Number(saved) : 1;
      if (state.allBooks) await loadSeriesAll(series, bookId);
      else {
        applyPageQuery(series, bookId);
        await loadBook(packSel(series, bookId));
      }
    });
  }
  $("#bookSelect").addEventListener("change", async (e) => {
    const raw = e.target.value;
    stopAllAudio();
    flushHintEdit();
    if (raw === "all") {
      await loadSeriesAll(state.series, state.bookId || 1);
      return;
    }
    const id = Number(raw);
    const books = booksMap(state.series);
    if (!books[id] || (!state.allBooks && id === state.bookId)) return;
    applyPageQuery(state.series, id);
    await loadBook(packSel(state.series, id));
  });
  if (hintTip && hintTipToggle) {
    window.addEventListener("resize", syncHintTipBounds);
    if (typeof ResizeObserver === "function") {
      const observer = new ResizeObserver(syncHintTipBounds);
      for (const node of [document.querySelector(".card-layout"), document.querySelector(".card-media"), document.querySelector(".card-main")]) {
        if (node) observer.observe(node);
      }
    }
    syncHintTipBounds();
    let closeTimer = 0;
    let pointerType = "";
    const cancelClose = () => {
      clearTimeout(closeTimer);
      closeTimer = 0;
    };
    hintTip.addEventListener("pointerenter", (e) => {
      if (e.pointerType === "mouse") cancelClose();
    });
    hintTipToggle.addEventListener("pointerenter", (e) => {
      if (e.pointerType !== "mouse") return;
      setHintTipOpen(true);
    });
    const scheduleClose = (e) => {
      if (e.pointerType !== "mouse") return;
      if (e.relatedTarget instanceof Node && hintTip.contains(e.relatedTarget)) return;
      cancelClose();
      closeTimer = setTimeout(() => {
        if (hintTipToggle.matches(":hover") || hintTipPanel?.matches(":hover")) return;
        closeTimer = 0;
        setHintTipOpen(false);
      }, 180);
    };
    hintTipToggle.addEventListener("pointerleave", scheduleClose);
    hintTipPanel?.addEventListener("pointerleave", scheduleClose);
    hintTip.addEventListener("pointerdown", (e) => {
      pointerType = e.pointerType;
    });
    hintTipToggle.addEventListener("click", (e) => {
      if (e.detail !== 0 && pointerType === "mouse") {
        setHintTipOpen(true);
        return;
      }
      setHintTipOpen(!hintTip.classList.contains("is-open"));
    });
    hintTipClose?.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      cancelClose();
      setHintTipOpen(false);
      if (e.detail === 0) hintTipToggle.focus();
    });
    document.addEventListener("pointerdown", (e) => {
      if (!hintTip.classList.contains("is-open")) return;
      if (hintTip.contains(e.target)) return;
      setHintTipOpen(false);
    });
  }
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
    if (e.key === "Escape" && hintTip?.classList.contains("is-open")) {
      e.preventDefault();
      setHintTipOpen(false);
      return;
    }
    if (e.target instanceof Element && e.target.closest(".hint-tip")) return;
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

async function loadBook(sel = readSelection()) {
  state.allBooks = false;
  rememberCardsScope(sel.series, false);
  applySelection(sel);
  rememberSelection(sel);
  applyCardsQuery(sel.series, sel.bookId, false);
  state.trackIndex = 0;
  state.index = 0;
  state.flipped = false;
  stopAllAudio();
  fillCardsChrome(sel, { allBooks: false });
  cardsStatus.textContent = "正在加载卡片…";
  const book = await loadOneBook(sel);
  await activateBook(book.key);
  cancelHintEdit();
  if (nbCount) nbCount.textContent = String(state.notebook.length);
  fillUnitSelect();
  if (!state.notebook.length && currentMode() === "notebook") {
    $("#modeSelect").value = "all";
  }
  await rebuildDeck({ play: true });
}

async function loadSeriesAll(series, fallbackBookId = 1) {
  state.allBooks = true;
  rememberCardsScope(series, true);
  const bookId = booksMap(series)[fallbackBookId] ? Number(fallbackBookId) : 1;
  const sel = packSel(series, bookId);
  applySelection(sel);
  applyCardsQuery(series, bookId, true);
  state.trackIndex = 0;
  state.index = 0;
  state.flipped = false;
  stopAllAudio();
  fillCardsChrome(sel, { allBooks: true });
  cardsStatus.textContent = "正在加载全部卡片…";
  await Promise.all(seriesBookIds(series).map((id) => loadOneBook(packSel(series, id))));
  const merged = mergedSeriesRows(series);
  state.words = merged.words;
  state.notebook = merged.notebook;
  state.sentences = merged.sentences;
  cancelHintEdit();
  if (nbCount) nbCount.textContent = String(state.notebook.length);
  fillUnitSelect();
  if (!state.notebook.length && currentMode() === "notebook") {
    $("#modeSelect").value = "all";
  }
  await rebuildDeck({ play: true });
}

let suppressSearchLoadPlay = Boolean(new URLSearchParams(location.search).get("find"));
let markCardsReady;
const cardsReady = new Promise((resolve) => { markCardsReady = resolve; });
let searchNavigation = Promise.resolve();

async function openSearchWord(target) {
  const key = bookKeyOf(target.series, target.bookId);
  await flushHintEdit();
  clearHintSaveTimer();

  const inScope = state.allBooks
    ? state.series === target.series && Boolean(state.books[key])
    : state.activeBookKey === key;
  if (!inScope) {
    stopAllAudio();
    const previous = suppressSearchLoadPlay;
    suppressSearchLoadPlay = true;
    try {
      await loadBook(packSel(target.series, target.bookId));
    } finally {
      suppressSearchLoadPlay = previous;
    }
  }

  const matches = (row) => row.bookKey === key && String(row.id) === String(target.id);
  let index = state.deck.findIndex(matches);
  if (index < 0) {
    const book = state.books[key];
    const word = book?.words.find(matches);
    if (!word) throw new Error("Search result not found");
    if ((currentMode() === "notebook" && !book.notebook.some(matches)) ||
        (currentMode() === "hints" &&
          !hintOf(book.hints, word.id).trim() &&
          starOf(book.stars || state.stars, word.id) <= 0)) {
      $("#modeSelect").value = "all";
    }
    if (currentUnit() && currentUnit() !== Number(word.unit)) {
      $("#unitSelect").value = "0";
    }
    if (!matchesStarFilter(word)) $("#starSelect").value = "all";
    buildDeck();
    index = state.deck.findIndex(matches);
    if (index < 0) {
      $("#modeSelect").value = "all";
      $("#unitSelect").value = "0";
      $("#starSelect").value = "all";
      buildDeck();
      index = state.deck.findIndex(matches);
    }
    if (index < 0) throw new Error("Search result not found");
  }
  await showIndex(index);
}

document.addEventListener("word-search:select", (e) => {
  e.detail.handled = true;
  const run = searchNavigation.then(async () => {
    await cardsReady;
    await openSearchWord(e.detail.target);
  });
  searchNavigation = run.catch(() => {});
  e.detail.promise = run;
});

async function boot() {
  const savedMode = localStorage.getItem(MODE_KEY);
  if (["all", "notebook", "hints"].includes(savedMode)) $("#modeSelect").value = savedMode;
  const savedFace = localStorage.getItem(FACE_KEY);
  if (savedFace === "open" || savedFace === "flip") $("#faceSelect").value = savedFace;
  const savedStar = localStorage.getItem(STAR_KEY);
  if (savedStar === "one" || savedStar === "two" || savedStar === "all") $("#starSelect").value = savedStar;
  const savedSort = localStorage.getItem(SORT_KEY);
  if (savedSort === "random" || savedSort === "scene") $("#sortSelect").value = savedSort;
  applyFaceChrome();
  const savedAuto = localStorage.getItem(AUTOPLAY_KEY);
  if (savedAuto === "0") $("#autoPlay").checked = false;
  const imageVersionSelect = $("#imageVersionSelect");
  if (imageVersionSelect) imageVersionSelect.value = getImageVersion();
  bindUiOnce();
  const sel = readSelection();
  if (wantsAllBooks(sel.series)) await loadSeriesAll(sel.series, sel.bookId);
  else await loadBook(sel);

  const url = new URL(location.href);
  const find = url.searchParams.get("find");
  suppressSearchLoadPlay = false;
  if (find) {
    url.searchParams.delete("find");
    history.replaceState(null, "", url);
    try {
      await openSearchWord({ series: sel.series, bookId: sel.bookId, id: find });
    } catch (err) {
      console.error(err);
      cardsStatus.textContent = "没有找到要打开的单词。";
    }
  }
}

boot().catch((err) => {
  console.error(err);
  cardsStatus.textContent = "加载失败：请从仓库根目录启动 serve.py，并确认 books/bookN/assets/vocab.json 存在。";
}).finally(() => markCardsReady());
