import { remember } from "./resume.js";
import { study } from "./study-log.js";
remember({});
const $ = (sel) => document.querySelector(sel);

const state = {
  series: null,
  board: null,
  word: "",
};

function assetUrl(path) {
  return `../${String(path || "").replace(/^\/+/, "")}`;
}

function currentRootId() {
  const q = new URLSearchParams(location.search);
  return q.get("root") || "fuse";
}

function setRootQuery(rootId) {
  const url = new URL(location.href);
  url.searchParams.set("root", rootId);
  history.replaceState(null, "", url);
}

function fillRootSelect(series, rootId) {
  const select = $("#rootSelect");
  select.innerHTML = (series.boards || [])
    .map((board) => `<option value="${board.id}">${board.title}</option>`)
    .join("");
  select.value = rootId;
}

function renderWords(board) {
  const root = $("#rootsWords");
  root.innerHTML = (board.words || [])
    .map((item) => {
      const current = item.word === state.word ? " current" : "";
      return `<button type="button" class="roots-chip${current}" data-word="${item.word}">
        <strong>${item.word}</strong>
        <span>${item.ipa || ""}</span>
        <em>${item.gloss || ""}</em>
      </button>`;
    })
    .join("");
}

function renderDetail(board) {
  const box = $("#rootsDetail");
  const item = (board.words || []).find((row) => row.word === state.word);
  if (!item) {
    box.hidden = true;
    box.innerHTML = "";
    return;
  }
  box.hidden = false;
  study.setContext({
    page: "roots",
    series: "roots",
    bookId: 0,
    unit: 0,
    word: item.word,
    id: `root:${state.board?.id || ""}:${item.word}`,
  });
  study.seeWord(
    { id: `root:${state.board?.id || ""}:${item.word}`, word: item.word },
    { page: "roots", series: "roots", bookId: 0 }
  );
  box.innerHTML = `
    <img src="${assetUrl(item.image)}" alt="${item.word}" />
    <div>
      <p class="roots-kicker">${item.prefix || ""}</p>
      <h2>${item.word} <span>${item.ipa || ""}</span></h2>
      <p class="roots-gloss">${item.gloss || ""}</p>
      <p class="roots-link">${item.note || item.scene || ""}</p>
    </div>
  `;
}

function renderBoard(board) {
  state.board = board;
  document.title = `词根 — ${board.id}`;
  $("#brandSub").textContent = board.subtitle || "词根联想";
  $("#pageTitle").textContent = board.title;
  $("#pageLead").textContent = board.origin || "";
  const poster = $("#rootsPoster");
  poster.src = assetUrl(board.poster);
  poster.alt = `${board.title}总图`;
  if (!state.word || !(board.words || []).some((item) => item.word === state.word)) {
    state.word = board.words?.[0]?.word || "";
  }
  renderWords(board);
  renderDetail(board);
  $("#rootsStatus").textContent = `共 ${(board.words || []).length} 个同源词。点词看词根到这个词的联想。`;
}

async function loadSeries() {
  const res = await fetch("../roots/series.json");
  if (!res.ok) throw new Error("词根目录加载失败");
  return res.json();
}

async function boot() {
  try {
    const series = await loadSeries();
    state.series = series;
    const rootId = currentRootId();
    const board = (series.boards || []).find((item) => item.id === rootId) || series.boards?.[0];
    if (!board) throw new Error("还没有词根图");
    fillRootSelect(series, board.id);
    setRootQuery(board.id);
    renderBoard(board);
  } catch (err) {
    $("#rootsStatus").textContent = err.message || "加载失败";
  }
}

$("#rootSelect").addEventListener("change", (e) => {
  const board = (state.series?.boards || []).find((item) => item.id === e.target.value);
  if (!board) return;
  state.word = "";
  setRootQuery(board.id);
  renderBoard(board);
});

$("#rootsWords").addEventListener("click", (e) => {
  const btn = e.target.closest("[data-word]");
  if (!btn || !state.board) return;
  state.word = btn.dataset.word;
  renderWords(state.board);
  renderDetail(state.board);
  $("#rootsDetail").scrollIntoView({ behavior: "smooth", block: "nearest" });
});

boot();
