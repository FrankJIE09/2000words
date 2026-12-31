import { fetchStaticJson, staticJsonPath } from "./static-fallback.js";

export const MAX_STARS = 2;

export function starsKey(bookId) {
  return `core2000_stars_v1_book${bookId}`;
}

export function clampStars(value) {
  const n = Number(value) || 0;
  if (n >= 2) return 2;
  if (n >= 1) return 1;
  return 0;
}

export function starsFromPayload(data) {
  const raw = data && typeof data === "object" && !Array.isArray(data)
    ? (data.stars && typeof data.stars === "object" && !Array.isArray(data.stars) ? data.stars : data)
    : {};
  const out = {};
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return out;
  for (const [id, value] of Object.entries(raw)) {
    const n = clampStars(value);
    if (id && n) out[String(id)] = n;
  }
  return out;
}

export function loadStarsLocal(bookId) {
  try {
    return starsFromPayload(JSON.parse(localStorage.getItem(starsKey(bookId)) || "{}"));
  } catch {
    return {};
  }
}

export function saveStarsLocal(bookId, stars) {
  localStorage.setItem(starsKey(bookId), JSON.stringify({ book: Number(bookId), stars: starsFromPayload({ stars }) }));
}

export async function persistStars(bookId, stars, apiQuery) {
  const cleaned = starsFromPayload({ stars });
  saveStarsLocal(bookId, cleaned);
  const q = apiQuery || `book=${bookId}`;
  try {
    await fetch(`/api/stars?${q}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ book: Number(String(bookId).replace(/^4000-/, "")), stars: cleaned }),
    });
  } catch {
    // Keep localStorage even if the repo file cannot be written.
  }
  return cleaned;
}

export async function loadStars(bookId, apiQuery) {
  const local = loadStarsLocal(bookId);
  const q = apiQuery || `book=${bookId}`;
  try {
    const r = await fetch(`/api/stars?${q}`, { cache: "no-store" });
    if (r.ok) {
      const remote = starsFromPayload(await r.json());
      if (Object.keys(remote).length) {
        saveStarsLocal(bookId, remote);
        return remote;
      }
      if (Object.keys(local).length) {
        await persistStars(bookId, local, apiQuery);
        return local;
      }
      return {};
    }
  } catch {
    // Static fallback when API is unavailable.
  }
  const staticStars = starsFromPayload(await fetchStaticJson(staticJsonPath("stars", bookId, q)));
  if (Object.keys(staticStars).length) {
    const merged = { ...staticStars, ...local };
    saveStarsLocal(bookId, merged);
    return merged;
  }
  return local;
}

export function starOf(stars, id) {
  return clampStars(stars?.[id]);
}

export function starsAfterClick(current, clicked) {
  const now = clampStars(current);
  const want = clampStars(clicked);
  if (!want) return 0;
  return now === want ? 0 : want;
}

export function nextStarCount(current) {
  const now = clampStars(current);
  return now >= MAX_STARS ? 0 : now + 1;
}

export function starButtonsHtml(count) {
  const n = clampStars(count);
  return `<div class="star-rating" role="group" aria-label="${n} 星，最多 ${MAX_STARS} 星">
    ${[1, 2].map((i) => {
      const on = i <= n;
      return `<button type="button" class="star${on ? " on" : ""}" data-star="${i}" aria-label="${i} 星" aria-pressed="${on ? "true" : "false"}">★</button>`;
    }).join("")}
  </div>`;
}

export function paintStarButtons(root, count) {
  const n = clampStars(count);
  if (!root) return;
  root.querySelectorAll(".star-rating").forEach((group) => {
    group.setAttribute("aria-label", `${n} 星，最多 ${MAX_STARS} 星`);
  });
  root.querySelectorAll("[data-star]").forEach((btn) => {
    const i = Number(btn.dataset.star) || 0;
    const on = i <= n;
    btn.classList.toggle("on", on);
    btn.setAttribute("aria-pressed", on ? "true" : "false");
  });
}

export function bindStarButtons(root, onPick) {
  if (!root) return;
  root.querySelectorAll("[data-star]").forEach((btn) => {
    btn.addEventListener("mousedown", (e) => {
      e.preventDefault();
      e.stopPropagation();
    });
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      onPick(Number(btn.dataset.star) || 0);
    });
  });
}
