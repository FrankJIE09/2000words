import { fetchStaticJson, staticJsonPath } from "./static-fallback.js";

export const HINT_MAX = 4000;

export function hintsKey(bookId) {
  return `core2000_hints_v1_book${bookId}`;
}

export function hintsFromPayload(data) {
  const raw = data && typeof data === "object" && !Array.isArray(data)
    ? (data.hints && typeof data.hints === "object" && !Array.isArray(data.hints) ? data.hints : data)
    : {};
  const out = {};
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return out;
  for (const [id, value] of Object.entries(raw)) {
    const text = String(value || "").replace(/\r\n/g, "\n").trim();
    if (id && text) out[String(id)] = text.slice(0, HINT_MAX);
  }
  return out;
}

export function loadHintsLocal(bookId) {
  try {
    return hintsFromPayload(JSON.parse(localStorage.getItem(hintsKey(bookId)) || "{}"));
  } catch {
    return {};
  }
}

export function saveHintsLocal(bookId, hints) {
  localStorage.setItem(hintsKey(bookId), JSON.stringify({ book: Number(bookId), hints: hintsFromPayload({ hints }) }));
}

export async function persistHints(bookId, hints, apiQuery) {
  const cleaned = hintsFromPayload({ hints });
  saveHintsLocal(bookId, cleaned);
  const q = apiQuery || `book=${bookId}`;
  try {
    await fetch(`/api/hints?${q}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ book: Number(String(bookId).replace(/^4000-/, "")), hints: cleaned }),
    });
  } catch {
    // Keep localStorage even if the repo file cannot be written.
  }
  return cleaned;
}

export async function loadHints(bookId, apiQuery) {
  const local = loadHintsLocal(bookId);
  const q = apiQuery || `book=${bookId}`;
  try {
    const r = await fetch(`/api/hints?${q}`, { cache: "no-store" });
    if (r.ok) {
      const remote = hintsFromPayload(await r.json());
      if (Object.keys(remote).length) {
        saveHintsLocal(bookId, remote);
        return remote;
      }
      if (Object.keys(local).length) {
        await persistHints(bookId, local, apiQuery);
        return local;
      }
      return {};
    }
  } catch {
    // Static fallback when API is unavailable.
  }
  const staticHints = hintsFromPayload(await fetchStaticJson(staticJsonPath("hints", bookId, q)));
  if (Object.keys(staticHints).length) {
    const merged = { ...staticHints, ...local };
    saveHintsLocal(bookId, merged);
    return merged;
  }
  return local;
}

export function hintOf(hints, id) {
  return String(hints?.[id] || "");
}

/** Editing starts on a fresh line after the existing hint text. */
export function hintEditDraft(raw) {
  const text = String(raw || "").replace(/\r\n/g, "\n").replace(/\s+$/, "");
  if (!text) return "";
  if (text.length >= HINT_MAX) return text;
  return `${text}\n`;
}

/**
 * Focus the hint textarea at the end, scrolled to the lowest line.
 * `rootMode` controls the outer container: "top" keeps the hint panel at the top,
 * "bottom" brings the editor into view inside a scrolling card face.
 */
export function focusHintInputEnd(input, scrollRoot = null, rootMode = "top") {
  if (!input) return;
  try {
    input.focus({ preventScroll: true });
  } catch {
    input.focus();
  }
  const end = input.value.length;
  try {
    input.setSelectionRange(end, end);
  } catch {
    // Selection may be unsupported.
  }
  input.scrollTop = input.scrollHeight;
  const root = scrollRoot || input.closest(".hint-tip-body") || input.closest(".card-face");
  if (!root) return;
  if (rootMode === "bottom") {
    root.scrollTop = root.scrollHeight;
  } else {
    root.scrollTop = 0;
    const panel = root.closest(".hint-tip-panel");
    if (panel) panel.scrollTop = 0;
  }
}
