/**
 * Extra example sentences for cards / review pages.
 *
 * Data files live at ../sentences/<file>.json relative to web/ pages:
 *   "2000-2" -> ../sentences/book2.json
 *   "4000-2" -> ../sentences/eew4000-book2.json
 *
 * Missing / unreadable files degrade to an empty map so the card pages keep
 * working even before the sentence content has been generated.
 */

const SENTENCE_CACHE = new Map();
const SENTENCE_RESOLVED = new Map();

const IRREGULAR_FORMS = {
  be: ["am", "is", "are", "was", "were", "been", "being"],
  have: ["has", "had", "having"],
  do: ["does", "did", "done", "doing"],
  go: ["goes", "went", "gone", "going"],
  make: ["makes", "made", "making"],
  take: ["takes", "took", "taken", "taking"],
  come: ["comes", "came", "coming"],
  see: ["sees", "saw", "seen", "seeing"],
  get: ["gets", "got", "gotten", "getting"],
  give: ["gives", "gave", "given", "giving"],
  find: ["finds", "found", "finding"],
  think: ["thinks", "thought", "thinking"],
  know: ["knows", "knew", "known", "knowing"],
  tell: ["tells", "told", "telling"],
  become: ["becomes", "became", "becoming"],
  leave: ["leaves", "left", "leaving"],
  feel: ["feels", "felt", "feeling"],
  bring: ["brings", "brought", "bringing"],
  begin: ["begins", "began", "begun", "beginning"],
  keep: ["keeps", "kept", "keeping"],
  hold: ["holds", "held", "holding"],
  write: ["writes", "wrote", "written", "writing"],
  stand: ["stands", "stood", "standing"],
  hear: ["hears", "heard", "hearing"],
  let: ["lets", "letting"],
  mean: ["means", "meant", "meaning"],
  set: ["sets", "setting"],
  meet: ["meets", "met", "meeting"],
  run: ["runs", "ran", "running"],
  pay: ["pays", "paid", "paying"],
  sit: ["sits", "sat", "sitting"],
  speak: ["speaks", "spoke", "spoken", "speaking"],
  lie: ["lies", "lay", "lain", "lying"],
  lead: ["leads", "led", "leading"],
  read: ["reads", "reading"],
  grow: ["grows", "grew", "grown", "growing"],
  lose: ["loses", "lost", "losing"],
  fall: ["falls", "fell", "fallen", "falling"],
  send: ["sends", "sent", "sending"],
  build: ["builds", "built", "building"],
  understand: ["understands", "understood", "understanding"],
  draw: ["draws", "drew", "drawn", "drawing"],
  break: ["breaks", "broke", "broken", "breaking"],
  spend: ["spends", "spent", "spending"],
  cut: ["cuts", "cutting"],
  rise: ["rises", "rose", "risen", "rising"],
  drive: ["drives", "drove", "driven", "driving"],
  buy: ["buys", "bought", "buying"],
  wear: ["wears", "wore", "worn", "wearing"],
  choose: ["chooses", "chose", "chosen", "choosing"],
  seek: ["seeks", "sought", "seeking"],
  throw: ["throws", "threw", "thrown", "throwing"],
  catch: ["catches", "caught", "catching"],
  deal: ["deals", "dealt", "dealing"],
  win: ["wins", "won", "winning"],
  forget: ["forgets", "forgot", "forgotten", "forgetting"],
  sell: ["sells", "sold", "selling"],
  fight: ["fights", "fought", "fighting"],
  bear: ["bears", "bore", "borne", "bearing"],
  teach: ["teaches", "taught", "teaching"],
  eat: ["eats", "ate", "eaten", "eating"],
  fly: ["flies", "flew", "flown", "flying"],
  ride: ["rides", "rode", "ridden", "riding"],
  swim: ["swims", "swam", "swum", "swimming"],
  sing: ["sings", "sang", "sung", "singing"],
  drink: ["drinks", "drank", "drunk", "drinking"],
  sleep: ["sleeps", "slept", "sleeping"],
  wake: ["wakes", "woke", "woken", "waking"],
  hide: ["hides", "hid", "hidden", "hiding"],
  bite: ["bites", "bit", "bitten", "biting"],
  blow: ["blows", "blew", "blown", "blowing"],
  freeze: ["freezes", "froze", "frozen", "freezing"],
  steal: ["steals", "stole", "stolen", "stealing"],
  feed: ["feeds", "fed", "feeding"],
  shoot: ["shoots", "shot", "shooting"],
  stick: ["sticks", "stuck", "sticking"],
  strike: ["strikes", "struck", "striking"],
  hang: ["hangs", "hung", "hanging"],
  dig: ["digs", "dug", "digging"],
  light: ["lights", "lit", "lighting"],
  "shake": ["shakes", "shook", "shaken", "shaking"],
  "shine": ["shines", "shone", "shining"],
  "sink": ["sinks", "sank", "sunk", "sinking"],
  "tear": ["tears", "tore", "torn", "tearing"],
  "sweep": ["sweeps", "swept", "sweeping"],
  "weep": ["weeps", "wept", "weeping"],
  "kneel": ["kneels", "knelt", "kneeling"],
  "lay": ["lays", "laid", "laying"],
  "good": ["better", "best"],
  "bad": ["worse", "worst"],
  "many": ["more", "most"],
  "much": ["more", "most"],
  "little": ["less", "least"],
  "far": ["farther", "farthest", "further", "furthest"],
  "child": ["children"],
  "person": ["people", "persons"],
  "man": ["men"],
  "woman": ["women"],
  "foot": ["feet"],
  "tooth": ["teeth"],
  "mouse": ["mice"],
  "goose": ["geese"],
  "life": ["lives"],
  "wife": ["wives"],
  "knife": ["knives"],
  "leaf": ["leaves"],
  "half": ["halves"],
  "shelf": ["shelves"],
  "wolf": ["wolves"],
  "thief": ["thieves"],
};

export function escapeHtml(value) {
  return String(value || "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[ch]));
}

export function parseBookKey(bookKey) {
  const match = /^(2000|4000)-(\d+)$/.exec(String(bookKey || "").trim());
  if (!match) return null;
  return { series: match[1], bookId: Number(match[2]) };
}

export function sentencesFileName(bookKey) {
  const parsed = parseBookKey(bookKey);
  if (!parsed) return "";
  return parsed.series === "4000"
    ? `eew4000-book${parsed.bookId}.json`
    : `book${parsed.bookId}.json`;
}

export function sentencesUrl(bookKey) {
  const name = sentencesFileName(bookKey);
  return name ? `../sentences/${name}` : "";
}

export function normalizeSentences(payload) {
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) return {};
  const raw = payload.sentences && typeof payload.sentences === "object" && !Array.isArray(payload.sentences)
    ? payload.sentences
    : payload;
  const out = {};
  for (const [id, rows] of Object.entries(raw)) {
    if (!Array.isArray(rows)) continue;
    const list = [];
    for (const row of rows) {
      if (!row || typeof row !== "object") continue;
      const en = typeof row.en === "string" ? row.en.trim() : "";
      const zh = typeof row.zh === "string" ? row.zh.trim() : "";
      if (!en || !zh) continue;
      list.push({ en, zh });
    }
    if (list.length) out[String(id)] = list;
  }
  return out;
}

export function clearSentencesCache() {
  SENTENCE_CACHE.clear();
  SENTENCE_RESOLVED.clear();
}

export function loadSentences(bookKey) {
  const key = String(bookKey || "");
  const url = sentencesUrl(key);
  if (!url) return Promise.resolve({});
  if (SENTENCE_CACHE.has(key)) return SENTENCE_CACHE.get(key);
  const pending = fetch(url, { cache: "no-store" })
    .then((response) => {
      if (!response.ok) return null;
      return response.json();
    })
    .then((data) => {
      const map = normalizeSentences(data);
      SENTENCE_RESOLVED.set(key, map);
      return map;
    })
    .catch(() => {
      const map = {};
      SENTENCE_RESOLVED.set(key, map);
      return map;
    });
  SENTENCE_CACHE.set(key, pending);
  return pending;
}

export function sentencesOf(sentences, id) {
  if (!sentences || typeof sentences !== "object") return [];
  const rows = sentences[String(id ?? "")];
  return Array.isArray(rows) ? rows : [];
}

export function sentencesFor(bookKey, id) {
  return sentencesOf(SENTENCE_RESOLVED.get(String(bookKey || "")) || {}, id);
}

function commonWordForms(word) {
  const base = String(word || "").trim().toLowerCase();
  if (!base) return [];
  const forms = new Set([base]);
  const add = (form) => {
    if (form && form.length > 1) forms.add(form);
  };
  const isAlpha = /^[a-z][a-z'-]*$/i.test(base);

  add(`${base}s`);
  add(`${base}es`);
  add(`${base}ed`);
  add(`${base}d`);
  add(`${base}ing`);

  if (base.endsWith("e")) {
    add(`${base.slice(0, -1)}ing`);
    add(`${base.slice(0, -1)}ed`);
  }
  if (/[^aeiou]y$/.test(base)) {
    const stem = base.slice(0, -1);
    add(`${stem}ies`);
    add(`${stem}ied`);
    add(`${stem}ier`);
    add(`${stem}iest`);
    add(`${stem}ily`);
  }
  if (/[^aeiou][aeiou][bcdfgklmnprstvz]$/.test(base)) {
    const doubled = `${base}${base.slice(-1)}`;
    add(`${doubled}ed`);
    add(`${doubled}ing`);
    add(`${doubled}er`);
    add(`${doubled}est`);
  }
  if (base.length <= 7) {
    add(`${base}er`);
    add(`${base}est`);
    if (base.endsWith("e")) {
      add(`${base}r`);
      add(`${base}st`);
    }
  }
  if (isAlpha && IRREGULAR_FORMS[base]) {
    for (const form of IRREGULAR_FORMS[base]) add(form);
  }
  return [...forms].sort((a, b) => b.length - a.length);
}

function escapeRegExp(value) {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

export function highlightWordHtml(text, word) {
  const source = String(text ?? "");
  if (!source) return "";
  const forms = commonWordForms(word);
  if (!forms.length) return escapeHtml(source);
  const alternation = forms.map(escapeRegExp).join("|");
  if (!alternation) return escapeHtml(source);
  const pattern = new RegExp(`\\b(?:${alternation})\\b`, "gi");
  let out = "";
  let last = 0;
  let match;
  while ((match = pattern.exec(source))) {
    if (!match[0]) {
      pattern.lastIndex += 1;
      continue;
    }
    out += escapeHtml(source.slice(last, match.index));
    out += `<strong class="sentence-hit">${escapeHtml(match[0])}</strong>`;
    last = match.index + match[0].length;
  }
  out += escapeHtml(source.slice(last));
  return out;
}

export function renderSentencesHtml(sentences, word = "") {
  const rows = Array.isArray(sentences) ? sentences : [];
  if (!rows.length) return "";
  const items = rows.map((row, index) => {
    const en = row && typeof row.en === "string" ? row.en : "";
    const zh = row && typeof row.zh === "string" ? row.zh : "";
    if (!en.trim() || !zh.trim()) return "";
    const number = String(index + 1).padStart(2, "0");
    return `<li class="sentence-item">
      <p class="sentence-en"><span class="sentence-index" aria-hidden="true">${number}</span>${highlightWordHtml(en, word)}</p>
      <p class="sentence-zh">${escapeHtml(zh)}</p>
    </li>`;
  }).filter(Boolean);
  if (!items.length) return "";
  return `<ol class="sentence-list">${items.join("")}</ol>`;
}

export function renderSentencePanelHtml({
  word = "",
  sentences = [],
  hasCurrent = true,
  revealed = true,
  emptyText = "本册暂无更多例句",
  hiddenText = "翻面后显示例句",
  noCardText = "当前没有卡片。",
} = {}) {
  const cleanWord = String(word || "").trim();
  let body;
  if (!hasCurrent || !cleanWord) {
    body = `<p class="sentence-empty">${escapeHtml(noCardText)}</p>`;
  } else if (!revealed) {
    body = `<div class="sentence-hidden">
      <p class="sentence-placeholder">${escapeHtml(hiddenText)}</p>
    </div>`;
  } else {
    const listHtml = renderSentencesHtml(sentences, cleanWord);
    body = listHtml || `<p class="sentence-empty">${escapeHtml(emptyText)}</p>`;
  }
  const wordHtml = hasCurrent && cleanWord
    ? `<p class="sentence-panel-word">${escapeHtml(cleanWord)}</p>`
    : "";
  return `<div class="sentence-panel-head">
      <p class="sentence-panel-title">更多例句</p>
      ${wordHtml}
    </div>
    <div class="sentence-panel-body">${body}</div>`;
}
