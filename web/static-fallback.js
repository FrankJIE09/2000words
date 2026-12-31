// Static JSON fallbacks for GitHub Pages (where the local /api server is unavailable).
// Repository files: ../hints/, ../stars/, ../notebooks/ (bookN.json for 2000, eew4000-bookN.json for 4000).

export function staticJsonPath(kind, bookId, apiQuery) {
  const id = String(bookId ?? "");
  const q = String(apiQuery ?? "");
  const is4000 = /(?:^|[?&])series=4000(?:&|$)/.test(q) || id.startsWith("4000-");
  const book = (q.match(/[?&]book=(\d+)/) || [])[1] || id.replace(/^4000-/, "");
  const dir = { hints: "hints", stars: "stars", notebooks: "notebooks" }[kind];
  if (!dir || !/^\d+$/.test(book)) return "";
  const fileName = is4000 ? `eew4000-book${book}.json` : `book${book}.json`;
  return `../${dir}/${fileName}`;
}

export async function fetchStaticJson(url) {
  if (!url) return null;
  try {
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) return null;
    return await r.json();
  } catch {
    return null;
  }
}
