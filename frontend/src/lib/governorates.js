import { GOVERNORATES } from './labels'

/**
 * Chef-lieu de chaque gouvernorat (coordonnées publiques), utilisé comme point de départ
 * pour chercher les agences les plus proches quand le visiteur n'a pas partagé sa position.
 */
export const GOV_CENTERS = {
  Ariana: [36.8625, 10.1956], Béja: [36.7256, 9.1817], 'Ben Arous': [36.7531, 10.2189], Bizerte: [37.2744, 9.8739],
  Gabès: [33.8815, 10.0982], Gafsa: [34.425, 8.7842], Jendouba: [36.5011, 8.7802], Kairouan: [35.6781, 10.0963],
  Kasserine: [35.1676, 8.8365], Kébili: [33.7044, 8.969], 'Le Kef': [36.1822, 8.7147], 'La Manouba': [36.8081, 10.0972],
  Mahdia: [35.5047, 11.0622], Médenine: [33.3549, 10.5055], Monastir: [35.7643, 10.8113], Nabeul: [36.4561, 10.7376],
  Sfax: [34.7406, 10.7603], 'Sidi Bouzid': [35.0382, 9.4849], Siliana: [36.0849, 9.3708], Sousse: [35.8256, 10.6369],
  Tataouine: [32.9297, 10.4518], Tozeur: [33.9197, 8.1335], Tunis: [36.8065, 10.1815], Zaghouan: [36.4029, 10.1429],
}

// Façons de l'écrire dans la conversation : français sans accents, arabizi, arabe.
const ALIASES = {
  Ariana: ['ariana', 'aryana', 'أريانة', 'اريانة'], Béja: ['beja', 'baja', 'باجة'], 'Ben Arous': ['ben arous', 'bin arous', 'بن عروس'],
  Bizerte: ['bizerte', 'benzart', 'bnzart', 'بنزرت'], Gabès: ['gabes', '9abes', 'qabes', 'قابس'], Gafsa: ['gafsa', '9afsa', 'قفصة'],
  Jendouba: ['jendouba', 'jandouba', 'جندوبة'], Kairouan: ['kairouan', 'kairaouan', 'kairwan', '9ayrawen', '9irwan', 'qayrawan', 'القيروان'],
  Kasserine: ['kasserine', 'kasrine', '9asrine', 'القصرين'], Kébili: ['kebili', '9bili', 'قبلي'], 'Le Kef': ['le kef', 'el kef', 'kef', 'الكاف'],
  'La Manouba': ['manouba', 'mannouba', 'منوبة'], Mahdia: ['mahdia', 'mahdiya', 'المهدية'], Médenine: ['medenine', 'mednine', 'مدنين'],
  Monastir: ['monastir', 'mestir', 'المنستير'], Nabeul: ['nabeul', 'nabel', 'نابل'], Sfax: ['sfax', 'sfaks', 'صفاقس'],
  'Sidi Bouzid': ['sidi bouzid', 'sidi bou zid', 'سيدي بوزيد'], Siliana: ['siliana', 'سليانة'], Sousse: ['sousse', 'souse', 'sousa', 'سوسة'],
  Tataouine: ['tataouine', 'tatawin', 'تطاوين'], Tozeur: ['tozeur', 'touzeur', 'توزر'], Tunis: ['tunis'], Zaghouan: ['zaghouan', 'zaghwan', 'زغوان'],
}

const fold = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
const PATTERNS = GOVERNORATES.map((g) => [g, (ALIASES[g] || [fold(g)]).map((a) => (/[a-z]/.test(a)
  ? new RegExp(`(^|[^a-z0-9])${a.replace(/ /g, '\\s+')}([^a-z0-9]|$)`)
  : a))])

/** Le gouvernorat cité dans un texte (le premier trouvé), ou null. */
export function governorateIn(text) {
  const s = fold(String(text || ''))
  for (const [g, pats] of PATTERNS) {
    if (pats.some((p) => (typeof p === 'string' ? s.includes(p) : p.test(s)))) return g
  }
  return null
}

/** Le dernier gouvernorat cité par le visiteur dans la conversation, ou null. */
export function governorateOfConversation(messages) {
  for (let i = messages.length - 1; i >= 0; i -= 1) {
    if (messages[i].role !== 'user') continue
    const g = governorateIn(messages[i].text)
    if (g) return g
  }
  return null
}
