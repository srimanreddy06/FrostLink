import React, { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Flame, RefreshCw, ShieldAlert, Snowflake } from 'lucide-react'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import { EmptyState, ErrorBanner, LoadingBlock, Panel, PriorityBadge, StatusBadge } from '@/components/UI'

export const RequestsPage: React.FC = () => {
  const { user } = useAuth()
  const qc = useQueryClient()

  const [areaCode, setAreaCode] = useState('AREA-A')
  const [category, setCategory] = useState('Blankets')
  const [peopleAffected, setPeopleAffected] = useState(150)
  const [requiredQty, setRequiredQty] = useState(150)
  const [availableSupplies, setAvailableSupplies] = useState(20)
  const [shelterAvail, setShelterAvail] = useState('Limited')
  const [vulnLevel, setVulnLevel] = useState('High')
  const [livingConditions, setLivingConditions] = useState('')
  const [description, setDescription] = useState('')
  const [overrideTarget, setOverrideTarget] = useState<string | null>(null)
  const [overrideScore, setOverrideScore] = useState(88)
  const [overrideReason, setOverrideReason] = useState('')
  const [errMsg, setErrMsg] = useState<string | null>(null)

  const { data: requests, isLoading, error, refetch } = useQuery({
    queryKey: ['requests'],
    queryFn: api.getRequests,
  })

  const createMut = useMutation({
    mutationFn: api.createRequest,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['requests'] })
      setDescription('')
      setLivingConditions('')
      setErrMsg(null)
    },
    onError: (e: any) => setErrMsg(e.message),
  })

  const verifyMut = useMutation({
    mutationFn: ({ id, action }: { id: string; action: 'verify' | 'reject' | 'flag' }) =>
      api.verifyRequest(id, action),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['requests'] }),
  })

  const urgencyMut = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: any }) =>
      api.recalculateUrgency(id, payload),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['requests'] })
      setOverrideTarget(null)
      setOverrideReason('')
    },
    onError: (e: any) => setErrMsg(e.message),
  })

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    createMut.mutate({
      area_code: areaCode,
      category,
      people_affected: Number(peopleAffected),
      required_quantity: Number(requiredQty),
      available_supplies: Number(availableSupplies),
      shelter_availability: shelterAvail,
      vulnerability_level: vulnLevel,
      living_conditions: livingConditions,
      description,
    })
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-[#0F172A] dark:text-white">
          WarmthOS Relief Requests & Urgency Engine
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Explainable urgency prioritization combining weather severity (30%), shortage (30%), vulnerability (25%), wait time (10%), and scale (5%).
        </p>
      </div>

      {['beneficiary', 'ngo', 'admin'].includes(user?.role || '') && (
        <Panel title="Submit Winter Relief Request" subtitle="WarmthOS automatically attaches live Open-Meteo temperatures and computes an explainable urgency score.">
          <form onSubmit={handleSubmit} className="grid gap-4 md:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-semibold">Area Zone</label>
              <select
                value={areaCode}
                onChange={(e) => setAreaCode(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              >
                <option value="AREA-A">Area A – North Valley</option>
                <option value="AREA-B">Area B – East Ridge</option>
                <option value="AREA-C">Area C – Central Hub</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">Essential Category</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              >
                {['Blankets', 'Jackets', 'Sweaters', 'Shoes', 'Socks', 'Winter kits', 'Packaged food', 'Other essentials'].map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">People Affected</label>
              <input
                type="number"
                min={1}
                required
                value={peopleAffected}
                onChange={(e) => setPeopleAffected(Number(e.target.value))}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold">Required Quantity</label>
              <input
                type="number"
                min={1}
                required
                value={requiredQty}
                onChange={(e) => setRequiredQty(Number(e.target.value))}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">Available Supplies On Hand</label>
              <input
                type="number"
                min={0}
                required
                value={availableSupplies}
                onChange={(e) => setAvailableSupplies(Number(e.target.value))}
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="mb-1 block text-xs font-semibold">Shelter</label>
                <select
                  value={shelterAvail}
                  onChange={(e) => setShelterAvail(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 px-2 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
                >
                  <option value="None">None</option>
                  <option value="Limited">Limited</option>
                  <option value="Adequate">Adequate</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold">Vulnerability</label>
                <select
                  value={vulnLevel}
                  onChange={(e) => setVulnLevel(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 px-2 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
                >
                  <option value="Critical">Critical</option>
                  <option value="High">High</option>
                  <option value="Moderate">Moderate</option>
                  <option value="Low">Low</option>
                </select>
              </div>
            </div>

            <div className="md:col-span-3">
              <label className="mb-1 block text-xs font-semibold">Aggregate Living Conditions & Request Details</label>
              <textarea
                required
                rows={2}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Describe shelter heating, exposure conditions, and essential gaps (do not enter private personal IDs)"
                className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>

            {errMsg && (
              <div className="md:col-span-3">
                <ErrorBanner message={errMsg} />
              </div>
            )}

            <div className="md:col-span-3">
              <button
                type="submit"
                disabled={createMut.isPending}
                className="rounded-xl bg-[#0F172A] px-5 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50 dark:bg-[#38BDF8] dark:text-[#0F172A]"
              >
                {createMut.isPending ? 'Calculating WarmthOS Score...' : 'Submit Relief Request'}
              </button>
            </div>
          </form>
        </Panel>
      )}

      {/* Ranked Relief Requests */}
      <Panel title="Urgency-Ranked Relief Queue" subtitle="Human NGO approval is required before dispatching any resources.">
        {isLoading ? (
          <LoadingBlock />
        ) : error ? (
          <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />
        ) : !requests?.length ? (
          <EmptyState title="No relief requests" description="No requests match your scope." />
        ) : (
          <div className="space-y-4">
            {requests.map((r: any) => {
              const unmet = Math.max(0, r.required_quantity - (r.available_supplies + r.fulfilled_quantity))
              return (
                <div key={r.request_id} className="rounded-2xl border border-slate-200 p-5 dark:border-slate-800">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-bold text-slate-400">{r.request_id}</span>
                        <h3 className="font-display text-base font-bold">{r.area_name}</h3>
                        <PriorityBadge priority={r.priority_level} />
                        <StatusBadge status={r.status} />
                        {r.urgency_overridden && (
                          <span className="rounded-full bg-purple-100 px-2 py-0.5 text-[10px] font-bold text-purple-800 dark:bg-purple-950 dark:text-purple-300">
                            Human Overridden
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                        {r.people_affected} people · Needs {r.required_quantity} {r.category} · On hand {r.available_supplies} · Fulfilled {r.fulfilled_quantity} ·{' '}
                        <strong className="text-amber-600 dark:text-amber-400">Unmet: {unmet}</strong> · {r.weather_condition || `${r.weather_temp_c}°C`}
                      </p>
                    </div>

                    <div className="flex items-center gap-3">
                      <div className="text-right">
                        <p className="text-[10px] font-semibold uppercase text-slate-400">WarmthOS Score</p>
                        <p className="font-display text-2xl font-extrabold text-[#0F172A] dark:text-[#38BDF8]">
                          {r.urgency_score}
                          <span className="text-xs font-normal text-slate-400">/100</span>
                        </p>
                      </div>
                    </div>
                  </div>

                  {r.ai_summary && (
                    <p className="mt-3 rounded-xl bg-slate-50 p-3 text-xs text-slate-700 dark:bg-slate-800/70 dark:text-slate-300">
                      {r.ai_summary}
                    </p>
                  )}

                  {/* Explainable reasons */}
                  {r.urgency_reasons?.length > 0 && (
                    <ul className="mt-3 grid gap-1.5 text-xs text-slate-600 sm:grid-cols-2 dark:text-slate-400">
                      {r.urgency_reasons.map((reason: string, idx: number) => (
                        <li key={idx} className="flex items-start gap-1.5">
                          <Flame className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-500" />
                          <span>{reason}</span>
                        </li>
                      ))}
                    </ul>
                  )}

                  {/* NGO / Admin Actions */}
                  {(user?.role === 'ngo' || user?.role === 'admin') && (
                    <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
                      {r.status === 'Pending' && (
                        <>
                          <button
                            onClick={() => verifyMut.mutate({ id: r.request_id, action: 'verify' })}
                            className="inline-flex items-center gap-1 rounded-lg bg-teal-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-700"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Verify Request
                          </button>
                          <button
                            onClick={() => verifyMut.mutate({ id: r.request_id, action: 'flag' })}
                            className="inline-flex items-center gap-1 rounded-lg border border-amber-300 px-3 py-1.5 text-xs font-semibold text-amber-700 hover:bg-amber-50"
                          >
                            <ShieldAlert className="h-3.5 w-3.5" />
                            Flag
                          </button>
                        </>
                      )}
                      <button
                        onClick={() => urgencyMut.mutate({ id: r.request_id, payload: {} })}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        Refresh Weather Score
                      </button>
                      <button
                        onClick={() => urgencyMut.mutate({ id: r.request_id, payload: { simulate_temp_c: -11.0 } })}
                        className="inline-flex items-center gap-1 rounded-lg bg-sky-50 px-3 py-1.5 text-xs font-semibold text-sky-700 hover:bg-sky-100 dark:bg-sky-950 dark:text-[#38BDF8]"
                      >
                        <Snowflake className="h-3.5 w-3.5" />
                        Simulate -11°C Cold Wave
                      </button>
                      <button
                        onClick={() => setOverrideTarget(overrideTarget === r.request_id ? null : r.request_id)}
                        className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                      >
                        Override Score
                      </button>
                    </div>
                  )}

                  {overrideTarget === r.request_id && (
                    <div className="mt-3 flex flex-wrap items-end gap-3 rounded-xl bg-slate-50 p-3 dark:bg-slate-800/60">
                      <div>
                        <label className="mb-1 block text-[11px] font-semibold">New Score (0–100)</label>
                        <input
                          type="number"
                          min={0}
                          max={100}
                          value={overrideScore}
                          onChange={(e) => setOverrideScore(Number(e.target.value))}
                          className="w-24 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
                        />
                      </div>
                      <div className="flex-1">
                        <label className="mb-1 block text-[11px] font-semibold">Documented Reason</label>
                        <input
                          type="text"
                          value={overrideReason}
                          onChange={(e) => setOverrideReason(e.target.value)}
                          placeholder="e.g., Field team reported shelter heater failure"
                          className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
                        />
                      </div>
                      <button
                        onClick={() =>
                          urgencyMut.mutate({
                            id: r.request_id,
                            payload: { urgency_score: overrideScore, override_reason: overrideReason },
                          })
                        }
                        className="rounded-lg bg-[#0F172A] px-3.5 py-1.5 text-xs font-semibold text-white dark:bg-[#38BDF8] dark:text-[#0F172A]"
                      >
                        Save Override
                      </button>
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        )}
      </Panel>
    </div>
  )
}
