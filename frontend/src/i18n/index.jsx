import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { load, save } from '../lib/storage'
import { translateApiMessage } from './apiMessages'
import TN from './tn'

/**
 * Langues de l'interface.
 * - fr : français (langue source : les clés du dictionnaire sont les textes français)
 * - tn : derja tunisienne, écrite en arabe, de droite à gauche
 * Les données des compagnies (noms et descriptions de produits, adresses) restent
 * dans la langue où elles ont été publiées : elles ne sont jamais traduites.
 */
export const LANGS = {
  fr: { code: 'fr', htmlLang: 'fr', dir: 'ltr', label: 'Français', short: 'FR' },
  tn: { code: 'tn', htmlLang: 'ar-TN', dir: 'rtl', label: 'تونسي', short: 'تونسي' },
}
const DICTS = { tn: TN }

const Ctx = createContext(null)

function interpolate(text, vars) {
  if (!vars) return text
  return text.replace(/\{(\w+)\}/g, (m, k) => (vars[k] ?? m))
}

const missing = new Set()

export function I18nProvider({ children }) {
  const [lang, setLangState] = useState(() => {
    const saved = load('finall.lang', 'fr')
    return LANGS[saved] ? saved : 'fr'
  })
  useEffect(() => {
    const l = LANGS[lang]
    document.documentElement.lang = l.htmlLang
    document.documentElement.dir = l.dir
    save('finall.lang', lang)
  }, [lang])

  const t = useCallback((text, vars) => {
    if (text == null) return text
    const dict = DICTS[lang]
    if (!dict) return interpolate(text, vars)
    const out = dict[text]
    if (out == null) {
      if (import.meta.env.DEV && !missing.has(text)) { missing.add(text); console.warn('[i18n] traduction manquante :', text) }
      return interpolate(text, vars)
    }
    return interpolate(out, vars)
  }, [lang])

  /** Traduit un message produit par l'API en français (raisons, notifications, erreurs). */
  const tApi = useCallback((text) => {
    if (lang === 'fr' || !text) return text
    const known = (k) => DICTS[lang]?.[k] != null
    return translateApiMessage(String(text), t, known)
  }, [lang, t])

  const value = useMemo(() => ({
    lang, dir: LANGS[lang].dir, isRtl: LANGS[lang].dir === 'rtl', t, tApi,
    setLang: (l) => LANGS[l] && setLangState(l),
    formatDate: (d, withTime) => {
      const date = new Date(d)
      if (Number.isNaN(date.getTime())) return ''
      const day = date.toLocaleDateString('fr-FR')
      return withTime ? `${day} ${date.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}` : day
    },
  }), [lang, t, tApi])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export const useI18n = () => useContext(Ctx)
