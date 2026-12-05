// Offer cards and notion chips are drawn from the ids the backend returned and the catalogue's own fiches,
// never from the reply text: a source cannot be invented by whoever wrote the text (SPEC "API contract").

function amountLine(o, t) {
  const parts = [];
  if (o.montant_min_dt != null || o.montant_max_dt != null) {
    const lo = o.montant_min_dt != null ? o.montant_min_dt : '…';
    const hi = o.montant_max_dt != null ? o.montant_max_dt : '…';
    parts.push(`${t.fields.montant} : ${lo} – ${hi} DT`);
  }
  if (o.prime_dt_mois != null) parts.push(`${t.fields.prime} : ${o.prime_dt_mois} ${t.fields.parMois}`);
  if (o.mensualite_min_dt != null) parts.push(`${t.fields.mensualite} ${o.mensualite_min_dt} ${t.fields.parMois}`);
  if (o.duree_min_mois != null || o.duree_max_mois != null) {
    const lo = o.duree_min_mois != null ? o.duree_min_mois : '…';
    const hi = o.duree_max_mois != null ? o.duree_max_mois : '…';
    parts.push(`${t.fields.duree} : ${lo} – ${hi} ${t.fields.mois}`);
  }
  return parts;
}

export function SourceChip({ source, t }) {
  const label = `${t.source} : ${source.titre} (${source.date})`;
  return source.url ? (
    <a className="chip source" href={source.url} target="_blank" rel="noreferrer noopener">{label}</a>
  ) : (
    <span className="chip source">{label}</span>
  );
}

export function FictifBadge({ t }) {
  return <span className="badge fictif">{t.fictif}</span>;
}

export function OfferCard({ offer, fictif, t }) {
  return (
    <article className="card offer" dir="auto">
      <header>
        <span className="cat">{t.categories[offer.categorie] || offer.categorie}</span>
        {fictif && <FictifBadge t={t} />}
      </header>
      <h3>{offer.nom}</h3>
      <p className="inst">{offer.institution}</p>
      <ul className="facts">
        {amountLine(offer, t).map((line) => <li key={line}>{line}</li>)}
      </ul>
      <SourceChip source={offer.source} t={t} />
    </article>
  );
}

export function NotionCard({ notion, fictif, t }) {
  return (
    <article className="card notion" dir="auto">
      <header>
        <span className="cat">{t.notion}</span>
        {fictif && <FictifBadge t={t} />}
      </header>
      <h3>{notion.titre}</h3>
      <SourceChip source={notion.source} t={t} />
    </article>
  );
}
