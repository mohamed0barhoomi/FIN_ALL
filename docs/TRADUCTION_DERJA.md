# Traduction en derja tunisienne — glossaire et points à valider

L'interface existe en **français** et en **derja tunisienne** (écrite en arabe, de droite à gauche).
Le bouton **FR / تونسي** en haut de chaque page change la langue immédiatement ; le choix est mémorisé.

- Dictionnaire : `frontend/src/i18n/tn.js` (clé = texte français, valeur = derja).
- Messages du backend (raisons de recommandation, notifications, erreurs) : `frontend/src/i18n/apiMessages.js`
  reconnaît chaque phrase française du backend et la reconstruit en derja. Une phrase non reconnue reste en français.
- Les **données des compagnies** (noms et descriptions de produits, garanties, adresses) restent telles qu'elles sont
  publiées, en français : elles ne sont jamais traduites, pour ne rien inventer. La fiche produit le signale.
- Pour ajouter un texte : écrire `t('Texte français')` dans le composant, puis ajouter la ligne dans `tn.js`.
  En développement, la console affiche `[i18n] traduction manquante : …` pour tout texte oublié.

## Glossaire (terminologie fixe, utilisée partout)

| Français | Derja retenue | Remarque |
|---|---|---|
| Assurance | تأمين | Compris partout ; « l'assurance » à l'oral |
| Compagnie d'assurance | شركة التأمين | « الشركات » seul est réservé à « Entreprises » |
| Agence / Agent général | وكالة / وكيل عام | Termes des contrats tunisiens |
| Produit | منتوج | Forme tunisienne (et non منتج) |
| Garanties | الضمانات | Terme des contrats en arabe |
| Exclusions | الاستثناءات / « اللي ما يغطيهش » | |
| Formule | صيغة | **À valider** : à l'oral on dit souvent « formule » |
| Sinistre | حادث | **À valider** : « sinistre » est souvent dit en français |
| Déclarer un sinistre | صرّح بحادث | Calqué sur « التصريح بالحادث » des contrats |
| Souscrire | تعمل التأمين | Plus naturel que « الاكتتاب » (arabe standard) |
| Tarif / prime | الثمن / القسط | |
| Devis | تسعيرة | **À valider** : « devis » est très utilisé tel quel |
| Crédit | كريدي | Forme tunisienne courante |
| Micro-assurance | التأمين الصغير | **À valider** avec un professionnel du secteur |
| Takaful | التكافل | |
| Être rappelé | نحب يعيطولي | « يعيطولي » = m'appeler (tunisien) |
| Rechercher | لوّج | Tunisien |
| Récolte | الصابة | Tunisien |
| Grêle | تبروري | Tunisien |
| Voiture | كرهبة | Tunisien |
| Mon espace | الفضاء متاعي | |
| Profil | الملف | |
| Notifications | التنبيهات | |
| Vérifié / À vérifier / Incomplet | مأكَّد / لازم يتأكّد / ناقص | |
| Démonstration | تجربة (ديمو) | |
| Particuliers / Professionnels et artisans | الأفراد / أصحاب المهن والصنايعية | |
| Agriculteurs / Agricole | الفلاّحة / الفلاحة | La chadda distingue les deux |
| Gouvernorat | الولاية | Noms officiels arabes des 24 gouvernorats |

## À faire valider par un locuteur natif

Ces choix sont naturels mais ont une alternative crédible ; ils méritent une relecture avant une mise en production :

1. **صيغة** pour « formule » (alternative : « فورمول »).
2. **حادث** pour « sinistre » (alternative : garder « sinistre » en lettres latines).
3. **تسعيرة** pour « devis » (alternative : « devis »).
4. **التأمين الصغير** pour « micro-assurance » (alternative : « التأمين الأصغر » utilisé dans certains textes officiels).
5. **مأكَّد** pour « vérifié » (alternative : « متحقّق منو »).
6. Les textes juridiques de la page Sources (respect des conditions d'utilisation, robots.txt) : vérifier le ton.

Les chiffres restent en chiffres occidentaux (usage tunisien), et les dates au format jj/mm/aaaa.
