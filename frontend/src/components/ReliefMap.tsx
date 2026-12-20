import React from 'react'
import { MapContainer, TileLayer, CircleMarker, Popup, Tooltip } from 'react-leaflet'
import { ShieldCheck } from 'lucide-react'

interface MapMarker {
  org_id: string
  name: string
  org_type: string
  area_code: string
  area_name: string
  latitude: number
  longitude: number
  available_inventory: number
  safety_stock_units: number
  area_shortage: number
  people_affected: number
  max_urgency_score: number
  temperature_c?: number | null
  cold_wave_risk: string
  is_demo?: boolean
}

export const ReliefMap: React.FC<{ markers: MapMarker[]; height?: string }> = ({
  markers,
  height = '380px',
}) => {
  const center: [number, number] = markers.length
    ? [markers[0].latitude, markers[0].longitude]
    : [32.2, 76.5]

  const colorForMarker = (m: MapMarker) => {
    if (m.area_shortage > 150 || m.max_urgency_score >= 75) return '#EF4444'
    if (m.area_shortage > 0) return '#F59E0B'
    return '#14B8A6'
  }

  return (
    <div className="space-y-2.5">
      <div className="overflow-hidden rounded-2xl border border-slate-200 dark:border-slate-800" style={{ height }}>
        <MapContainer center={center} zoom={6} scrollWheelZoom={false} style={{ height: '100%', width: '100%' }}>
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          {markers.map((m) => (
            <CircleMarker
              key={m.org_id}
              center={[m.latitude, m.longitude]}
              radius={m.org_type === 'ngo' ? 14 : 10}
              pathOptions={{
                color: colorForMarker(m),
                fillColor: colorForMarker(m),
                fillOpacity: 0.72,
                weight: 2,
              }}
            >
              <Tooltip direction="top" offset={[0, -8]}>
                <span className="font-semibold">{m.area_code}</span> · {m.name}
              </Tooltip>
              <Popup>
                <div className="min-w-[210px] space-y-1 text-xs text-slate-800">
                  <p className="font-bold text-[#0F172A]">{m.name}</p>
                  <p className="text-slate-500">
                    {m.org_type.toUpperCase()} · {m.area_name}
                  </p>
                  <hr className="my-1 border-slate-200" />
                  <p>
                    <strong>Available Stock:</strong> {m.available_inventory} units (Safety: {m.safety_stock_units})
                  </p>
                  <p>
                    <strong>Area Shortage:</strong>{' '}
                    <span className={m.area_shortage > 0 ? 'font-semibold text-rose-600' : 'text-teal-600'}>
                      {m.area_shortage} units
                    </span>
                  </p>
                  <p>
                    <strong>People Affected:</strong> {m.people_affected}
                  </p>
                  <p>
                    <strong>Weather:</strong> {m.temperature_c ?? 'N/A'}°C · Cold-Wave Risk: {m.cold_wave_risk}
                  </p>
                  {m.is_demo && (
                    <p className="pt-1 text-[10px] font-medium text-sky-700">
                      Demo zone coordinates (no individual PII exposed)
                    </p>
                  )}
                </div>
              </Popup>
            </CircleMarker>
          ))}
        </MapContainer>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
        <div className="flex items-center gap-4">
          <span className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-rose-500" /> Critical Shortage
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-amber-500" /> Moderate Deficit
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-teal-500" /> Surplus / Balanced
          </span>
        </div>
        <span className="flex items-center gap-1 text-[11px]">
          <ShieldCheck className="h-3.5 w-3.5 text-teal-500" />
          Privacy-preserving: displays verified hubs & aggregated demand only.
        </span>
      </div>
    </div>
  )
}
