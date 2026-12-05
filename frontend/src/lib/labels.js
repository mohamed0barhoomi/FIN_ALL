export const CATEGORIES = [
  { code: 'health', label: 'Santé', long: 'Santé', hint: 'Soins, hospitalisation, maladie' },
  { code: 'vehicle', label: 'Automobile', long: 'Automobile et véhicules', hint: 'Voiture, moto, flotte' },
  { code: 'property', label: 'Habitation', long: 'Habitation et biens', hint: 'Logement, commerce, matériel' },
  { code: 'agricultural', label: 'Agricole', long: 'Agricole', hint: 'Récoltes, bétail, serres' },
  { code: 'life', label: 'Vie et épargne', long: 'Vie, épargne et prévoyance', hint: 'Famille, retraite, épargne' },
  { code: 'accident', label: 'Accidents', long: 'Accidents et protection', hint: 'Accidents de la vie, invalidité' },
  { code: 'credit-life', label: 'Liée à un prêt', long: 'Assurance liée à un prêt', hint: 'Couverture d\'un crédit en cours' },
  { code: 'other', label: 'Autres', long: 'Autres assurances', hint: 'Voyage, responsabilité civile, professionnel' },
]
export const categoryLabel = (code) => CATEGORIES.find((c) => c.code === code)?.long || code
export const categoryShort = (code) => CATEGORIES.find((c) => c.code === code)?.label || code

export const SEGMENTS = [
  { code: 'particuliers', label: 'Particuliers' },
  { code: 'professionnels', label: 'Professionnels et artisans' },
  { code: 'entreprises', label: 'Entreprises' },
  { code: 'agriculteurs', label: 'Agriculteurs' },
  { code: 'associations', label: 'Associations' },
]
export const segmentLabel = (code) => SEGMENTS.find((s) => s.code === code)?.label || code

export const GOVERNORATES = [
  'Ariana', 'Béja', 'Ben Arous', 'Bizerte', 'Gabès', 'Gafsa', 'Jendouba', 'Kairouan', 'Kasserine', 'Kébili', 'Le Kef',
  'La Manouba', 'Mahdia', 'Médenine', 'Monastir', 'Nabeul', 'Sfax', 'Sidi Bouzid', 'Siliana', 'Sousse', 'Tataouine',
  'Tozeur', 'Tunis', 'Zaghouan',
]

export const INCOME_FREQUENCIES = [
  { code: 'monthly', label: 'Chaque mois' },
  { code: 'weekly', label: 'Chaque semaine' },
  { code: 'seasonal', label: 'Selon les saisons (récoltes…)' },
  { code: 'irregular', label: 'Irrégulier' },
]

export const STATUS = {
  verified: { label: 'Vérifié', tone: 'olive', tip: 'Information publiée par une source officielle.' },
  'to verify': { label: 'À vérifier', tone: 'saffron', tip: 'Source non officielle : à confirmer auprès de la compagnie.' },
  incomplete: { label: 'Incomplet', tone: 'neutral', tip: 'Source officielle, mais certaines informations ne sont pas publiées.' },
}

export const PRECISION = {
  exact: 'Position publiée',
  locality: 'Position approximative (centre de la ville)',
  none: 'Localisation non publiée',
}

export const DEMO_LABEL = 'Démonstration – aucun contrat réel'
export const NOT_PUBLISHED = 'Non publié'

const FIELD_FR = {
  pricing: 'tarif', exclusions: 'exclusions', claims: 'procédure sinistre', eligibility: 'éligibilité', description: 'description',
  coverages: 'garanties', subscription_documents: 'pièces à fournir', address: 'adresse', governorate: 'gouvernorat', phones: 'téléphone',
  email: 'e-mail', latitude: 'coordonnées', longitude: 'coordonnées', legal_name: 'raison sociale', legal_form: 'forme juridique',
  head_office_address: 'siège', postal_code: 'code postal',
}
export const fieldsFr = (fields, t = (x) => x) => [...new Set((fields || []).map((f) => t(FIELD_FR[f] || f)))].join(', ')
