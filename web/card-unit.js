export const standaloneCards = new Set([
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

// Follow vocabulary order even if the deck is shuffled or the unit spans several pictures.
export function renderUnitWords(root, { deck, index, books }, onSelect) {
  const item = deck[index];
  const panel = root?.querySelector("[data-unit-words]");
  if (!item?.unit || !panel) return "";
  const indices = new Map();
  deck.forEach((row, i) => {
    if (row.bookKey === item.bookKey && Number(row.unit) === Number(item.unit)) {
      indices.set(row.id, i);
    }
  });
  const words = (books[item.bookKey]?.words || deck).filter((row) => indices.has(row.id));
  // The standalone cards follow the other unit words, as in the original unit images.
  words.sort((a, b) => Number(standaloneCards.has(a.id)) - Number(standaloneCards.has(b.id)));
  if (!words.length) return "";
  for (const row of words) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "scene-word-chip";
    button.textContent = row.word;
    button.dataset.sceneWord = row.word;
    const current = row.id === item.id;
    button.classList.toggle("current", current);
    button.setAttribute("aria-current", String(current));
    button.addEventListener("click", (event) => {
      event.stopPropagation();
      if (!current) onSelect(indices.get(row.id));
    });
    panel.append(button);
  }
  const position = words.findIndex((row) => row.id === item.id);
  return words.length > 1 && position >= 0 ? ` · 同单元 ${position + 1} / ${words.length}` : "";
}
