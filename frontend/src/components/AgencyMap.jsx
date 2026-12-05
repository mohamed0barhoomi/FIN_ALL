import L from 'leaflet'
import 'leaflet.markercluster'
import 'leaflet/dist/leaflet.css'
import 'leaflet.markercluster/dist/MarkerCluster.css'
import 'leaflet.markercluster/dist/MarkerCluster.Default.css'
import { useEffect, useRef } from 'react'
import { MapContainer, TileLayer, useMap } from 'react-leaflet'
import { useI18n } from '../i18n'
import { PRECISION } from '../lib/labels'

const TUNISIA = [34.2, 9.6]
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c])
const dot = (cls) => L.divIcon({ className: '', html: `<div class="agency-pin ${cls}"></div>`, iconSize: [24, 24], iconAnchor: [12, 12], popupAnchor: [0, -8] })

function Clusters({ agencies, focusId, onSelect, t }) {
  const map = useMap()
  const markers = useRef({})
  useEffect(() => {
    const group = L.markerClusterGroup({ chunkedLoading: true, maxClusterRadius: 50, showCoverageOnHover: false })
    markers.current = {}
    agencies.forEach((a) => {
      if (a.lat == null || a.lng == null) return
      const approx = a.location_precision === 'locality'
      const m = L.marker([a.lat, a.lng], { icon: dot(a.id === focusId ? 'focus' : approx ? 'approx' : 'exact'), title: a.name })
      m.bindPopup(
        `<div style="min-width:210px" dir="auto">
          <div style="font-weight:600;color:#161b2e">${esc(a.name)}</div>
          <div style="color:#5b6475">${esc(a.company_name)}</div>
          <div style="margin-top:4px;color:#5b6475">${esc([a.locality, a.governorate && t(a.governorate)].filter(Boolean).join(', '))}</div>
          <div style="margin-top:4px;font-size:12px;color:${approx ? '#c9821e' : '#3f7d5c'}">${esc(t(PRECISION[a.location_precision]))}</div>
          <div style="margin-top:10px;display:flex;gap:14px;font-weight:600">
            <a href="#fiche" data-agency="${esc(a.id)}" style="color:#2d3f8a">${esc(t('Voir la fiche'))}</a>
            <a href="https://www.openstreetmap.org/directions?to=${a.lat}%2C${a.lng}" target="_blank" rel="noreferrer" style="color:#2d3f8a">${esc(t('Itinéraire'))}</a>
          </div>
        </div>`,
      )
      m.on('popupopen', (e) => {
        const link = e.popup.getElement()?.querySelector('[data-agency]')
        if (link) link.onclick = (ev) => { ev.preventDefault(); onSelect?.(a.id) }
      })
      markers.current[a.id] = m
      group.addLayer(m)
    })
    map.addLayer(group)
    if (focusId && markers.current[focusId]) {
      const m = markers.current[focusId]
      group.zoomToShowLayer(m, () => m.openPopup())
    }
    return () => { map.removeLayer(group) }
  }, [agencies, focusId, map, onSelect, t])
  return null
}

function MeMarker({ me, t }) {
  const map = useMap()
  useEffect(() => {
    if (!me) return undefined
    const m = L.marker([me.lat, me.lng], { icon: dot('me'), title: t('Votre position') }).bindPopup(t('Votre position')).addTo(map)
    map.setView([me.lat, me.lng], 12)
    return () => { map.removeLayer(m) }
  }, [me, map, t])
  return null
}

export default function AgencyMap({ agencies, focusId, me, onSelect, height = '520px' }) {
  const { t } = useI18n()
  return (
    <div dir="ltr" className="isolate overflow-hidden rounded-[var(--radius-panel)] border border-line" style={{ height }}>
      <MapContainer center={TUNISIA} zoom={6} scrollWheelZoom style={{ height: '100%', width: '100%' }}>
        <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
        <Clusters agencies={agencies} focusId={focusId} onSelect={onSelect} t={t} />
        <MeMarker me={me} t={t} />
      </MapContainer>
    </div>
  )
}
