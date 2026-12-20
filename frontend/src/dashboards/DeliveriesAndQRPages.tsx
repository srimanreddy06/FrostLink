import React, { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Copy, QrCode, ShieldCheck, Truck, Upload } from 'lucide-react'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import { ReliefMap } from '@/components/ReliefMap'
import { QRScannerPanel } from '@/components/QRScannerModal'
import { EmptyState, ErrorBanner, LoadingBlock, Panel, PriorityBadge, StatusBadge } from '@/components/UI'

export const ReliefMapPage: React.FC = () => {
  const { data: riskAreas, isLoading, error, refetch } = useQuery({
    queryKey: ['risk-areas'],
    queryFn: api.getRiskAreas,
  })

  if (isLoading) return <LoadingBlock label="Loading Relief Map & Weather Intelligence..." />
  if (error) return <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-[#0F172A] dark:text-white">
          Interactive Relief Map
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          {riskAreas?.privacy_notice}
        </p>
      </div>

      <Panel title="Regional Hub & Demand Distribution">
        <ReliefMap markers={riskAreas?.markers || []} height="460px" />
      </Panel>

      <div className="grid gap-4 md:grid-cols-3">
        {(riskAreas?.weather_areas || []).map((w: any) => (
          <div key={w.area_code} className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center justify-between">
              <span className="font-display text-sm font-bold">{w.area_name}</span>
              <PriorityBadge priority={w.cold_wave_risk} />
            </div>
            <p className="mt-2 text-xs text-slate-600 dark:text-slate-300">
              Temp: <strong>{w.temperature_c}°C</strong> · Min Forecast: <strong>{w.min_forecast_temp_c}°C</strong>
            </p>
            <p className="mt-1 text-[11px] text-slate-500">{w.advisory_note}</p>
          </div>
        ))}
      </div>
    </div>
  )
}

export const DeliveriesPage: React.FC = () => {
  const { user } = useAuth()
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [generatedQR, setGeneratedQR] = useState<any | null>(null)
  const [copied, setCopied] = useState(false)
  const [err, setErr] = useState<string | null>(null)

  const { data: deliveries, isLoading, error, refetch } = useQuery({
    queryKey: ['deliveries'],
    queryFn: api.getDeliveries,
  })

  const statusMut = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      api.updateDeliveryStatus(id, { status }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['deliveries'] }),
    onError: (e: any) => setErr(e.message),
  })

  const qrMut = useMutation({
    mutationFn: ({ id, step }: { id: string; step: 'pickup' | 'dispatch' | 'delivery' }) =>
      api.generateQR(id, step),
    onSuccess: (res) => {
      setGeneratedQR(res)
      setCopied(false)
      setErr(null)
    },
    onError: (e: any) => setErr(e.message),
  })

  const handleEvidenceUpload = async (deliveryId: string, file?: File) => {
    if (!file) return
    try {
      await api.uploadDeliveryEvidence(deliveryId, file)
      qc.invalidateQueries({ queryKey: ['deliveries'] })
    } catch (e: any) {
      setErr(e.message)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-[#0F172A] dark:text-white">
          Last-Mile Deliveries & Tracking
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          {user?.role === 'donor'
            ? 'Privacy-preserving delivery confirmations showing shipment progress without exposing beneficiary details.'
            : 'Accept volunteer assignments, upload handover evidence, and generate expiring QR verification tokens.'}
        </p>
      </div>

      {err && <ErrorBanner message={err} />}

      {generatedQR && (
        <Panel
          title={`QR Verification Token Generated · ${generatedQR.delivery_id}`}
          subtitle={`Step: ${generatedQR.step_type.toUpperCase()} · Single-use HMAC signed · Expires ${new Date(generatedQR.expires_at).toLocaleString()}`}
          action={
            <button
              onClick={() => setGeneratedQR(null)}
              className="text-xs font-semibold text-slate-500 hover:text-[#0F172A]"
            >
              Close
            </button>
          }
        >
          <div className="flex flex-wrap items-center gap-6">
            <img
              src={generatedQR.qr_image_base64}
              alt="Delivery QR Code"
              className="h-44 w-44 rounded-xl border border-slate-200 bg-white p-2"
            />
            <div className="min-w-0 flex-1 space-y-3">
              <p className="text-xs text-slate-600 dark:text-slate-300">
                Scan this QR code at the receiving shelter/NGO using the QR Scanner, or copy the signed token payload to test replay-protected verification.
              </p>
              <pre className="overflow-x-auto rounded-xl bg-slate-100 p-3 font-mono text-[11px] text-slate-800 dark:bg-slate-800 dark:text-slate-200">
                {generatedQR.qr_payload}
              </pre>
              <div className="flex flex-wrap gap-2">
                <button
                  onClick={() => {
                    navigator.clipboard.writeText(generatedQR.qr_payload)
                    setCopied(true)
                  }}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3.5 py-2 text-xs font-semibold hover:bg-slate-50 dark:border-slate-700"
                >
                  <Copy className="h-3.5 w-3.5" />
                  {copied ? 'Copied!' : 'Copy Payload'}
                </button>
                <button
                  onClick={() =>
                    navigate(`/app/qr-scanner?payload=${encodeURIComponent(generatedQR.qr_payload)}`)
                  }
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#14B8A6] px-4 py-2 text-xs font-semibold text-white hover:bg-teal-600"
                >
                  <QrCode className="h-3.5 w-3.5" />
                  Open in QR Scanner
                </button>
              </div>
            </div>
          </div>
        </Panel>
      )}

      <Panel title="Delivery Shipments" subtitle="Real-time volunteer dispatch and chain-of-custody timeline">
        {isLoading ? (
          <LoadingBlock />
        ) : error ? (
          <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />
        ) : !deliveries?.length ? (
          <EmptyState title="No deliveries scheduled" description="Approve a matching allocation or NGO transfer to create a delivery." />
        ) : (
          <div className="space-y-4">
            {deliveries.map((d: any) => (
              <div key={d.delivery_id} className="rounded-2xl border border-slate-200 p-4 dark:border-slate-800">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-bold text-slate-400">{d.delivery_id}</span>
                      <span className="font-display text-sm font-bold">
                        {d.quantity} {d.category}
                      </span>
                      <StatusBadge status={d.status} />
                      {d.beneficiary_confirmed && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-teal-50 px-2 py-0.5 text-[11px] font-semibold text-teal-700 dark:bg-teal-950 dark:text-teal-300">
                          <ShieldCheck className="h-3 w-3" />
                          Verified Delivery
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                      <Truck className="mr-1 inline h-3.5 w-3.5 text-[#38BDF8]" />
                      {d.pickup_location} → {d.dropoff_location}
                    </p>
                    {d.notes && <p className="mt-1 text-xs text-slate-500">{d.notes}</p>}
                  </div>

                  {user?.role !== 'donor' && (
                    <div className="flex flex-wrap items-center gap-2">
                      {d.status === 'Pending Assignment' && ['volunteer', 'ngo', 'admin'].includes(user?.role || '') && (
                        <button
                          onClick={() => statusMut.mutate({ id: d.delivery_id, status: 'Assigned' })}
                          className="rounded-xl bg-[#0F172A] px-3 py-1.5 text-xs font-semibold text-white dark:bg-[#38BDF8] dark:text-[#0F172A]"
                        >
                          Accept Assignment
                        </button>
                      )}
                      {d.status === 'Assigned' && ['volunteer', 'ngo', 'admin'].includes(user?.role || '') && (
                        <button
                          onClick={() => statusMut.mutate({ id: d.delivery_id, status: 'In Transit' })}
                          className="rounded-xl bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white"
                        >
                          Start Transit
                        </button>
                      )}
                      {['ngo', 'volunteer', 'admin'].includes(user?.role || '') && d.status !== 'Delivered' && (
                        <>
                          <button
                            onClick={() => qrMut.mutate({ id: d.delivery_id, step: 'delivery' })}
                            className="inline-flex items-center gap-1 rounded-xl bg-[#14B8A6] px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-600"
                          >
                            <QrCode className="h-3.5 w-3.5" />
                            Generate QR
                          </button>
                          <label className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-semibold hover:bg-slate-50 dark:border-slate-700">
                            <Upload className="h-3.5 w-3.5" />
                            Evidence
                            <input
                              type="file"
                              accept="image/png,image/jpeg,image/webp"
                              onChange={(e) => handleEvidenceUpload(d.delivery_id, e.target.files?.[0])}
                              className="hidden"
                            />
                          </label>
                        </>
                      )}
                    </div>
                  )}
                </div>

                {/* Timeline */}
                {d.timeline?.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
                    {d.timeline.map((step: any, idx: number) => (
                      <div
                        key={idx}
                        className="flex items-center gap-1.5 rounded-lg bg-slate-50 px-2.5 py-1 text-[11px] dark:bg-slate-800/70"
                      >
                        <CheckCircle2 className="h-3 w-3 text-teal-500" />
                        <span className="font-semibold">{step.event}</span>
                        <span className="text-slate-400">({step.actor_role})</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  )
}

export const QRScannerPage: React.FC = () => {
  const [searchParams] = useSearchParams()
  const qc = useQueryClient()
  const prefill = searchParams.get('payload') || ''

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-[#0F172A] dark:text-white">
          QR Delivery Verification Scanner
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Verify pickup, dispatch, or final shelter receipt. Each QR token is cryptographically signed and valid for a single scan.
        </p>
      </div>

      <Panel>
        <QRScannerPanel
          prefillPayload={prefill}
          onVerified={() => {
            qc.invalidateQueries({ queryKey: ['deliveries'] })
            qc.invalidateQueries({ queryKey: ['transfers'] })
            qc.invalidateQueries({ queryKey: ['inventory'] })
            qc.invalidateQueries({ queryKey: ['requests'] })
            qc.invalidateQueries({ queryKey: ['analytics-overview'] })
          }}
        />
      </Panel>
    </div>
  )
}
