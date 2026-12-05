# Saisir une fiche (offre, notion ou avantage)

**À quoi sert le bot.** Il explique la finance, montre ce qu'une personne gagne à utiliser un service
financier, et dit où aller — pour des gens qui vivent hors du système financier, avec du liquide. Le
catalogue d'offres est la dernière étape d'une réponse, pas le but. Les fiches **notion** et **avantage**
sont donc le cœur du contenu ; voir les listes à saisir en fin de document.

Les fiches vivent dans deux fichiers JSON, chacun étant une **liste** de fiches :

- `assistant/knowledge/offres.json` : les offres (assurance, crédit, épargne, paiement)
- `assistant/knowledge/notions.json` : les notions expliquées (crédit, prime, wallet…) **et** les fiches
  avantage (« qu'est-ce que j'y gagne ? », « pourquoi ? », « cash ou wallet ? »)

Après chaque modification, vérifier les fichiers (depuis la racine du projet) :

    Set-Location 'D:\Hackathon\Hackathon 3 FinAll'
    .\.venv\Scripts\python.exe -m assistant.knowledge.store

La commande affiche `OK: N offres, M notions`, ou la liste des erreurs avec l'id de chaque fiche
fautive, et se termine en échec. **Lancez-la après chaque saisie.**

Pendant que l'assistant tourne, une fiche invalide ne fait pas tomber le bot : elle est simplement
ignorée (jamais recommandée) et signalée au démarrage et dans `GET /health`. Une fiche mal saisie
est donc une offre perdue en silence pour le visiteur : d'où la vérification ci-dessus.
Deux fiches avec le même `id` sont **toutes les deux** rejetées.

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
   rejeter la fiche.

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
| `duree_min_mois`, `duree_max_mois` | non | Durée possible **en mois** (durée du crédit, blocage de l'épargne). 2 ans = 24. `null` si sans objet. Remplissez-les dès maintenant même si l'assistant ne filtre pas encore dessus. |
| `garanties`, `exclusions`, `pieces` | non | Listes de phrases courtes (pièces = documents à fournir). **Remplissez `pieces`** : la réponse se termine toujours par « Prochaine étape : allez voir <institution> avec : <pièces> ». |
| `paiement_cash` | non | `true` si l'offre se paie en espèces (chez un agent, au guichet), `false` sinon, `null` si on ne sait pas. Le visiteur qui demande « je peux payer en cash ? » ne verra jamais une offre à `false`. |
| `source.titre`, `source.date` | **oui** | Titre du document et date (`"2026-11"`) |
| `source.url` | non | Lien vers le document officiel. `null` pour une fiche fictive. |
| `resume_derja_ar` | oui | Résumé en derja, écriture arabe |
| `resume_arabizi` | oui | Le même résumé en arabizi |
| `resume_fr` | oui | Le même résumé en français |

**Valeurs que l'assistant sait reconnaître dans une conversation.** Utilisez-les telles quelles,
sinon le critère ne pourra jamais être rapproché de ce que dit le visiteur :

- `public_cible` : `artisan`, `agriculteur`, `etudiant`, `commercant`, `femme` (sans accent, au singulier).
- `type` d'une **assurance** : faites-y figurer ce qui est protégé, parmi `sante`, `vie`, `agricole`,
  `habitation`, `accident` — par exemple `micro_assurance_sante`, `assurance_agricole`. Quand un
  visiteur dit « ta2min sa77a », l'assistant cherche les assurances dont le `type` contient `sante`.
- `conditions.regions` : noms de gouvernorats sans accent, en minuscules (`sfax`, `sidi bouzid`, `kef`…).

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
| `type` | non | `"notion"` (défaut) ; voir plus bas pour `"avantage"` |
| `titre` | oui | Titre court en français |
| `mots_cles` | oui (au moins 1) | Mots qui déclenchent la notion, **dans les trois écritures** : français, arabizi, arabe |
| `source` | **oui** | Document officiel ou institutionnel (`titre`, `date`, `url`) |
| `resume_derja_ar`, `resume_arabizi`, `resume_fr` | oui | L'explication dans les trois écritures |
| `etape` | non | La prochaine étape concrète : quels papiers, où aller, combien ça coûte. Objet `{"fr": "", "derja_ar": "", "arabizi": ""}`. |

Les mots-clés passent par le normaliseur derja, comme la question du visiteur : inutile d'écrire
toutes les variantes d'orthographe arabizi (`kridi`, `kridiii`…), mais mettez au moins une forme
française, une arabizi et une en écriture arabe. Un mot-clé de plusieurs mots ne déclenche la
notion que si **tous** ses mots sont dans la question.

## Les champs d'une fiche avantage

Une fiche **avantage** répond à « qu'est-ce que j'y gagne ? », « pourquoi je devrais ? », « cash ou
wallet ? ». Elle vit dans `notions.json`, avec `"type": "avantage"` et un `id` en `AVA-` (`AVA-003`).
Elle a les mêmes champs qu'une notion, plus :

| Champ | Obligatoire | Contenu |
|---|---|---|
| `gain` | **oui** | Ce que la personne gagne **dans sa vie**, pas en langage financier (« votre argent ne peut plus être volé »). |
| `cout` | **oui** | Le coût, la condition, ou ce qu'on abandonne (« des frais, il faut un téléphone »). |
| `pour_qui` | non | Pour qui ça vaut la peine (« utile si vous envoyez de l'argent chaque mois »). |
| `etape` | non | La prochaine étape concrète. Sans elle, l'assistant prend les pièces de l'offre liée. |

`gain`, `cout`, `pour_qui` et `etape` sont des objets dans les trois écritures :
`{"fr": "...", "derja_ar": "...", "arabizi": "..."}`, chaque texte non vide.

**`cout` est obligatoire, exprès.** Une fiche qui ne montre que le bon côté ne peut ni être saisie ni
être affichée : sans `cout`, elle est rejetée au chargement. S'il n'y a aucun coût à nommer, ce n'est
pas une fiche avantage. L'assistant affiche toujours, dans cet ordre : le gain, puis le coût, puis la
prochaine étape, puis au plus une offre — jamais une offre seule.

**Ton.** Ne jamais dire à quelqu'un qu'il a tort d'utiliser le liquide : dites d'abord ce que le liquide
a de bon. Pas de « vous devriez », pas d'urgence : le visiteur décide. Phrases courtes, aucun jargon
(un mot technique est expliqué dans la même phrase). Jamais de promesse d'accord, de taux ou d'éligibilité.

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
  "duree_min_mois": null,
  "duree_max_mois": null,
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

## Exemple de fiche avantage complète (fictive)

```json
{
  "id": "AVA-001",
  "fictif": true,
  "type": "avantage",
  "titre": "Garder son argent dans un wallet plutôt qu'en liquide",
  "mots_cles": ["cash", "espèces", "liquide", "kech", "كاش", "فلوس", "wallet", "محفظة"],
  "source": {"titre": "Fiche de démonstration — données fictives", "date": "2026-12", "url": null},
  "resume_derja_ar": "الكاش ساهل وتشوفو بعينك، أما ينجم يتسرق ولا يتحرق. الواليت يخلّي فلوسك في التليفون. (مثال وهمي)",
  "resume_arabizi": "El cash sahel w tchoufou b 3inek, ama ynajjem yetsra9 wala yet7ra9. El wallet ykhalli flousek fel telifoun. (mithel wahmi)",
  "resume_fr": "Le liquide est simple et se voit, mais il peut être volé ou brûler. Un wallet garde l'argent sur le téléphone. (exemple fictif)",
  "gain": {"fr": "Votre argent ne peut plus être volé dans la poche ni brûler à la maison, et vous payez ou envoyez sans vous déplacer.",
           "derja_ar": "فلوسك ما عادش تتسرق من جيبك ولا تتحرق في الدار، وتخلّص ولا تبعث من غير ما تتنقّل.",
           "arabizi": "Flousek ma 3adech tetsra9 men jibek wala tet7ra9 fel dar, w tkhalles wala tab3ath men ghir ma tetna99el."},
  "cout": {"fr": "Des frais pour envoyer ou retirer, il faut un téléphone, et l'agent n'est ouvert qu'à certaines heures.",
           "derja_ar": "فما مصاريف كي تبعث ولا تسحب، يلزمك تليفون، والوكيل يحل في أوقات معيّنة برك.",
           "arabizi": "Famma masarif ki tab3ath wala tes7ab, yelzmek telifoun, w el agent y7ell f aw9at m3ayna bark."},
  "pour_qui": {"fr": "Utile surtout si vous envoyez ou recevez de l'argent chaque mois.",
               "derja_ar": "تنفعك خاصة كي تبعث ولا تقبل فلوس كل شهر.",
               "arabizi": "Tenfa3ek khassatan ki tab3ath wala t9abel flous kol chhar."}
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
  "duree_min_mois": null,
  "duree_max_mois": null,
  "garanties": [],
  "exclusions": [],
  "pieces": [],
  "paiement_cash": null,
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

## Modèle vierge de fiche avantage (à copier)

```json
{
  "id": "AVA-0XX",
  "fictif": false,
  "type": "avantage",
  "titre": "",
  "mots_cles": [],
  "source": {"titre": "", "date": "", "url": ""},
  "resume_derja_ar": "",
  "resume_arabizi": "",
  "resume_fr": "",
  "gain": {"fr": "", "derja_ar": "", "arabizi": ""},
  "cout": {"fr": "", "derja_ar": "", "arabizi": ""},
  "pour_qui": {"fr": "", "derja_ar": "", "arabizi": ""},
  "etape": {"fr": "", "derja_ar": "", "arabizi": ""}
}
```

`pour_qui` et `etape` sont facultatifs : supprimez la ligne entière plutôt que de la laisser vide.

## Contenu à saisir

### Notions (« c'est quoi ? »)

- Le wallet, comment le liquide entre et sort, et où est l'agent le plus proche
- Ouvrir un compte ou un wallet sans fiche de paie, et avec quels papiers
- Prouver ses revenus quand on travaille de manière informelle
- Le microcrédit, et ce qui se passe si on rate un remboursement
- Ce à quoi s'engage un garant
- La prime et la franchise
- Épargner sans banque
- L'intérêt, et comment comparer deux offres
- Les frais pour envoyer ou recevoir de l'argent
- Reconnaître une arnaque

### Avantages (gain + coût, les deux obligatoires) — quatre fiches, pas six

| Gain | Coût (à écrire dans `cout`) |
|---|---|
| De l'argent qui ne peut être ni volé ni brûler | Des frais, il faut un téléphone |
| Payer ou envoyer sans se déplacer | Des frais, les horaires de l'agent |
| Se construire un historique de paiements qui ouvre plus tard l'accès au crédit | Des mois de patience, votre activité est enregistrée |
| Une assurance contre la maladie | Une prime payée même quand rien n'arrive, et les exclusions |

**Pourquoi quatre.** `gain` et `cout` sont obligatoires **dans les trois écritures** (fr, derja_ar,
arabizi) : une conversation en derja qui affiche un coût en français casserait le moment exact pour
lequel la démo existe. Chaque fiche demande donc trois traductions de chaque champ. Quatre fiches
complètes dans les trois écritures valent mieux que six à moitié traduites. L'épargne automatique et
les transferts familiaux viendront après, s'il reste du temps, et jamais à moitié remplis.

Pour chaque fiche : des `mots_cles` dans les trois écritures (ex. « cash », « كاش », « flous »), une
`source` réelle, et si possible une `etape` (papiers, lieu, coût).

Dans un fichier JSON, les fiches sont séparées par une virgule et entourées de `[ ]`. Pas de
virgule après la dernière fiche. Un champ obligatoire laissé vide (`""`) fait rejeter la fiche :
c'est voulu. Attention : une erreur de syntaxe JSON (virgule oubliée, guillemet) rend **tout le
fichier** illisible et toutes ses fiches sont perdues — encore une raison de lancer la vérification.
