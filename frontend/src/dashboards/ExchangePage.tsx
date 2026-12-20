import React, { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeftRight, CheckCircle2, Send, Truck } from 'lucide-react'
import { api } from '@/services/api'
import { ReliefMap } from '@/components/ReliefMap'
import { EmptyState, ErrorBanner, LoadingBlock, Panel, StatusBadge } from '@/components/UI'

export const ExchangePage: React.FC = () => {
  const qc = useQueryClient()
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)

  const { data: recommended } = useQuery({
    queryKey: ['recommended-transfers'],
    queryFn: api.getRecommendedTransfers,
  })
  const { data: transfers, isLoading, error, refetch } = useQuery({
    queryKey: ['transfers'],
    queryFn: api.getTransfers,
  })
  const { data: riskAreas } = useQuery({
    queryKey: ['risk-areas'],
    queryFn: api.getRiskAreas,
  })

  const refreshAll = () => {
    qc.invalidateQueries({ queryKey: ['transfers'] })
    qc.invalidateQueries({ queryKey: ['recommended-transfers'] })
    qc.invalidateQueries({ queryKey: ['inventory'] })
    qc.invalidateQueries({ queryKey: ['deliveries'] })
    qc.invalidateQueries({ queryKey: ['requests'] })
  }

  const requestMut = useMutation({
    mutationFn: api.createTransfer,
    onSuccess: (res) => {
      refreshAll()
      setMsg(`Transfer ${res.transfer_id} requested (${res.quantity} ${res.category}).`)
      setErr(null)
    },
    onError: (e: any) => setErr(e.message),
  })

  const approveMut = useMutation({
    mutationFn: api.approveTransfer,
    onSuccess: (res) => {
      refreshAll()
      setMsg(`Transfer ${res.transfer_id} approved & inventory reserved!`)
      setErr(null)
    },
    onError: (e: any) => setErr(e.message),
  })

  const dispatchMut = useMutation({
    mutationFn: api.dispatchTransfer,
    onSuccess: () => refreshAll(),
  })

  const receiveMut = useMutation({
    mutationFn: api.receiveTransfer,
    onSuccess: (res) => {
      refreshAll()
      setMsg(`Transfer ${res.transfer_id} received! Destination inventory and relief demand updated.`)
    },
  })

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-[#0F172A] dark:text-white">
          NGO-to-NGO Resource Exchange
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Recommended → Requested → Approved / Reserved → In Transit → Received (safety stock strictly protected).
        </p>
      </div>

      {msg && (
        <div className="flex items-center gap-2 rounded-xl border border-teal-200 bg-teal-50 px-4 py-3 text-xs font-semibold text-teal-900 dark:border-teal-900 dark:bg-teal-950/60 dark:text-teal-200">
          <CheckCircle2 className="h-4 w-4 text-teal-600" />
          <span>{msg}</span>
        </div>
      )}
      {err && <ErrorBanner message={err} />}

      {/* AidSync Recommended Inter-NGO Transfers */}
      <Panel
        title="Recommended Surplus Transfers"
        subtitle="Automatically detected surpluses above source NGO safety stock paired with urgent deficits."
      >
        {!recommended?.recommended_transfers?.length ? (
          <EmptyState
            title="No surplus transfers needed right now"
            description="All transferable surpluses have already been allocated or safety stock thresholds are reached."
          />
        ) : (
          <div className="space-y-3">
            {recommended.recommended_transfers.map((r: any, idx: number) => (
              <div
                key={`${r.inventory_id}-${r.target_org_id}-${idx}`}
                className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-sky-200/80 bg-sky-50/40 p-4 dark:border-sky-900 dark:bg-sky-950/20"
              >
                <div>
                  <p className="font-display text-sm font-bold text-[#0F172A] dark:text-white">
                    {r.source_org_name} → {r.target_org_name}
                  </p>
                  <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">{r.reason}</p>
                  <p className="mt-1 text-[11px] text-slate-400">
                    Recommended Quantity: <strong>{r.recommended_quantity} {r.category}</strong> · Est. {r.estimated_distance_km} km
                  </p>
                </div>
                <button
                  onClick={() =>
                    requestMut.mutate({
                      source_org_id: r.source_org_id,
                      target_org_id: r.target_org_id,
                      inventory_id: r.inventory_id,
                      quantity: r.recommended_quantity,
                      reason: r.reason,
                    })
                  }
                  disabled={requestMut.isPending}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#0F172A] px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 dark:bg-[#38BDF8] dark:text-[#0F172A]"
                >
                  <ArrowLeftRight className="h-3.5 w-3.5" />
                  Request Transfer
                </button>
              </div>
            ))}
          </div>
        )}
      </Panel>

      {/* Active Transfer Ledger */}
      <Panel title="Active & Historical Transfers" subtitle="Approve, dispatch, and reconcile inter-NGO shipments">
        {isLoading ? (
          <LoadingBlock />
        ) : error ? (
          <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />
        ) : !transfers?.length ? (
          <EmptyState title="No transfers initiated" description="Request a recommended transfer above to begin." />
        ) : (
          <div className="space-y-3">
            {transfers.map((t: any) => (
              <div
                key={t.transfer_id}
                className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 p-4 dark:border-slate-800"
              >
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-bold text-slate-400">{t.transfer_id}</span>
                    <span className="font-display text-sm font-bold">
                      {t.source_org_name} → {t.target_org_name}
                    </span>
                    <StatusBadge status={t.status} />
                  </div>
                  <p className="mt-1 text-xs text-slate-500">
                    {t.quantity} {t.category} · {t.estimated_distance_km} km · {t.reason}
                  </p>
                </div>

                <div className="flex flex-wrap gap-2">
                  {(t.status === 'Requested' || t.status === 'Recommended') && (
                    <button
                      onClick={() => approveMut.mutate(t.transfer_id)}
                      className="rounded-xl bg-[#14B8A6] px-3.5 py-2 text-xs font-semibold text-white hover:bg-teal-600"
                    >
                      Approve & Reserve Stock
                    </button>
                  )}
                  {t.status === 'Reserved' && (
                    <button
                      onClick={() => dispatchMut.mutate(t.transfer_id)}
                      className="inline-flex items-center gap-1 rounded-xl bg-[#0F172A] px-3.5 py-2 text-xs font-semibold text-white dark:bg-[#38BDF8] dark:text-[#0F172A]"
                    >
                      <Send className="h-3.5 w-3.5" />
                      Dispatch
                    </button>
                  )}
                  {(t.status === 'Reserved' || t.status === 'In Transit') && (
                    <button
                      onClick={() => receiveMut.mutate(t.transfer_id)}
                      className="inline-flex items-center gap-1 rounded-xl border border-teal-300 bg-teal-50 px-3.5 py-2 text-xs font-semibold text-teal-800 hover:bg-teal-100"
                    >
                      <Truck className="h-3.5 w-3.5" />
                      Confirm Receipt
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </Panel>

      <Panel title="Participating NGO & Shelter Network Map" subtitle="Hub locations, available reserves, and regional shortages">
        <ReliefMap markers={riskAreas?.markers || []} height="340px" />
      </Panel>
    </div>
  )
}
