// En développement : même adresse que le site (Vite transmet /api au backend, voir vite.config.js).
// En production : VITE_API_BASE_URL si le backend est sur une autre adresse.
export const API_BASE = (import.meta.env.DEV ? '' : (import.meta.env.VITE_API_BASE_URL || '')).replace(/\/$/, '')

export class ApiError extends Error {
  constructor(message, status, data) {
    super(message)
    this.status = status
    this.data = data
  }
}

function firstMessage(data) {
  if (!data) return null
  if (typeof data === 'string') return data
  if (Array.isArray(data)) return firstMessage(data[0])
  if (data.detail) return firstMessage(data.detail)
  const key = Object.keys(data)[0]
  return key ? firstMessage(data[key]) : null
}

export async function api(path, { method = 'GET', body, params, form } = {}) {
  const url = new URL(API_BASE + '/api' + path, window.location.origin)
  if (params) {
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, v)
    })
  }
  const init = { method, headers: { Accept: 'application/json' } }
  if (form) init.body = form
  else if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json'
    init.body = JSON.stringify(body)
  }
  let res
  try {
    res = await fetch(url, init)
  } catch {
    throw new ApiError("Impossible de joindre le serveur. Vérifiez que le backend est démarré (" + (API_BASE || 'http://localhost:8000') + ").", 0)
  }
  const text = await res.text()
  let data = null
  try { data = text ? JSON.parse(text) : null } catch { data = text }
  if (!res.ok) {
    const msg = res.status === 404 ? (firstMessage(data) || 'Introuvable.') : (firstMessage(data) || `Erreur ${res.status}`)
    throw new ApiError(msg, res.status, data)
  }
  return data
}

export const mediaUrl = (path) => (!path ? null : path.startsWith('http') ? path : API_BASE + path)
