// Stockage local léger (préférences du visiteur). Toujours protégé : peut être indisponible.
export function load(key, fallback) {
  try {
    const raw = window.localStorage.getItem(key)
    return raw ? JSON.parse(raw) : fallback
  } catch {
    return fallback
  }
}
export function save(key, value) {
  try { window.localStorage.setItem(key, JSON.stringify(value)) } catch { /* indisponible */ }
}
