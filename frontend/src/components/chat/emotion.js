/**
 * Émotion de secours quand le service ne l'envoie pas : quelques indices simples
 * dans la réponse et la question. Le service peut toujours imposer `emotion`.
 */
const plain = (s) => (s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()

export function emotionFromText(reply, question = '') {
  const r = plain(reply)
  const q = plain(question)
  if (/arnaque|fraude|escroquer|ne (donnez|communiquez) jamais/.test(r)) return 'angry'
  if (/pas compris|reformul|pouvez-vous preciser|ما فهمتش|وضّح/.test(r)) return 'confused'
  if (/desole|malheureusement|pas disponible|n'arrive pas|introuvable|aucun produit|ما فماش|سامحني/.test(r)) return 'sad'
  if (/felicitation|bravo|excellent|parfait|genial|مبروك|برافو/.test(r)) return 'excited'
  if (/vraiment \?|incroyable|\bwow\b|اكا\?/.test(q)) return 'surprised'
  if (/avec plaisir|bienvenue|ravie|merci|بالسلامة|مرحبا|يعيشك/.test(r)) return 'happy'
  return 'neutral'
}
