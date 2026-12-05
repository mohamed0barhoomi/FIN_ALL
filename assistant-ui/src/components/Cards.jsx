// Product cards are drawn from the platform data the backend returned with the reply, notion chips from the
// catalogue's own fiches; never from the reply text: a source cannot be invented by whoever wrote the text (SPEC "API contract").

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

// A product as the FinAll platform returned it with the reply: no field is filled in, a missing one is not shown.
export function ProductCard({ product, t }) {
  const status = product.status && product.status !== 'verified' ? (t.status?.[product.status] || product.status) : null;
  return (
    <article className="card offer" dir="auto">
      <header>
        <span className="cat">{product.category_label || product.category}</span>
        {status && <span className="badge fictif">{status}</span>}
      </header>
      <h3>{product.name}</h3>
      <p className="inst">{product.company_name}</p>
      {product.source_url && (
        <a className="chip source" href={product.source_url} target="_blank" rel="noreferrer noopener">{t.source}</a>
      )}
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
