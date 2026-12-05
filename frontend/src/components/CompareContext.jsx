import { createContext, useContext, useEffect, useState } from 'react'
import { load, save } from '../lib/storage'

const Ctx = createContext(null)
const MAX = 3

export function CompareProvider({ children }) {
  const [items, setItems] = useState(() => load('finall.compare', []))
  useEffect(() => save('finall.compare', items), [items])
  const toggle = (p) => setItems((cur) => {
    if (cur.some((x) => x.id === p.id)) return cur.filter((x) => x.id !== p.id)
    if (cur.length >= MAX) return cur
    return [...cur, { id: p.id, name: p.name, company: p.company?.name || p.company_name }]
  })
  const value = { items, toggle, has: (id) => items.some((x) => x.id === id), clear: () => setItems([]), full: items.length >= MAX }
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export const useCompare = () => useContext(Ctx)
