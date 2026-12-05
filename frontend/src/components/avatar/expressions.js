/**
 * Les 10 expressions du robot. Les valeurs sont des cibles : l'avatar s'en approche
 * en douceur à chaque image, ce qui donne des transitions sans saut.
 * eye: forme des yeux (oval ou arc) ; scale : taille ; lid : paupière (0 ouverte, 1 fermée)
 * et son angle ; look : regard imposé ; tilt : inclinaison de la tête ; arms : bras (degrés).
 */
export const EXPRESSIONS = {
  neutral: { eye: 'oval', scale: [1, 1], lid: [0, 0], lidAngle: [0, 0], look: null, mouth: 'smile', tilt: 0, arms: [8, -8] },
  happy: { eye: 'arc', scale: [1.05, 1], lid: [0, 0], lidAngle: [0, 0], look: null, mouth: 'grin', tilt: 3, arms: [14, -14] },
  excited: { eye: 'arc', scale: [1.2, 1.15], lid: [0, 0], lidAngle: [0, 0], look: null, mouth: 'open', tilt: 0, arms: [120, -120], sparkle: true },
  sad: { eye: 'oval', scale: [0.95, 0.9], lid: [0.45, 0.45], lidAngle: [-16, 16], look: [0, 3], mouth: 'frown', tilt: -4, arms: [2, -2], droop: 4 },
  angry: { eye: 'oval', scale: [1, 0.95], lid: [0.45, 0.45], lidAngle: [20, -20], look: null, mouth: 'flat', tilt: 0, arms: [22, -22] },
  surprised: { eye: 'oval', scale: [1.3, 1.35], lid: [0, 0], lidAngle: [0, 0], look: null, mouth: 'o', tilt: 0, arms: [30, -30], hop: true },
  confused: { eye: 'oval', scale: [1, 1], lid: [0, 0.35], lidAngle: [0, -14], look: [2, -1], mouth: 'wavy', tilt: 9, arms: [10, -45] },
  thinking: { eye: 'oval', scale: [0.95, 0.8], lid: [0.25, 0.25], lidAngle: [0, 0], look: [6, -4], mouth: 'side', tilt: -6, arms: [8, -70], dots: true },
  listening: { eye: 'oval', scale: [1.08, 1.12], lid: [0, 0], lidAngle: [0, 0], look: null, mouth: 'small', tilt: 6, arms: [10, -10], ears: true },
  speaking: { eye: 'oval', scale: [1, 1], lid: [0, 0], lidAngle: [0, 0], look: null, mouth: 'talk', tilt: 0, arms: [14, -14] },
}

/** Expression affichée : l'état de la conversation passe avant l'émotion de la réponse. */
export function expressionFor(state, emotion) {
  if (state === 'listening') return 'listening'
  if (state === 'thinking') return 'thinking'
  if (state === 'greeting') return 'happy'
  return emotion || 'neutral'
}
