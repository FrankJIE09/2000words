const key = 'core2000_last_session_v1';
const here = () => location.pathname + location.search;
let last;
try {
  last = JSON.parse(localStorage.getItem(key));
} catch {
  last = null;
}
export const previous = last?.url === here() && !new URLSearchParams(location.search).has('find')
  ? last : null;

let snapshot;
export function remember(data) {
  snapshot = { ...data, url: here() };
  if (!document.hidden) {
    try {
      localStorage.setItem(key, JSON.stringify(snapshot));
    } catch {
      // Storage may be disabled in private browsing.
    }
  }
}
window.addEventListener('focus', () => {
  if (snapshot) remember(snapshot);
});
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && snapshot) remember(snapshot);
});

export function resumeDeck(state, unitSelect) {
  const saved = previous;
  if (!saved?.id) return false;
  if (unitSelect && !state.words.some(word => word.id === saved.id)) return false;
  if (unitSelect && saved.unit && [...unitSelect.options].some(o => o.value === saved.unit)) {
    unitSelect.value = saved.unit;
  }
  return true;
}

export function restoreOrder(state) {
  const positions = new Map((previous.order || []).map((id, i) => [id, i]));
  if (positions.size) {
    state.deck.sort((a, b) => (positions.get(a.id) ?? Infinity) - (positions.get(b.id) ?? Infinity));
  }
  state.index = Math.max(0, state.deck.findIndex(word => word.id === previous.id));
}

let cachedDeck;
let order;
export function rememberDeck(state, unitSelect, random) {
  if (cachedDeck !== state.deck) {
    cachedDeck = state.deck;
    order = random ? state.deck.map(word => word.id) : undefined;
  }
  remember({ id: state.deck[state.index]?.id, unit: unitSelect?.value, order });
}
