import { useCallback, useEffect, useState } from 'react'
import { api } from './api'

/** Charge une ressource de l'API ; se recharge quand `key` change. */
export function useApi(path, params, deps = []) {
  const [state, setState] = useState({ data: null, loading: true, error: null })
  const key = JSON.stringify([path, params])
  const load = useCallback(() => {
    if (!path) { setState({ data: null, loading: false, error: null }); return () => {} }
    let alive = true
    setState((s) => ({ ...s, loading: true, error: null }))
    api(path, { params })
      .then((data) => alive && setState({ data, loading: false, error: null }))
      .catch((error) => alive && setState({ data: null, loading: false, error }))
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, ...deps])
  useEffect(() => load(), [load])
  return { ...state, reload: load }
}
