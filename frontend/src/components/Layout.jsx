import { BarChart3, Building2, FileSearch, LayoutGrid, MapPin, Menu, Search, Sparkles, UserRound, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useI18n } from '../i18n'
import ChatbotWidget from './ChatbotWidget'
import CompareBar from './CompareBar'
import LanguageSwitch from './LanguageSwitch'
import { cx, Rich } from './ui'

const PRIMARY = [
  { to: '/recommandation', label: 'Trouver mon assurance', icon: Sparkles },
  { to: '/produits', label: 'Produits', icon: LayoutGrid },
  { to: '/agences', label: 'Agences', icon: MapPin },
  { to: '/compagnies', label: 'Compagnies', icon: Building2 },
  { to: '/indicateurs', label: 'Indicateurs', icon: BarChart3 },
]
const SECONDARY = [{ to: '/sources', label: 'Sources des données', icon: FileSearch }]

function Logo({ light }) {
  const { t } = useI18n()
  return (
    <Link to="/" className="flex shrink-0 items-center gap-2.5" aria-label={t('FinAll Assurance, accueil')}>
      <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden>
        <rect width="32" height="32" rx="9" fill={light ? '#fff' : '#22306b'} />
        <path d="M16 6.5 24 9.6v6.1c0 5-3.4 8.9-8 10.8-4.6-1.9-8-5.8-8-10.8V9.6z" fill="#e8a33d" />
        <path d="m12.3 16.2 2.6 2.6 5-5.3" stroke={light ? '#22306b' : '#fff'} strokeWidth="2.2" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <span dir="ltr" className={cx('text-[17px] font-semibold tracking-tight', light ? 'text-white' : 'text-indigo-900')}>FinAll <span className="font-normal">Assurance</span></span>
    </Link>
  )
}

function HeaderSearch({ onDone, id = 'global-search' }) {
  const { t } = useI18n()
  const [q, setQ] = useState('')
  const nav = useNavigate()
  return (
    <form role="search" onSubmit={(e) => { e.preventDefault(); if (q.trim()) { nav(`/produits?search=${encodeURIComponent(q.trim())}`); setQ(''); onDone?.() } }} className="relative w-full">
      <label htmlFor={id} className="sr-only">{t('Rechercher une assurance')}</label>
      <Search className="pointer-events-none absolute start-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" aria-hidden />
      <input id={id} value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('Rechercher : santé, récolte, auto…')}
        className="h-10 w-full rounded-[var(--radius-control)] border border-line bg-canvas ps-9 pe-3 text-sm placeholder:text-slate-400 focus:border-indigo-600 focus:bg-white focus:outline-none focus:ring-3 focus:ring-indigo-100" />
    </form>
  )
}

export default function Layout() {
  const { t } = useI18n()
  const [menu, setMenu] = useState(false)
  const { pathname } = useLocation()
  useEffect(() => { window.scrollTo(0, 0); setMenu(false) }, [pathname])
  const link = ({ isActive }) => cx('relative flex h-16 items-center px-3 text-sm font-medium whitespace-nowrap transition-colors',
    isActive ? 'text-indigo-800 after:absolute after:inset-x-3 after:bottom-0 after:h-0.5 after:rounded-full after:bg-indigo-800' : 'text-muted hover:text-ink')
  return (
    <div className="flex min-h-screen flex-col">
      <a href="#contenu" className="sr-only focus:not-sr-only focus:fixed focus:start-4 focus:top-4 focus:z-[4000] focus:rounded-lg focus:bg-white focus:px-4 focus:py-2">{t('Aller au contenu')}</a>
      <header className="sticky top-0 z-[1100] border-b border-line bg-white/95 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-7xl items-center gap-2 px-3 sm:gap-4 sm:px-6">
          <Logo />
          <nav className="hidden items-center xl:flex" aria-label={t('Navigation principale')}>
            {PRIMARY.map((n) => <NavLink key={n.to} to={n.to} className={link}>{t(n.label)}</NavLink>)}
          </nav>
          <div className="ms-auto hidden w-56 2xl:block"><HeaderSearch /></div>
          <Link to="/produits" state={{ focusSearch: true }} aria-label={t('Rechercher une assurance')} title={t('Rechercher une assurance')}
            className="ms-auto hidden h-10 w-10 shrink-0 items-center justify-center rounded-[var(--radius-control)] border border-line text-ink hover:border-indigo-600 xl:flex 2xl:hidden">
            <Search className="h-4 w-4" aria-hidden />
          </Link>
          <LanguageSwitch className="hidden shrink-0 xl:flex 2xl:ms-0" />
          <NavLink to="/espace-client" className={({ isActive }) => cx('hidden shrink-0 items-center gap-2 whitespace-nowrap rounded-[var(--radius-control)] border px-3 py-2 text-sm font-semibold xl:flex', isActive ? 'border-indigo-800 bg-indigo-50 text-indigo-800' : 'border-line text-ink hover:border-indigo-600')}>
            <UserRound className="h-4 w-4" aria-hidden />{t('Mon espace')}
          </NavLink>
          <LanguageSwitch className="ms-auto xl:hidden" />
          <button className="shrink-0 rounded-lg p-2 text-ink xl:hidden" onClick={() => setMenu(true)} aria-label={t('Ouvrir le menu')} aria-expanded={menu}><Menu className="h-6 w-6" /></button>
        </div>
      </header>

      {menu && (
        <div className="fixed inset-0 z-[2500] xl:hidden" role="dialog" aria-modal="true" aria-label={t('Menu')}>
          <div className="absolute inset-0 bg-indigo-950/40" onClick={() => setMenu(false)} />
          <div className="absolute inset-y-0 end-0 flex w-[86%] max-w-sm flex-col overflow-y-auto bg-white p-5 shadow-[var(--shadow-float)]">
            <div className="mb-5 flex items-center justify-between"><Logo /><button onClick={() => setMenu(false)} aria-label={t('Fermer le menu')} className="rounded-lg p-2"><X className="h-6 w-6" /></button></div>
            <HeaderSearch id="mobile-search" onDone={() => setMenu(false)} />
            <nav className="mt-5 flex flex-col gap-1" aria-label={t('Navigation mobile')}>
              {[...PRIMARY, { to: '/espace-client', label: 'Mon espace', icon: UserRound }, ...SECONDARY].map(({ to, label, icon: Icon }) => (
                <NavLink key={to} to={to} className={({ isActive }) => cx('flex items-center gap-3 rounded-lg px-3 py-3 font-medium', isActive ? 'bg-indigo-50 text-indigo-800' : 'text-ink hover:bg-canvas')}>
                  <Icon className="h-5 w-5" aria-hidden />{t(label)}
                </NavLink>
              ))}
            </nav>
          </div>
        </div>
      )}

      <main id="contenu" className="mx-auto w-full max-w-7xl flex-1 px-4 pb-32 pt-8 sm:px-6 sm:pt-10">
        <Outlet />
      </main>

      <footer className="border-t border-line bg-white">
        <div className="mx-auto grid max-w-7xl gap-8 px-4 py-10 sm:px-6 md:grid-cols-[1.4fr_1fr_1fr]">
          <div className="max-w-sm">
            <Logo />
            <p className="mt-3 text-sm text-muted">{<Rich text={t('Trouver une assurance adaptée en Tunisie et savoir **où souscrire**. Projet du hackathon FinAll.')} />}</p>
          </div>
          <nav aria-label={t('Découvrir')}>
            <p className="text-sm font-semibold">{t('Découvrir')}</p>
            <ul className="mt-3 space-y-2 text-sm text-muted">{PRIMARY.map((n) => <li key={n.to}><Link className="hover:text-indigo-800" to={n.to}>{t(n.label)}</Link></li>)}</ul>
          </nav>
          <nav aria-label={t('Transparence')}>
            <p className="text-sm font-semibold">{t('Transparence')}</p>
            <ul className="mt-3 space-y-2 text-sm text-muted">
              {SECONDARY.map((n) => <li key={n.to}><Link className="hover:text-indigo-800" to={n.to}>{t(n.label)}</Link></li>)}
              <li><Link className="hover:text-indigo-800" to="/espace-client">{t('Mon espace')}</Link></li>
            </ul>
          </nav>
        </div>
        <div className="border-t border-line">
          <p className="mx-auto max-w-7xl px-4 py-4 text-xs text-muted sm:px-6">{<Rich text={t('Sources : **sites officiels** et FTUSA. **Pas de tarifs publiés** : demandez un devis en agence.')} />}</p>
        </div>
      </footer>
      <CompareBar />
      <ChatbotWidget />
    </div>
  )
}
