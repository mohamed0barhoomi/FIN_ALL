/**
 * Interface entre la conversation et l'avatar.
 * La conversation publie un état et une émotion ; l'avatar s'abonne et s'anime.
 * Le niveau de bouche (0 à 1) est lu à chaque image, sans re-rendu React.
 */
export const AVATAR_STATES = ['idle', 'greeting', 'listening', 'thinking', 'speaking']
export const EMOTIONS = ['neutral', 'happy', 'excited', 'sad', 'angry', 'surprised', 'confused', 'thinking', 'listening', 'speaking']

export function createAvatarController() {
  let snapshot = { state: 'idle', emotion: 'neutral' }
  const listeners = new Set()
  const eventListeners = new Set()
  return {
    /** Niveau d'ouverture de la bouche, écrit par la synthèse vocale. */
    mouth: { level: 0 },
    getSnapshot: () => snapshot,
    subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn) },
    set(patch) {
      const next = { ...snapshot, ...patch }
      if (!AVATAR_STATES.includes(next.state)) next.state = 'idle'
      if (!EMOTIONS.includes(next.emotion)) next.emotion = 'neutral'
      if (next.state === snapshot.state && next.emotion === snapshot.emotion) return
      snapshot = next
      listeners.forEach((fn) => fn())
    },
    /** Événements ponctuels : 'nod', 'shake', 'wave', 'bounce'. */
    emit(event) { eventListeners.forEach((fn) => fn(event)) },
    onEvent(fn) { eventListeners.add(fn); return () => eventListeners.delete(fn) },
  }
}
