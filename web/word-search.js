import { assetsBase, booksMap, catalogFor, pageQuery } from "./catalog.js";

const header = document.querySelector(".topbar");
if (header) initSearch(header);

function initSearch(header) {
  const form = document.createElement("form");
  form.className = "global-search";
  form.setAttribute("role", "search");
  form.innerHTML = `
    <input type="search" id="globalWordSearch" role="combobox"
      aria-label="搜索单词" aria-autocomplete="list" aria-expanded="false"
      aria-controls="globalWordSearchResults" autocomplete="off" spellcheck="false"
      placeholder="搜索单词或中文意思（全部册）" />
    <div class="global-search-panel" id="globalWordSearchPanel" hidden>
      <div id="globalWordSearchResults" role="listbox" aria-label="搜索结果"></div>
      <p class="global-search-status" role="status"></p>
    </div>`;
  header.classList.add("has-word-search");
  header.appendChild(form);

  const input = form.querySelector("input");
  const panel = form.querySelector(".global-search-panel");
  const list = form.querySelector("#globalWordSearchResults");
  const status = form.querySelector(".global-search-status");
  const cache = new Map();
  let entries = [];
  let loaded = false;
  let loading = null;
  let results = [];
  let active = 0;
  let open = false;
  let selecting = false;

  function loadIndex() {
    if (loaded) return Promise.resolve();
    if (loading) return loading;
    const jobs = [];
    for (const series of ["2000", "4000"]) {
      for (const id of Object.keys(booksMap(series))) {
        const bookId = Number(id);
        const key = `${series}-${bookId}`;
        jobs.push((async () => {
          if (cache.has(key)) return true;
          try {
            const response = await fetch(new URL(`${assetsBase(series, bookId)}vocab.json`, new URL("./", import.meta.url)));
            if (response.status === 404) {
              cache.set(key, []);
              return true;
            }
            if (!response.ok) return false;
            const data = await response.json();
            cache.set(key, (data.words || []).filter((w) => w && w.word).map((w) => ({
              id: w.id,
              word: String(w.word),
              zh: String(w.zhFull || w.zh || ""),
              zhShort: String(w.zh || ""),
              aliases: Array.isArray(w.aliases) ? w.aliases.map(String) : [],
              series,
              bookId,
              bookKey: key,
              unit: w.unit,
            })));
            return true;
          } catch {
            return false;
          }
        })());
      }
    }
    loading = Promise.all(jobs).then((ok) => {
      entries = [];
      for (const series of ["2000", "4000"]) {
        for (const id of Object.keys(booksMap(series))) {
          entries.push(...(cache.get(`${series}-${id}`) || []));
        }
      }
      loaded = ok.every(Boolean);
      loading = null;
    });
    return loading;
  }

  function currentContext() {
    const link = document.querySelector("#cardsLink");
    const url = new URL(link?.getAttribute("href") || location.href, location.href);
    const q = url.searchParams;
    const series = document.body.dataset.series || (q.get("series") === "4000" ? "4000" : "2000");
    return { series, book: q.get("book") };
  }

  function close() {
    open = false;
    panel.hidden = true;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  }

  function updateActive() {
    [...list.children].forEach((node, i) => {
      node.classList.toggle("active", i === active);
      node.setAttribute("aria-selected", String(i === active));
    });
    const node = list.children[active];
    if (node) {
      input.setAttribute("aria-activedescendant", node.id);
      node.scrollIntoView({ block: "nearest" });
    } else {
      input.removeAttribute("aria-activedescendant");
    }
  }

  function render() {
    const q = input.value.trim().toLowerCase();
    if (!q) {
      results = [];
      list.replaceChildren();
      close();
      return;
    }
    open = true;
    panel.hidden = false;
    input.setAttribute("aria-expanded", "true");
    list.replaceChildren();
    results = [];
    active = 0;
    input.removeAttribute("aria-activedescendant");

    if (loading) {
      status.textContent = "正在加载单词…";
      status.hidden = false;
      return;
    }

    const ctx = currentContext();
    const matches = [];
    entries.forEach((row, order) => {
      const word = row.word.toLowerCase();
      const aliases = row.aliases.map((a) => a.toLowerCase());
      let rank = -1;
      if (word === q) rank = 0;
      else if (aliases.includes(q)) rank = 1;
      else if (word.startsWith(q)) rank = 2;
      else if (word.includes(q) || aliases.some((a) => a.includes(q))) rank = 3;
      else if (row.zh.toLowerCase().includes(q)) rank = 4;
      if (rank < 0) return;
      const contextRank = row.series !== ctx.series ? 2
        : ctx.book === "all" || String(row.bookId) === ctx.book ? 0 : 1;
      matches.push({ row, rank, contextRank, order });
    });
    matches.sort((a, b) => a.rank - b.rank || a.contextRank - b.contextRank || a.order - b.order);
    results = matches.slice(0, 20).map((m) => m.row);

    results.forEach((row, i) => {
      const button = document.createElement("button");
      button.type = "button";
      button.id = `globalWordSearchResult-${i}`;
      button.className = `global-search-result${i === 0 ? " active" : ""}`;
      button.setAttribute("role", "option");
      button.setAttribute("aria-selected", String(i === 0));
      button.tabIndex = -1;

      const word = document.createElement("strong");
      word.textContent = row.word;
      const zh = document.createElement("span");
      zh.className = "global-search-zh";
      zh.textContent = row.zh;
      const meta = document.createElement("span");
      meta.className = "global-search-meta";
      meta.textContent = `${catalogFor(row.series).brand} · Book ${row.bookId}${row.unit ? ` · Unit ${row.unit}` : ""}`;
      button.append(word, zh, meta);
      button.addEventListener("mousedown", (e) => e.preventDefault());
      button.addEventListener("click", () => choose(row));
      list.appendChild(button);
    });

    if (results.length) input.setAttribute("aria-activedescendant", "globalWordSearchResult-0");
    let message = "";
    if (!loaded) message = entries.length ? "部分单词加载失败，请重新输入以重试。" : "单词加载失败，请重新输入以重试。";
    else if (!matches.length) message = "没有找到匹配的单词。";
    else if (matches.length > results.length) message = `共 ${matches.length} 个结果，显示前 ${results.length} 个。请输入更完整的单词。`;
    status.textContent = message;
    status.hidden = !message;
  }

  function search() {
    if (!input.value.trim()) {
      close();
      return;
    }
    const promise = loadIndex();
    render();
    promise.then(() => {
      if (open) render();
    });
  }

  async function choose(row) {
    if (!row || selecting) return;
    selecting = true;
    close();
    input.blur();
    try {
      const detail = { target: row, handled: false, promise: null };
      document.dispatchEvent(new CustomEvent("word-search:select", { detail }));
      if (detail.handled) {
        await detail.promise;
      } else {
        const leave = { promise: null };
        document.dispatchEvent(new CustomEvent("word-search:leave", { detail: leave }));
        await leave.promise;
        const url = new URL(`./cards.html?${pageQuery(row.series, row.bookId)}`, import.meta.url);
        url.searchParams.set("find", row.id);
        location.assign(url.href);
      }
    } catch (err) {
      console.error(err);
      input.focus();
      open = true;
      panel.hidden = false;
      input.setAttribute("aria-expanded", "true");
      list.replaceChildren();
      results = [];
      input.removeAttribute("aria-activedescendant");
      status.textContent = "打开单词失败，请重试。";
      status.hidden = false;
    } finally {
      selecting = false;
    }
  }

  input.addEventListener("focus", search);
  input.addEventListener("click", () => {
    if (!open) search();
  });
  input.addEventListener("input", (e) => {
    if (!e.isComposing) search();
  });
  input.addEventListener("compositionend", search);

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    if (open && results[active]) choose(results[active]);
    else if (!loading) search();
  });

  form.addEventListener("keydown", (e) => {
    if (e.key !== "Shift") e.stopPropagation();
    if (e.isComposing || e.keyCode === 229) {
      if (e.key === "Enter") e.preventDefault();
      return;
    }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) {
        search();
        return;
      }
      if (!results.length) return;
      active = (active + (e.key === "ArrowDown" ? 1 : -1) + results.length) % results.length;
      updateActive();
    } else if (e.key === "Escape") {
      e.preventDefault();
      close();
      input.blur();
    }
  });
  form.addEventListener("keyup", (e) => {
    if (e.key !== "Shift") e.stopPropagation();
  });

  document.addEventListener("click", (e) => {
    if (!form.contains(e.target)) close();
  });
  form.addEventListener("focusout", (e) => {
    if (e.relatedTarget && !form.contains(e.relatedTarget)) close();
  });
}
