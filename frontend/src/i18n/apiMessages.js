/**
 * Traduction des messages que l'API renvoie en français (raisons de recommandation,
 * points à vérifier, exclusions, notifications, erreurs de formulaire).
 * Chaque motif reconnaît une phrase du backend et la reconstruit avec le dictionnaire.
 * Une phrase non reconnue reste en français : elle n'est jamais inventée.
 */

// Libellés du backend (models.py) -> clés du dictionnaire (textes français de l'interface)
const LABELS = {
  'automobile et véhicules': 'Automobile et véhicules', 'habitation et biens': 'Habitation et biens', 'santé': 'Santé',
  'vie, épargne et prévoyance': 'Vie, épargne et prévoyance', 'accidents et protection': 'Accidents et protection',
  agricole: 'Agricole', 'assurance liée à un prêt': 'Assurance liée à un prêt', 'autres assurances': 'Autres assurances',
  particuliers: 'Particuliers', 'professionnels et artisans': 'Professionnels et artisans', entreprises: 'Entreprises',
  agriculteurs: 'Agriculteurs', 'associations et corporations': 'Associations',
}
const label = (s, t) => {
  const whole = LABELS[String(s).trim().toLowerCase()]
  if (whole) return t(whole)
  const parts = String(s).split(/,\s*/)
  return parts.map((p) => t(LABELS[p.trim().toLowerCase()] || p.trim())).join('، ')
}

const SPAN = [
  [/^entre (\d+) et (\d+) ans$/, (m, t) => t('entre {a} et {b} ans', { a: m[1], b: m[2] })],
  [/^au plus (\d+) ans$/, (m, t) => t('au plus {b} ans', { b: m[1] })],
  [/^au moins (\d+) ans$/, (m, t) => t('au moins {a} ans', { a: m[1] })],
]
const span = (s, t) => { for (const [re, f] of SPAN) { const m = s.match(re); if (m) return f(m, t) } return s }

const PATTERNS = [
  // Raisons
  [/^Type d'assurance demandé : (.+)$/, (m, t) => t("Type d'assurance demandé : {x}", { x: label(m[1], t) })],
  [/^Offre destinée aux : (.+?) \(déduit de votre activité\)$/, (m, t) => t('Offre destinée aux : {x} (déduit de votre activité)', { x: label(m[1], t) })],
  [/^Offre destinée aux : (.+?) ; vous êtes : (.+)$/, (m, t) => t('Offre destinée aux : {x} ; vous êtes : {y}', { x: label(m[1], t), y: label(m[2], t) })],
  [/^Offre destinée aux : (.+)$/, (m, t) => t('Offre destinée aux : {x}', { x: label(m[1], t) })],
  [/^(\d+) agences? (.+) dans votre gouvernorat \((.+)\)$/, (m, t) => t('{n} agence(s) {company} dans votre gouvernorat ({gov})', { n: m[1], company: m[2], gov: t(m[3]) })],
  // Points à vérifier
  [/^Aucune agence (.+) référencée dans votre gouvernorat : consultez la carte des agences\.$/, (m, t) => t('Aucune agence {company} référencée dans votre gouvernorat : consultez la carte des agences.', { company: m[1] })],
  [/^Condition d'âge publiée : (.+)$/s, (m, t) => t("Condition d'âge publiée : {x}", { x: m[1] })],
  [/^Condition publiée : (.+)$/s, (m, t) => t('Condition publiée : {x}', { x: m[1] })],
  // Exclusions
  [/^Catégorie (.+), vous cherchez : (.+)$/, (m, t) => t('Catégorie {x}, vous cherchez : {y}', { x: label(m[1], t), y: label(m[2], t) })],
  [/^Âge (\d+) ans : la condition publiée demande (.+)$/, (m, t) => t('Âge {n} ans : la condition publiée demande {span}', { n: m[1], span: span(m[2], t) })],
  // Notifications
  [/^Votre demande de contact pour « (.+) » a bien été enregistrée\.$/, (m, t) => t('Votre demande de contact pour « {p} » a bien été enregistrée.', { p: m[1] })],
  [/^Un conseiller a pris en charge votre demande pour « (.+) »\.$/, (m, t) => t('Un conseiller a pris en charge votre demande pour « {p} ».', { p: m[1] })],
  [/^Votre demande pour « (.+) » a été acceptée par l'agence \(démonstration\)\.$/, (m, t) => t("Votre demande pour « {p} » a été acceptée par l'agence (démonstration).", { p: m[1] })],
  [/^Votre demande pour « (.+) » est clôturée\.$/, (m, t) => t('Votre demande pour « {p} » est clôturée.', { p: m[1] })],
  [/^Contrat (\S+) « (.+) » actif \(démonstration – aucun contrat réel\)\.$/, (m, t) => t('Contrat {ref} « {p} » actif (démonstration – aucun contrat réel).', { ref: m[1], p: m[2] })],
  [/^Contrat (\S+) « (.+) » terminé \(démonstration\)\.$/, (m, t) => t('Contrat {ref} « {p} » terminé (démonstration).', { ref: m[1], p: m[2] })],
  [/^Sinistre (\S+) déclaré \(démonstration\)\.$/, (m, t) => t('Sinistre {ref} déclaré (démonstration).', { ref: m[1] })],
  [/^Sinistre (\S+) : des documents complémentaires sont demandés \(démonstration\)\.$/, (m, t) => t('Sinistre {ref} : des documents complémentaires sont demandés (démonstration).', { ref: m[1] })],
  [/^Sinistre (\S+) en cours d'examen \(démonstration\)\.$/, (m, t) => t("Sinistre {ref} en cours d'examen (démonstration).", { ref: m[1] })],
  [/^Sinistre (\S+) clôturé \(démonstration\)\.$/, (m, t) => t('Sinistre {ref} clôturé (démonstration).', { ref: m[1] })],
  // Erreurs
  [/^Produit\(s\) introuvable\(s\) : (.+)$/, (m, t) => t('Produit(s) introuvable(s) : {x}', { x: m[1] })],
  [/^Erreur (\d+)$/, (m, t) => t('Erreur {n}', { n: m[1] })],
  [/^Impossible de joindre le serveur\. Vérifiez que le backend est démarré \((.+)\)\.$/, (m, t) => t('Impossible de joindre le serveur. Vérifiez que le backend est démarré ({url}).', { url: m[1] })],
]

export function translateApiMessage(text, t, known) {
  if (known(text)) return t(text)
  for (const [re, f] of PATTERNS) {
    const m = text.match(re)
    if (m) return f(m, t)
  }
  return t(text) // signale la phrase non reconnue en développement, et la laisse en français
}
