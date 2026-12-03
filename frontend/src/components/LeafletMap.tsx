import { useEffect, useRef } from 'react'
import L from 'leaflet'
import 'leaflet.heat'

export interface MapMarker {
  id: string | number
  lat: number
  lon: number
  title: string
  subtitle?: string
  color?: string
  status?: string
  is_synthetic?: boolean
}

export interface HeatPoint {
  lat: number
  lon: number
  weight?: number
}

interface LeafletMapProps {
  wardsGeoJson?: any
  roadsGeoJson?: any
  infraGeoJson?: any
  markers?: MapMarker[]
  heatPoints?: HeatPoint[]
  pickLocation?: { lat: number; lon: number } | null
  onPickLocation?: (lat: number, lon: number) => void
  onSelectMarker?: (id: string | number) => void
  height?: string
}

export function LeafletMap({
  wardsGeoJson,
  roadsGeoJson,
  infraGeoJson,
  markers = [],
  heatPoints = [],
  pickLocation,
  onPickLocation,
  onSelectMarker,
  height = '440px',
}: LeafletMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null)
  const mapRef = useRef<L.Map | null>(null)
  const layersRef = useRef<L.LayerGroup | null>(null)
  const onPickRef = useRef(onPickLocation)
  const onSelectRef = useRef(onSelectMarker)
  onPickRef.current = onPickLocation
  onSelectRef.current = onSelectMarker

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return
    const map = L.map(containerRef.current).setView([11.0168, 76.9558], 12)
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors | CCMC Wards',
      maxZoom: 19,
    }).addTo(map)
    const group = L.layerGroup().addTo(map)
    mapRef.current = map
    layersRef.current = group

    map.on('click', (e: L.LeafletMouseEvent) => {
      onPickRef.current?.(Number(e.latlng.lat.toFixed(6)), Number(e.latlng.lng.toFixed(6)))
    })

    return () => {
      map.remove()
      mapRef.current = null
      layersRef.current = null
    }
  }, [])

  useEffect(() => {
    const map = mapRef.current
    const group = layersRef.current
    if (!map || !group) return
    group.clearLayers()

    if (wardsGeoJson?.features?.length) {
      L.geoJSON(wardsGeoJson, {
        style: (feat) => {
          const cnt = feat?.properties?.complaint_count || 0
          return {
            color: '#0B2545',
            weight: 1.2,
            fillColor: cnt > 2 ? '#13A89E' : '#38bdf8',
            fillOpacity: cnt > 0 ? Math.min(0.38, 0.08 + cnt * 0.05) : 0.05,
          }
        },
        onEachFeature: (feat, layer) => {
          const p = feat.properties || {}
          layer.bindTooltip(
            `<strong>${p.ward_name || 'Ward'}</strong> (${p.zone_name || ''})<br/>Complaints: ${p.complaint_count ?? 0}`,
            { sticky: true }
          )
        },
      }).addTo(group)
    }

    if (roadsGeoJson?.features?.length) {
      L.geoJSON(roadsGeoJson, {
        style: (feat) => {
          const dept = String(feat?.properties?.candidate_department || '')
          const color = dept.includes('Highways') ? '#D97706' : '#0B2545'
          return { color, weight: 2.2, opacity: 0.72 }
        },
        onEachFeature: (feat, layer) => {
          const p = feat.properties || {}
          layer.bindPopup(
            `<div class="text-xs"><strong>${p.name}</strong><br/>Class: ${p.highway_class}<br/>Candidate Owner: ${p.candidate_department}<br/>Status: ${p.ownership_verification_status} (${Math.round((p.ownership_confidence || 0) * 100)}%)</div>`
          )
        },
      }).addTo(group)
    }

    if (infraGeoJson?.features?.length) {
      L.geoJSON(infraGeoJson, {
        pointToLayer: (_feat, latlng) =>
          L.circleMarker(latlng, { radius: 4.5, color: '#13A89E', fillColor: '#13A89E', fillOpacity: 0.85 }),
        style: () => ({ color: '#0284C7', weight: 2.2 }),
        onEachFeature: (feat, layer) => {
          const p = feat.properties || {}
          layer.bindPopup(
            `<div class="text-xs"><strong>${p.name}</strong><br/>Type: ${p.asset_type}<br/>Candidate Owner: ${p.candidate_department}</div>`
          )
        },
      }).addTo(group)
    }

    if (heatPoints.length > 0 && (L as any).heatLayer) {
      const pts = heatPoints.map((p) => [p.lat, p.lon, p.weight ?? 0.7])
      ;(L as any).heatLayer(pts, { radius: 26, blur: 18, maxZoom: 16 }).addTo(group)
    }

    for (const m of markers) {
      const color =
        m.color ||
        (m.status === 'VERIFIED_CLOSED'
          ? '#16A34A'
          : m.status === 'PING_PONG_FLAGGED' || m.status === 'DISPUTED' || m.status === 'CITIZEN_DISPUTED'
          ? '#DC2626'
          : '#D97706')
      const marker = L.circleMarker([m.lat, m.lon], {
        radius: 7,
        color: '#FFFFFF',
        weight: 2,
        fillColor: color,
        fillOpacity: 0.92,
      })
      marker.bindPopup(
        `<div class="text-xs space-y-1"><strong>${m.title}</strong><br/>${m.subtitle || ''}${
          m.is_synthetic ? '<br/><span style="color:#b45309;font-weight:600">[SYNTHETIC DEMO]</span>' : ''
        }</div>`
      )
      marker.on('click', () => onSelectRef.current?.(m.id))
      marker.addTo(group)
    }

    if (pickLocation) {
      L.circleMarker([pickLocation.lat, pickLocation.lon], {
        radius: 9,
        color: '#0B2545',
        weight: 2.5,
        fillColor: '#13A89E',
        fillOpacity: 0.9,
      })
        .bindTooltip(`Selected GPS: ${pickLocation.lat}, ${pickLocation.lon}`, { permanent: true })
        .addTo(group)
    }
  }, [wardsGeoJson, roadsGeoJson, infraGeoJson, markers, heatPoints, pickLocation])

  return <div ref={containerRef} style={{ height }} className="w-full rounded-xl border border-slate-200 overflow-hidden" />
}
