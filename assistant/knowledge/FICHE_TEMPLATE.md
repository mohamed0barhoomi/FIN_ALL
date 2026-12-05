# Saisir une fiche (offre ou notion)

Les fiches vivent dans deux fichiers JSON, chacun étant une **liste** de fiches :

- `assistant/knowledge/offres.json` : les offres (assurance, crédit, épargne, paiement)
- `assistant/knowledge/notions.json` : les notions expliquées (crédit, prime, wallet…)

Après chaque modification, vérifier les fichiers (depuis la racine du projet) :

    Set-Location 'D:\Hackathon\Hackathon 3 FinAll'
    .\.venv\Scripts\python.exe -m assistant.knowledge.store

La commande affiche `OK: N offres, M notions`, ou la liste des erreurs avec l'id de chaque fiche
fautive. Une seule fiche invalide bloque le chargement : c'est voulu, pour qu'aucune erreur ne passe
inaperçue le jour de la démo.

## Règles qui ne se discutent pas

1. **Une source sur chaque fiche.** Sans `source`, la fiche est refusée : l'interface n'aurait rien
   à citer. Une notion doit citer un document officiel ou institutionnel.
2. **Aucun chiffre inventé.** Chaque nombre écrit dans un résumé doit figurer dans les champs de la
   fiche (prime, montants, mensualité, âge). Le validateur refusera une réponse qui cite un chiffre
   absent de la fiche.
3. **Pas d'engagement.** Jamais « garanti », « accepté », « مضمون » dans un résumé : l'assistant
   oriente, il ne décide pas de l'éligibilité.
4. **Les 3 fiches de démonstration** (`"fictif": true`, « Institution Démo A/B/C ») servent aux
   tests. Quand les vraies fiches sont saisies, ne jamais mettre une vraie institution dans une fiche
   fictive, ni un chiffre fictif dans une fiche réelle. Les fiches réelles ont `"fictif": false`.
5. **Pas de clé en trop ni mal orthographiée.** Une clé inconnue (par exemple `prime_dt_moi`) fait
   échouer le chargement.

## Les champs d'une offre

| Champ | Obligatoire | Contenu |
|---|---|---|
| `id` | oui | `OFF-` suivi d'au moins 3 chiffres, unique : `OFF-012` |
| `fictif` | non (défaut `false`) | `true` seulement pour une fiche de démonstration |
| `institution` | oui | Nom de l'institution |
| `nom` | oui | Nom commercial de l'offre |
| `categorie` | oui | Exactement l'un de : `paiement`, `epargne`, `credit`, `assurance` |
| `type` | oui | Étiquette plus fine, libre : `micro_assurance_sante`, `microcredit`, `wallet_mobile`… |
| `public_cible` | non | Liste de profils : `["artisan", "agriculteur"]`. **Liste vide = tout le monde.** |
| `conditions.age_min`, `conditions.age_max` | non | Âges limites, ou `null` si aucune limite |
| `conditions.regions` | non | Liste de gouvernorats. **Liste vide = toutes les régions.** |
| `montant_min_dt`, `montant_max_dt` | non | Fourchette du montant **total** en dinars (crédit, objectif d'épargne). `null` si sans objet. |
| `prime_dt_mois` | non | Prime **mensuelle** d'assurance en dinars. `null` si sans objet. |
| `mensualite_min_dt` | non | Plus petit paiement **mensuel** (mensualité de crédit, versement d'épargne). `null` si sans objet. |
| `garanties`, `exclusions`, `pieces` | non | Listes de phrases courtes (pièces = documents à fournir) |
| `source.titre`, `source.date` | **oui** | Titre du document et date (`"2026-11"`) |
| `source.url` | non | Lien vers le document officiel. `null` pour une fiche fictive. |
| `resume_derja_ar` | oui | Résumé en derja, écriture arabe |
| `resume_arabizi` | oui | Le même résumé en arabizi |
| `resume_fr` | oui | Le même résumé en français |

**Champ inconnu → `null`, jamais `0`.** `0` veut dire « zéro dinar » : une `montant_max_dt` à 0
exclurait l'offre de toute recherche avec un montant. Un montant inconnu s'écrit `null`.

**Mensuel ou total ?** Une prime ou une mensualité se met dans `prime_dt_mois` ou
`mensualite_min_dt`. Une somme empruntée ou à épargner se met dans `montant_min_dt` ou
`montant_max_dt`. L'assistant compare un budget mensuel uniquement aux champs mensuels, et un
montant total uniquement à la fourchette totale.

**Les résumés sont la qualité du système.** La réponse sans modèle et le petit modèle local s'appuient
directement dessus. Deux ou trois phrases simples, en langage courant, avec les chiffres clés.

## Les champs d'une notion

| Champ | Obligatoire | Contenu |
|---|---|---|
| `id` | oui | `NOT-` suivi d'au moins 3 chiffres, unique : `NOT-004` |
| `fictif` | non (défaut `false`) | `true` seulement pour une fiche de démonstration |
| `type` | non | Toujours `"notion"` |
| `titre` | oui | Titre court en français |
| `mots_cles` | oui (au moins 1) | Mots qui déclenchent la notion, **dans les trois écritures** : français, arabizi, arabe |
| `source` | **oui** | Document officiel ou institutionnel (`titre`, `date`, `url`) |
| `resume_derja_ar`, `resume_arabizi`, `resume_fr` | oui | L'explication dans les trois écritures |

Les mots-clés passent par le normaliseur derja, comme la question du visiteur : inutile d'écrire
toutes les variantes d'orthographe arabizi (`kridi`, `kridiii`…), mais mettez au moins une forme
française, une arabizi et une en écriture arabe. Un mot-clé de plusieurs mots ne déclenche la
notion que si **tous** ses mots sont dans la question.

## Exemple d'offre complète (fictive)

```json
{
  "id": "OFF-001",
  "fictif": true,
  "institution": "Institution Démo A",
  "nom": "Démo Santé Artisan",
  "categorie": "assurance",
  "type": "micro_assurance_sante",
  "public_cible": ["artisan"],
  "conditions": {"age_min": 18, "age_max": 60, "regions": []},
  "montant_min_dt": null,
  "montant_max_dt": null,
  "prime_dt_mois": 12,
  "mensualite_min_dt": null,
  "garanties": ["Consultation chez un médecin généraliste", "Hospitalisation"],
  "exclusions": ["Maladies antérieures à la souscription"],
  "pieces": ["Carte d'identité nationale", "Justificatif d'activité artisanale"],
  "source": {"titre": "Fiche de démonstration — données fictives", "date": "2026-12", "url": null},
  "resume_derja_ar": "تأمين صحي صغير للحرفيين، تخلص 12 دينار في الشهر ويغطي الطبيب والسبيطار. (مثال وهمي)",
  "resume_arabizi": "ta2min si77i sghir lel 7erfiyin, tkhalles 12 dinar fel chhar w ygatti etbib w esbitar. (mithel wahmi)",
  "resume_fr": "Micro-assurance santé pour artisans : 12 DT par mois, couvre la consultation et l'hospitalisation. (exemple fictif)"
}
```

## Exemple de notion complète (fictive)

```json
{
  "id": "NOT-001",
  "fictif": true,
  "type": "notion",
  "titre": "Le crédit",
  "mots_cles": ["crédit", "microcrédit", "prêt", "kridi", "كريدي", "قرض"],
  "source": {"titre": "Fiche de démonstration — données fictives", "date": "2026-12", "url": null},
  "resume_derja_ar": "الكريدي هو فلوس تاخذها توا وترجعها على أقساط كل شهر، مع زيادة اسمها الفايدة. (مثال وهمي)",
  "resume_arabizi": "el kridi howa flous takhouha tawa w traja3ha 3la a9sat kol chhar, m3a ziyada esmha el faida. (mithel wahmi)",
  "resume_fr": "Un crédit est une somme reçue maintenant et remboursée par mensualités, avec un coût appelé intérêt. (exemple fictif)"
}
```

## Modèle vierge d'offre (à copier)

```json
{
  "id": "OFF-0XX",
  "fictif": false,
  "institution": "",
  "nom": "",
  "categorie": "",
  "type": "",
  "public_cible": [],
  "conditions": {"age_min": null, "age_max": null, "regions": []},
  "montant_min_dt": null,
  "montant_max_dt": null,
  "prime_dt_mois": null,
  "mensualite_min_dt": null,
  "garanties": [],
  "exclusions": [],
  "pieces": [],
  "source": {"titre": "", "date": "", "url": ""},
  "resume_derja_ar": "",
  "resume_arabizi": "",
  "resume_fr": ""
}
```

## Modèle vierge de notion (à copier)

```json
{
  "id": "NOT-0XX",
  "fictif": false,
  "type": "notion",
  "titre": "",
  "mots_cles": [],
  "source": {"titre": "", "date": "", "url": ""},
  "resume_derja_ar": "",
  "resume_arabizi": "",
  "resume_fr": ""
}
```

Dans un fichier JSON, les fiches sont séparées par une virgule et entourées de `[ ]`. Pas de
virgule après la dernière fiche. Un champ texte laissé vide (`""`) fait échouer le chargement
pour les champs obligatoires : c'est voulu.
