import { Building2, ChevronDown, Search, SlidersHorizontal, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import ProductCard from '../components/ProductCard'
import { Button, EmptyState, ErrorState, Field, PageHeader, Select, SkeletonList, cx, Rich } from '../components/ui'
import { api } from '../lib/api'
import { CATEGORIES, SEGMENTS } from '../lib/labels'
import { useApi } from '../lib/useApi'
import { useI18n } from '../i18n'

const FILTER_KEYS = ['category', 'company', 'segment', 'microinsurance', 'takaful', 'kashy']

function Filters({ get, set, companies }) {
  const { t } = useI18n()
  return (
    <div className="space-y-4">
      <Field label={t("Type d'assurance")}>{(a) => <Select {...a} value={get('category')} onChange={(e) => set('category', e.target.value)} placeholder={t('Tous les types')} options={CATEGORIES.map((c) => ({ value: c.code, label: t(c.long) }))} />}</Field>
      <Field label={t('Pour qui ?')}>{(a) => <Select {...a} value={get('segment')} onChange={(e) => set('segment', e.target.value)} placeholder={t('Tout le monde')} options={SEGMENTS.map((s) => ({ value: s.code, label: t(s.label) }))} />}</Field>
      <Field label={t('Compagnie')}>{(a) => <Select {...a} value={get('company')} onChange={(e) => set('company', e.target.value)} placeholder={t('Toutes les compagnies')} options={companies.map((c) => ({ value: c.id, label: c.name }))} />}</Field>
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">{t('Type de contrat')}</legend>
        {[['microinsurance', 'Micro-assurance uniquement'], ['takaful', 'Takaful (finance islamique) uniquement'], ['kashy', 'Peut assurer un microcrédit Kashy']].map(([k, l]) => (
          <label key={k} className="flex cursor-pointer items-center gap-2.5 text-sm">
            <input type="checkbox" className="h-4 w-4 accent-indigo-800" checked={get(k) === 'true'} onChange={(e) => set(k, e.target.checked ? 'true' : '')} />{t(l)}
          </label>
        ))}
      </fieldset>
    </div>
  )
}

/** Charge toutes les pages de résultats (100 par appel) pour pouvoir les regrouper par compagnie. */
function useAllProducts(params) {
  const key = JSON.stringify(params)
  const [state, setState] = useState({ data: null, loading: true, error: null })
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let alive = true
    setState((s) => ({ ...s, loading: true, error: null }))
    ;(async () => {
      const results = []
      for (let page = 1; page <= 10; page += 1) {
        const r = await api('/products/', { params: { ...params, page, page_size: 100 } })
        results.push(...r.results)
        if (!r.next) break
      }
      return results
    })()
      .then((results) => alive && setState({ data: { count: results.length, results }, loading: false, error: null }))
      .catch((error) => alive && setState({ data: null, loading: false, error }))
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, tick])
  return { ...state, reload: () => setTick((n) => n + 1) }
}

/** Regroupe les produits par compagnie, dans l'ordre renvoyé par l'API. */
function groupByCompany(products) {
  const groups = new Map()
  for (const p of products) {
    const id = p.company?.id || '—'
    if (!groups.has(id)) groups.set(id, { company: p.company, products: [] })
    groups.get(id).products.push(p)
  }
  return [...groups.values()]
}

function CompanyGroup({ group, open, onToggle }) {
  const { t } = useI18n()
  const { company, products } = group
  const panelId = `company-${company?.id}`
  return (
    <section className="rounded-[var(--radius-panel)] border border-line bg-white" aria-labelledby={`${panelId}-title`}>
      <div className="flex items-center gap-3 p-4 sm:px-5">
        <button type="button" onClick={onToggle} aria-expanded={open} aria-controls={panelId}
          className="flex min-w-0 flex-1 items-center gap-3 text-start focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-indigo-100 rounded-lg">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700"><Building2 className="h-5 w-5" aria-hidden /></span>
          <span className="min-w-0 flex-1">
            <span id={`${panelId}-title`} className="block truncate text-[16px] font-semibold" dir="auto">{company?.name}</span>
            <span className="block text-sm text-muted">{t(products.length > 1 ? '{n} produits' : '{n} produit', { n: products.length })}</span>
          </span>
          <ChevronDown className={cx('h-5 w-5 shrink-0 text-muted transition-transform', open && 'rotate-180')} aria-hidden />
        </button>
        {company?.id && <Link to={`/compagnies/${encodeURIComponent(company.id)}`} className="hidden shrink-0 text-sm font-medium text-indigo-700 hover:underline sm:inline">{t('Voir la compagnie')}</Link>}
      </div>
      {open && <div id={panelId} className="space-y-3 border-t border-line bg-canvas/60 p-3 sm:p-4">{products.map((p) => <ProductCard key={p.id} product={p} hideCompany />)}</div>}
    </section>
  )
}

export default function Catalogue() {
  const { t } = useI18n()
  const [params, setParams] = useSearchParams()
  const get = (k) => params.get(k) || ''
  const [text, setText] = useState(get('search'))
  const [drawer, setDrawer] = useState(false)
  const location = useLocation()
  const searchRef = useRef(null)
  useEffect(() => { if (location.state?.focusSearch) searchRef.current?.focus() }, [location.key, location.state])
  useEffect(() => { setText(params.get('search') || '') }, [params])
  const set = (k, v) => {
    const next = new URLSearchParams(params)
    if (v) next.set(k, v); else next.delete(k)
    setParams(next)
  }
  const companies = useApi('/companies/', { page_size: 50 })
  const { data, loading, error, reload } = useAllProducts({
    search: get('search'), category: get('category'), company: get('company'), segment: get('segment'),
    microinsurance: get('microinsurance'), takaful: get('takaful'), kashy: get('kashy'),
  })
  const groups = useMemo(() => groupByCompany(data?.results || []), [data])
  // Ouvert par défaut : toutes les compagnies si la liste est courte, sinon la première seulement.
  const [openIds, setOpenIds] = useState(null)
  useEffect(() => { setOpenIds(null) }, [data])
  const defaultOpen = (i) => (data?.count || 0) <= 30 || i === 0
  const isOpen = (g, i) => (openIds ? openIds.has(g.company?.id) : defaultOpen(i))
  const toggle = (g, i) => setOpenIds((cur) => {
    const next = new Set(cur || groups.filter((x, j) => defaultOpen(j)).map((x) => x.company?.id))
    if (next.has(g.company?.id)) next.delete(g.company?.id); else next.add(g.company?.id)
    return next
  })
  const allOpen = groups.length > 0 && groups.every((g, i) => isOpen(g, i))
  const setAll = (open) => setOpenIds(new Set(open ? groups.map((g) => g.company?.id) : []))
  const listed = (companies.data?.results || []).filter((c) => c.products_status === 'listed')
  const active = FILTER_KEYS.filter((k) => get(k))
  const labelFor = (k) => {
    const v = get(k)
    if (k === 'category') return t(CATEGORIES.find((c) => c.code === v)?.label)
    if (k === 'segment') return t(SEGMENTS.find((s) => s.code === v)?.label)
    if (k === 'company') return listed.find((c) => c.id === v)?.name || v
    if (k === 'microinsurance') return t('Micro-assurance')
    if (k === 'takaful') return t('Takaful')
    if (k === 'kashy') return t('Compatible Kashy')
    return v
  }
  const clearAll = () => { setText(''); setParams({}) }

  return (
    <div>
      <PageHeader title={t("Produits d'assurance")} description={<Rich text={t('**Aucun prix affiché** : les compagnies ne publient pas leurs tarifs.')} />} />

      <form role="search" onSubmit={(e) => { e.preventDefault(); set('search', text.trim()) }} className="mb-6 flex gap-2">
        <div className="relative flex-1">
          <label htmlFor="cat-search" className="sr-only">{t('Rechercher dans les produits')}</label>
          <Search className="pointer-events-none absolute start-3.5 top-1/2 h-5 w-5 -translate-y-1/2 text-muted" aria-hidden />
          <input id="cat-search" ref={searchRef} value={text} onChange={(e) => setText(e.target.value)} placeholder={t('Rechercher un produit, une garantie ou une compagnie')}
            className="h-12 w-full rounded-[var(--radius-control)] border border-line bg-white ps-11 pe-10 text-[15px] focus:border-indigo-600 focus:outline-none focus:ring-3 focus:ring-indigo-100" />
          {text && <button type="button" onClick={() => { setText(''); set('search', '') }} aria-label={t('Effacer la recherche')} className="absolute end-3 top-1/2 -translate-y-1/2 rounded p-1 text-muted hover:text-ink"><X className="h-4 w-4" /></button>}
        </div>
        <Button type="submit" size="lg">{t('Rechercher')}</Button>
      </form>

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-[260px_1fr]">
        <aside className="hidden lg:block" aria-label={t('Filtres')}>
          <div className="sticky top-24 rounded-[var(--radius-panel)] border border-line bg-white p-5">
            <div className="mb-4 flex items-center justify-between"><h2 className="font-semibold">{t('Filtres')}</h2>{active.length > 0 && <button onClick={clearAll} className="text-sm font-medium text-indigo-700 hover:underline">{t('Réinitialiser')}</button>}</div>
            <Filters get={get} set={set} companies={listed} />
          </div>
        </aside>

        <section aria-label={t('Résultats')}>
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <p className="me-auto text-sm text-muted" aria-live="polite">
              {data ? <>{t(data.count > 1 ? '{n} produits' : '{n} produit', { n: data.count })} {t(groups.length > 1 ? 'chez {n} compagnies' : 'chez {n} compagnie', { n: groups.length })}{get('search') && <> {t('pour « {q} »', { q: get('search') })}</>}</> : ' '}
            </p>
            {groups.length > 1 && <Button variant="ghost" size="sm" onClick={() => setAll(!allOpen)}>{allOpen ? t('Tout replier') : t('Tout déplier')}</Button>}
            <Button variant="secondary" size="sm" icon={SlidersHorizontal} className="lg:hidden" onClick={() => setDrawer(true)}>{t('Filtres')}{active.length ? ` (${active.length})` : ''}</Button>
          </div>
          {active.length > 0 && (
            <ul className="mb-4 flex flex-wrap gap-2" aria-label={t('Filtres actifs')}>
              {active.map((k) => (
                <li key={k}><button onClick={() => set(k, '')} className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-sm font-medium text-indigo-800 hover:bg-indigo-100" aria-label={t('Retirer le filtre {name}', { name: labelFor(k) })}>{labelFor(k)}<X className="h-3.5 w-3.5" aria-hidden /></button></li>
              ))}
            </ul>
          )}
          <ErrorState error={error} onRetry={reload} />
          {loading ? <SkeletonList rows={5} /> : data && (
            data.count === 0 ? (
              <EmptyState title={t('Aucun produit ne correspond')} action={<Button variant="secondary" onClick={clearAll}>{t('Effacer les filtres')}</Button>}>
                {get('microinsurance') ? <Rich text={t("**Aucun produit de micro-assurance** n'est publié pour l'instant.")} /> : t('Essayez avec moins de filtres ou un autre mot-clé.')}
              </EmptyState>
            ) : (
              <>
                <div className="space-y-3">{groups.map((g, i) => <CompanyGroup key={g.company?.id || i} group={g} open={isOpen(g, i)} onToggle={() => toggle(g, i)} />)}</div>
              </>
            )
          )}
        </section>
      </div>

      {drawer && (
        <div className="fixed inset-0 z-[2500] lg:hidden" role="dialog" aria-modal="true" aria-label={t('Filtres')}>
          <div className="absolute inset-0 bg-indigo-950/40" onClick={() => setDrawer(false)} />
          <div className={cx('absolute inset-x-0 bottom-0 max-h-[85vh] overflow-y-auto rounded-t-[20px] bg-white p-5')}>
            <div className="mb-4 flex items-center justify-between"><h2 className="text-lg font-semibold">{t('Filtres')}</h2><button onClick={() => setDrawer(false)} aria-label={t('Fermer')} className="rounded-lg p-1.5"><X className="h-5 w-5" /></button></div>
            <Filters get={get} set={set} companies={listed} />
            <div className="mt-6 flex gap-2">
              <Button variant="secondary" className="flex-1" onClick={clearAll}>{t('Réinitialiser')}</Button>
              <Button className="flex-1" onClick={() => setDrawer(false)}>{t('Voir {n} résultats', { n: data?.count ?? '' })}</Button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
