import { ArrowRight, BadgeCheck, MapPin, Search, ShieldCheck, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { LinkButton, Skeleton, Rich } from '../components/ui'
import { CategoryIcon } from '../lib/icons'
import { CATEGORIES } from '../lib/labels'
import { useApi } from '../lib/useApi'
import { useI18n } from '../i18n'

const PICKS = ['health', 'vehicle', 'property', 'agricultural', 'life', 'accident']

export default function Home() {
  const { t } = useI18n()
  const [q, setQ] = useState('')
  const nav = useNavigate()
  const { data: k } = useApi('/kpi/')
  const count = (code) => k?.catalogue.products_per_category.find((x) => x.code === code)?.count
  const covered = k?.coverage.agencies_per_governorate.filter((g) => g.agencies > 0).length

  return (
    <div className="space-y-16 sm:space-y-20">
      {/* Question d'entrée : que voulez-vous protéger ? */}
      <section className="-mx-4 -mt-8 bg-indigo-800 px-4 pb-12 pt-12 text-white sm:-mx-6 sm:-mt-10 sm:px-6 sm:pb-16 sm:pt-16">
        <div className="mx-auto max-w-7xl">
          <div className="grid grid-cols-1 gap-10 lg:grid-cols-[1fr_1.05fr] lg:items-center">
            <div>
              <h1 className="max-w-xl text-[34px] font-semibold leading-[1.1] tracking-tight text-white sm:text-[46px]">
                {t('Que voulez-vous protéger ?')}
              </h1>
              <p className="mt-4 max-w-lg text-[17px] text-indigo-100">
                {<Rich text={t("**Comparez** les assurances tunisiennes et **trouvez l'agence** la plus proche.")} />}
              </p>
              <form role="search" onSubmit={(e) => { e.preventDefault(); nav(`/produits${q.trim() ? `?search=${encodeURIComponent(q.trim())}` : ''}`) }}
                className="mt-7 flex max-w-lg rounded-[14px] bg-white p-1.5 shadow-[var(--shadow-float)]">
                <label htmlFor="home-search" className="sr-only">{t('Rechercher une assurance')}</label>
                <Search className="ms-2.5 mt-3 h-5 w-5 shrink-0 text-muted" aria-hidden />
                <input id="home-search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('Ex. hospitalisation, grêle, voiture')}
                  className="h-11 min-w-0 flex-1 bg-transparent px-3 text-[15px] text-ink placeholder:text-slate-400 focus:outline-none" />
                <button className="h-11 rounded-[10px] bg-saffron-500 px-5 text-sm font-semibold text-indigo-950 hover:bg-saffron-600 hover:text-white">{t('Rechercher')}</button>
              </form>
              <p className="mt-4 flex items-center gap-2 text-sm text-indigo-100">
                <BadgeCheck className="h-4 w-4 text-saffron-500" aria-hidden />
                {<Rich text={t('Chaque information a sa **source officielle**.')} />}
              </p>
            </div>

            <div>
              <p className="mb-3 text-sm text-indigo-100">{t('Choisissez votre situation :')}</p>
              <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                {PICKS.map((code) => {
                  const c = CATEGORIES.find((x) => x.code === code)
                  return (
                    <li key={code}>
                      <Link to={`/recommandation?category=${code}`}
                        className="group flex h-full flex-col rounded-[14px] border border-white/15 bg-white/[0.06] p-4 transition-colors hover:border-saffron-500 hover:bg-white/[0.12]">
                        <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-white text-indigo-800"><CategoryIcon code={code} /></span>
                        <span className="mt-3 font-semibold text-white">{t(c.label)}</span>
                        <span className="mt-0.5 text-xs leading-snug text-indigo-100">{t(c.hint)}</span>
                      </Link>
                    </li>
                  )
                })}
              </ul>
              <Link to="/recommandation" className="mt-4 inline-flex items-center gap-2 text-sm font-semibold text-saffron-500 hover:underline">
                {t('Je ne sais pas encore, aidez-moi')} <ArrowRight className="h-4 w-4 rtl:-scale-x-100" aria-hidden />
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Chiffres réels de la base */}
      <section aria-labelledby="h-chiffres" className="grid gap-px overflow-hidden rounded-[var(--radius-panel)] border border-line bg-line sm:grid-cols-4">
        <h2 id="h-chiffres" className="sr-only">{t('La plateforme en chiffres')}</h2>
        {[
          [k?.catalogue.products_total, 'produits d\'assurance détaillés'],
          [k?.coverage.agencies_total, 'agences et points de vente'],
          [k?.catalogue.companies_listed, 'organismes référencés'],
          [covered != null ? `${covered} / 24` : null, 'gouvernorats couverts'],
        ].map(([v, l]) => (
          <div key={l} className="bg-white px-6 py-6">
            {v == null ? <Skeleton className="h-8 w-20" /> : <p className="text-[30px] font-semibold leading-none text-indigo-800 tabular">{v}</p>}
            <p className="mt-2 text-sm text-muted">{t(l)}</p>
          </div>
        ))}
      </section>

      {/* Parcours */}
      <section aria-labelledby="h-parcours" className="grid grid-cols-1 gap-10 lg:grid-cols-[0.8fr_1.2fr]">
        <div>
          <h2 id="h-parcours" className="text-[26px] font-semibold leading-tight">{t('Trois étapes, sans compte ni mot de passe')}</h2>
          <p className="mt-3 text-muted">{<Rich text={t('Des règles **simples et publiques**. Vous voyez **pourquoi** chaque produit vous est proposé.')} />}</p>
          <LinkButton to="/recommandation" icon={Sparkles} className="mt-6">{t('Commencer')}</LinkButton>
        </div>
        <ol className="grid gap-4 sm:grid-cols-3">
          {[
            ['Décrivez votre situation', 'Activité, gouvernorat, revenus.'],
            ['Comparez les propositions', 'Avec les raisons et les garanties.'],
            ['Soyez rappelé', 'Laissez votre numéro.'],
          ].map(([title, d], i) => (
            <li key={title} className="rounded-[var(--radius-panel)] border border-line bg-white p-5">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-50 text-sm font-semibold text-indigo-800">{i + 1}</span>
              <p className="mt-4 font-semibold">{t(title)}</p>
              <p className="mt-1 text-sm text-muted">{t(d)}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* Toutes les catégories */}
      <section aria-labelledby="h-categories">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="h-categories" className="text-[26px] font-semibold">{t("Parcourir par type d'assurance")}</h2>
          <Link to="/produits" className="inline-flex items-center gap-1.5 text-sm font-semibold text-indigo-700 hover:underline">{t('Tout le catalogue')} <ArrowRight className="h-4 w-4 rtl:-scale-x-100" aria-hidden /></Link>
        </div>
        <ul className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {CATEGORIES.map((c) => (
            <li key={c.code}>
              <Link to={`/produits?category=${c.code}`} className="flex items-center gap-3 rounded-[var(--radius-panel)] border border-line bg-white p-4 hover:border-indigo-600/50">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700"><CategoryIcon code={c.code} /></span>
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold">{t(c.label)}</span>
                  <span className="block text-xs text-muted tabular">{count(c.code) != null ? t('{n} produits', { n: count(c.code) }) : ' '}</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      {/* Agences + confiance */}
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Link to="/agences" className="group flex gap-5 rounded-[var(--radius-panel)] border border-line bg-white p-6 hover:border-indigo-600/50">
          <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-olive-50 text-olive-700"><MapPin className="h-6 w-6" aria-hidden /></span>
          <span>
            <span className="block text-lg font-semibold">{t('Trouver une agence près de chez vous')}</span>
            <span className="mt-1 block text-sm text-muted">{t('Adresse, téléphone et itinéraire.')}</span>
            <span className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-indigo-700 group-hover:underline">{t('Ouvrir la carte')} <ArrowRight className="h-4 w-4 rtl:-scale-x-100" aria-hidden /></span>
          </span>
        </Link>
        <Link to="/sources" className="group flex gap-5 rounded-[var(--radius-panel)] border border-line bg-white p-6 hover:border-indigo-600/50">
          <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-saffron-50 text-saffron-600"><ShieldCheck className="h-6 w-6" aria-hidden /></span>
          <span>
            <span className="block text-lg font-semibold">{t("D'où viennent ces informations ?")}</span>
            <span className="mt-1 block text-sm text-muted">{<Rich text={t("**Rien n'est inventé.** Ce qui manque est signalé.")} />}</span>
            <span className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-indigo-700 group-hover:underline">{t('Voir la méthode')} <ArrowRight className="h-4 w-4 rtl:-scale-x-100" aria-hidden /></span>
          </span>
        </Link>
      </section>
    </div>
  )
}
