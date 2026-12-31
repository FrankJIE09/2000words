export const SERIES_2000 = "2000";
export const SERIES_4000 = "4000";

const CATALOG = {
  [SERIES_2000]: {
    brand: "2000 Core",
    books: {
      1: { title: "2000 Core English Words 1", short: "Book 1" },
      2: { title: "2000 Core English Words 2", short: "Book 2" },
      3: { title: "2000 Core English Words 3", short: "Book 3" },
      4: { title: "2000 Core English Words 4", short: "Book 4" },
    },
  },
  [SERIES_4000]: {
    brand: "4000 Essential",
    books: {
      1: { title: "4000 Essential English Words 1", short: "Book 1" },
      2: { title: "4000 Essential English Words 2", short: "Book 2" },
      3: { title: "4000 Essential English Words 3", short: "Book 3" },
      4: { title: "4000 Essential English Words 4", short: "Book 4" },
      5: { title: "4000 Essential English Words 5", short: "Book 5" },
      6: { title: "4000 Essential English Words 6", short: "Book 6" },
    },
  },
};

export function catalogFor(series) {
  return CATALOG[series] || CATALOG[SERIES_2000];
}

export function booksMap(series) {
  return catalogFor(series).books;
}

function storageBookKey(series) {
  return series === SERIES_4000 ? "eew4000_selected_book" : "core2000_selected_book";
}

export function storeId(series, bookId) {
  return series === SERIES_4000 ? `4000-${bookId}` : String(bookId);
}

export function apiQuery(series, bookId) {
  return series === SERIES_4000 ? `series=4000&book=${bookId}` : `book=${bookId}`;
}

export function pageQuery(series, bookId) {
  return apiQuery(series, bookId);
}

export function assetsBase(series, bookId) {
  return series === SERIES_4000
    ? `../books/eew4000/book${bookId}/assets/`
    : `../books/book${bookId}/assets/`;
}

export const IMAGE_VERSION_KEY = "eew4000_image_version_books_1_4";
export const IMAGE_VERSION_NEW = "new";
export const IMAGE_VERSION_OLD = "old";

function normalizeImageVersion(value) {
  return value === IMAGE_VERSION_OLD ? IMAGE_VERSION_OLD : IMAGE_VERSION_NEW;
}

export function getImageVersion() {
  try {
    const q = new URLSearchParams(location.search).get("img");
    if (q === IMAGE_VERSION_OLD || q === IMAGE_VERSION_NEW) return q;
  } catch {
    // location may be unavailable outside the browser.
  }
  try {
    return normalizeImageVersion(localStorage.getItem(IMAGE_VERSION_KEY));
  } catch {
    return IMAGE_VERSION_NEW;
  }
}

export function setImageVersion(value) {
  const version = normalizeImageVersion(value);
  try {
    localStorage.setItem(IMAGE_VERSION_KEY, version);
  } catch {
    // Storage may be disabled in private browsing.
  }
  try {
    const url = new URL(location.href);
    if (url.searchParams.has("img")) {
      url.searchParams.set("img", version);
      history.replaceState(null, "", url);
    }
  } catch {
    // Ignore URL updates outside a browser context.
  }
  return version;
}

export function isImageSwitchable(series, bookId) {
  return series === SERIES_4000 && [1, 2, 3, 4].includes(Number(bookId));
}

export function oldScenesUrl(series, bookId) {
  return series === SERIES_4000
    ? `../scenes/eew4000-book${bookId}.json`
    : `../scenes/book${bookId}.json`;
}

export function scenesUrl(series, bookId, version = getImageVersion()) {
  if (isImageSwitchable(series, bookId) && normalizeImageVersion(version) === IMAGE_VERSION_NEW) {
    return `../scenes/eew4000-book${bookId}-new.json`;
  }
  return oldScenesUrl(series, bookId);
}

export function readSelection() {
  const q = new URLSearchParams(location.search);
  const series = q.get("series") === SERIES_4000 ? SERIES_4000 : SERIES_2000;
  const books = booksMap(series);
  const raw = q.get("book");
  if (raw && books[raw]) {
    return pack(series, Number(raw));
  }
  const saved = localStorage.getItem(storageBookKey(series));
  if (saved && books[saved]) {
    return pack(series, Number(saved));
  }
  return pack(series, 1);
}

function pack(series, bookId) {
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

export function rememberSelection(sel) {
  localStorage.setItem(storageBookKey(sel.series), String(sel.bookId));
}

export function fillSeriesSelect(select, series) {
  if (!select) return;
  select.innerHTML = `
    <option value="2000">2000 Core</option>
    <option value="4000">4000 Essential</option>
  `;
  select.value = series;
}

export function fillBookSelect(select, series, bookId, { includeAll = false } = {}) {
  if (!select) return;
  const books = booksMap(series);
  const allOption = includeAll ? `<option value="all">全部</option>` : "";
  select.innerHTML = allOption + Object.keys(books)
    .map((id) => `<option value="${id}">${books[id].short}</option>`)
    .join("");
  select.value = includeAll && bookId === "all" ? "all" : String(bookId);
}

export function applyPageQuery(series, bookId) {
  const url = new URL(location.href);
  if (series === SERIES_4000) url.searchParams.set("series", "4000");
  else url.searchParams.delete("series");
  url.searchParams.set("book", String(bookId));
  history.replaceState(null, "", url);
}

export function hrefWithSelection(page, sel) {
  return `${page}?${pageQuery(sel.series, sel.bookId)}`;
}

export function sceneUrl(image) {
  if (!image) return "";
  if (image.startsWith("scenes/eew4000-book2-new/")) image += "?v=20261231-b2-20-200";
  if (image.startsWith("scenes/eew4000-book1-new/")) image += "?v=20261231";
  if (image.startsWith("../") || image.startsWith("/")) return image;
  return `../${image.replace(/^\.\//, "")}`;
}

async function fetchSceneCatalog(url) {
  try {
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) return null;
    const catalog = await r.json();
    if (!catalog || !Array.isArray(catalog.scenes) || !catalog.scenes.length) return null;
    return catalog;
  } catch {
    return null;
  }
}

export async function loadScenesFor(sel) {
  const scenesByWord = new Map();
  let scenes = [];
  let sceneSize = { width: 1280, height: 720 };
  let fallback = false;
  const primaryUrl = sel.scenesUrl || `../scenes/book${sel.bookId}.json`;
  let catalog = await fetchSceneCatalog(primaryUrl);
  if (!catalog && /-new\.json$/i.test(primaryUrl)) {
    const legacyUrl = primaryUrl.replace(/-new\.json$/i, ".json");
    if (legacyUrl !== primaryUrl) {
      catalog = await fetchSceneCatalog(legacyUrl);
      if (catalog) fallback = true;
    }
  }
  if (catalog) {
    sceneSize = {
      width: Number(catalog.width) || 1280,
      height: Number(catalog.height) || 720,
    };
    scenes = catalog.scenes || [];
    for (const scene of scenes) {
      for (const word of scene.words || []) {
        scenesByWord.set(String(word).toLowerCase(), scene);
      }
    }
  }
  return { scenes, scenesByWord, sceneSize, fallback };
}

export async function reloadImageBooks(books, isCurrent) {
  const targets = Object.values(books).filter(({ sel }) =>
    isImageSwitchable(sel.series, sel.bookId)
  );
  await Promise.all(targets.map(async (book) => {
    const url = scenesUrl(book.sel.series, book.sel.bookId);
    if (url === book.sel.scenesUrl && !book.sceneFallback) return;
    const sel = { ...book.sel, scenesUrl: url };
    const pack = await loadScenesFor(sel);
    if (!isCurrent()) return;
    book.sel = sel;
    book.scenes = pack.scenes;
    book.scenesByWord = pack.scenesByWord;
    book.sceneSize = pack.sceneSize;
    book.sceneFallback = pack.fallback;
  }));
}
