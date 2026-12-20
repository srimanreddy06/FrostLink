import React, { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, GitCompareArrows, Sparkles, XCircle } from 'lucide-react'
import { api } from '@/services/api'
import { EmptyState, ErrorBanner, LoadingBlock, Panel, StatusBadge } from '@/components/UI'

export const MatchingPage: React.FC = () => {
  const qc = useQueryClient()
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)

  const { data: allocations, isLoading, error, refetch } = useQuery({
    queryKey: ['allocations'],
    queryFn: api.getRecommendations,
  })

  const runMut = useMutation({
    mutationFn: () => api.runMatching({ allow_inter_ngo: true }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ['allocations'] })
      setMsg(`AidSync matching engine generated ${res.length} deterministic allocation recommendation(s).`)
      setErr(null)
    },
    onError: (e: any) => setErr(e.message),
  })

  const approveMut = useMutation({
    mutationFn: (id: string) => api.approveAllocation(id, {}),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ['allocations'] })
      qc.invalidateQueries({ queryKey: ['inventory'] })
      qc.invalidateQueries({ queryKey: ['deliveries'] })
      setMsg(`Approved allocation ${res.allocation_id} (${res.approved_quantity} ${res.category}). Inventory atomically reserved & volunteer delivery created!`)
      setErr(null)
    },
    onError: (e: any) => setErr(e.message),
  })

  const rejectMut = useMutation({
    mutationFn: (id: string) => api.rejectAllocation(id, 'Rejected by NGO operator'),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['allocations'] }),
  })

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-[#0F172A] dark:text-white">
            Intelligent Resource Matching Engine
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Deterministic FEFO & distance-aware allocation with atomic inventory reservation and mandatory human approval.
          </p>
        </div>
        <button
          onClick={() => runMut.mutate()}
          disabled={runMut.isPending}
          className="inline-flex items-center gap-2 rounded-xl bg-[#0F172A] px-5 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50 dark:bg-[#38BDF8] dark:text-[#0F172A]"
        >
          <Sparkles className="h-4 w-4" />
          {runMut.isPending ? 'Computing Matches...' : 'Run AidSync Matching Engine'}
        </button>
      </div>

      {msg && (
        <div className="flex items-center gap-2 rounded-xl border border-teal-200 bg-teal-50 px-4 py-3 text-xs font-semibold text-teal-900 dark:border-teal-900 dark:bg-teal-950/60 dark:text-teal-200">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-teal-600" />
          <span>{msg}</span>
        </div>
      )}
      {err && <ErrorBanner message={err} />}

      <Panel title="Allocation Recommendations" subtitle="Partial fulfillment supported when local or hub stock is constrained.">
        {isLoading ? (
          <LoadingBlock />
        ) : error ? (
          <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />
        ) : !allocations?.length ? (
          <EmptyState
            title="No matching recommendations yet"
            description="Click 'Run AidSync Matching Engine' above to pair verified requests with available inventory."
          />
        ) : (
          <div className="space-y-3">
            {allocations.map((a: any) => (
              <div
                key={a.allocation_id}
                className="rounded-2xl border border-slate-200 p-4 dark:border-slate-800"
              >
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-bold text-slate-400">{a.allocation_id}</span>
                      <span className="font-display text-sm font-bold">
                        {a.source_org_name} → {a.target_area || a.request_id}
                      </span>
                      <StatusBadge status={a.status} />
                    </div>
                    <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                      Recommended: <strong>{a.recommended_quantity} {a.category}</strong> · Match Score:{' '}
                      <strong>{a.matching_score}/100</strong> · Est. Distance: <strong>{a.estimated_distance_km} km</strong> · Remaining Unmet:{' '}
                      <strong>{a.unmet_demand_after}</strong>
                    </p>
                    <p className="mt-2 rounded-xl bg-slate-50 p-2.5 text-xs text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
                      <GitCompareArrows className="mr-1.5 inline h-3.5 w-3.5 text-[#38BDF8]" />
                      {a.explanation}
                    </p>
                  </div>

                  {a.status === 'Recommended' && (
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => approveMut.mutate(a.allocation_id)}
                        disabled={approveMut.isPending}
                        className="inline-flex items-center gap-1 rounded-xl bg-[#14B8A6] px-3.5 py-2 text-xs font-semibold text-white hover:bg-teal-600"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Approve & Reserve
                      </button>
                      <button
                        onClick={() => rejectMut.mutate(a.allocation_id)}
                        className="inline-flex items-center gap-1 rounded-xl border border-rose-200 px-3 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-50"
                      >
                        <XCircle className="h-3.5 w-3.5" />
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  )
}
