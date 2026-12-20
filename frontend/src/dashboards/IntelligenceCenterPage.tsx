import React, { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bot, Send, Snowflake, Sparkles } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '@/services/api'
import { ColdWaveSimulator } from '@/components/ColdWaveSimulator'
import { LoadingBlock, Panel, PriorityBadge, StatusBadge } from '@/components/UI'

const QUICK_PROMPTS = [
  'Which areas need blankets urgently?',
  'Which NGOs have surplus resources?',
  'How many requests are currently pending?',
  'Which items are approaching expiry?',
  'Why was this transfer recommended?',
]

export const IntelligenceCenterPage: React.FC = () => {
  const qc = useQueryClient()
  const [question, setQuestion] = useState('')
  const [assistantReply, setAssistantReply] = useState<any | null>(null)
  const [simNotice, setSimNotice] = useState<string | null>(null)

  const { data: weather, isLoading: wLoading } = useQuery({
    queryKey: ['weather'],
    queryFn: api.getWeather,
  })
  const { data: recommended } = useQuery({
    queryKey: ['recommended-transfers'],
    queryFn: api.getRecommendedTransfers,
  })
  const { data: requests } = useQuery({
    queryKey: ['requests'],
    queryFn: api.getRequests,
  })

  const askMut = useMutation({
    mutationFn: api.askAssistant,
    onSuccess: (res) => setAssistantReply(res),
  })

  const applyLiveTransfer = async () => {
    setSimNotice(null)
    try {
      const trf = await api.createTransfer({
        source_org_id: 'ORG-AREA-C',
        target_org_id: 'ORG-AREA-A',
        inventory_id: 'INV-AREA-C-BLK',
        quantity: 150,
        reason: 'Intelligence Center Cold-Wave Emergency Redistribution (Area C -> Area A)',
      })
      await api.approveTransfer(trf.transfer_id)
      qc.invalidateQueries({ queryKey: ['transfers'] })
      qc.invalidateQueries({ queryKey: ['inventory'] })
      qc.invalidateQueries({ queryKey: ['recommended-transfers'] })
      setSimNotice(`Live transfer ${trf.transfer_id} created and reserved (150 blankets Area C -> Area A). Ready for volunteer dispatch!`)
    } catch (err: any) {
      setSimNotice(err.message || 'Transfer already applied or stock reserved.')
    }
  }

  // Surplus vs Shortage chart data
  const chartData = [
    ...(recommended?.shortages || []).map((s: any) => ({
      name: `${s.area_code} (${s.category})`,
      shortage: s.shortage_units,
      surplus: 0,
    })),
    ...(recommended?.surpluses || []).map((s: any) => ({
      name: `${s.area_code} (${s.category})`,
      shortage: 0,
      surplus: s.surplus_units,
    })),
  ]

  if (wLoading) return <LoadingBlock label="Loading WarmthOS Intelligence Center..." />

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-[#0F172A] dark:text-white">
          WarmthOS & AidSync Intelligence Center
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Real-time weather cold-wave risk indicators, inventory imbalance analytics, and grounded Bedrock AI assistant.
        </p>
      </div>

      {/* Weather & Cold-Wave Cards */}
      <div className="grid gap-4 md:grid-cols-3">
        {(weather?.areas || []).map((w: any) => (
          <div
            key={w.area_code}
            className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs font-bold uppercase tracking-wider text-slate-400">{w.area_code}</p>
                <h3 className="font-display text-base font-bold">{w.area_name}</h3>
              </div>
              <PriorityBadge priority={w.cold_wave_risk} />
            </div>
            <div className="mt-3 flex items-baseline gap-3">
              <span className="font-display text-3xl font-extrabold text-[#0F172A] dark:text-[#38BDF8]">
                {w.temperature_c}°C
              </span>
              <span className="text-xs text-slate-500">Feels like {w.feels_like_c}°C · Min {w.min_forecast_temp_c}°C</span>
            </div>
            <p className="mt-3 text-xs text-slate-600 dark:text-slate-300">{w.advisory_note}</p>
            <p className="mt-2 text-[10px] font-medium text-slate-400">
              Calculated risk score: {w.risk_score}/100 · Source: {w.source} · Not an official govt warning
            </p>
          </div>
        ))}
      </div>

      {/* Interactive Cold-Wave Allocation Simulator */}
      <ColdWaveSimulator onApplyLive={applyLiveTransfer} />
      {simNotice && (
        <div className="rounded-xl border border-teal-200 bg-teal-50 px-4 py-3 text-xs font-semibold text-teal-900 dark:border-teal-900 dark:bg-teal-950/60 dark:text-teal-200">
          {simNotice}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Surplus vs Shortage Chart */}
        <Panel title="Inventory Surplus vs Critical Shortages" subtitle="Transferable surplus above safety stock vs unmet relief demand">
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="surplus" name="Transferable Surplus" fill="#14B8A6" radius={[6, 6, 0, 0]} />
                <Bar dataKey="shortage" name="Shortage Units" fill="#F59E0B" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>

        {/* Grounded AI Relief Assistant */}
        <Panel
          title="AI Relief Assistant (Amazon Bedrock)"
          subtitle="Answers grounded strictly in live FrostLink inventory, requests, and expiry records."
        >
          <div className="mb-3 flex flex-wrap gap-1.5">
            {QUICK_PROMPTS.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => {
                  setQuestion(q)
                  askMut.mutate(q)
                }}
                className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:border-[#38BDF8] hover:bg-sky-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
              >
                {q}
              </button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault()
              if (question.trim()) askMut.mutate(question)
            }}
            className="flex gap-2"
          >
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask about shortages, surpluses, pending requests, or expiry..."
              className="flex-1 rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
            <button
              type="submit"
              disabled={askMut.isPending}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#0F172A] px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 dark:bg-[#38BDF8] dark:text-[#0F172A]"
            >
              <Send className="h-3.5 w-3.5" />
              Ask
            </button>
          </form>

          {assistantReply && (
            <div className="mt-4 rounded-xl border border-sky-200 bg-sky-50/60 p-4 text-xs dark:border-sky-900 dark:bg-sky-950/30">
              <div className="mb-2 flex items-center justify-between">
                <span className="flex items-center gap-1.5 font-bold text-[#0F172A] dark:text-[#38BDF8]">
                  <Bot className="h-4 w-4" />
                  FrostLink Assistant
                </span>
                <span className="rounded bg-white px-2 py-0.5 text-[10px] font-semibold text-slate-500 dark:bg-slate-800">
                  {assistantReply.adapter_mode}
                </span>
              </div>
              <p className="whitespace-pre-line leading-relaxed text-slate-800 dark:text-slate-200">
                {assistantReply.answer}
              </p>
              <p className="mt-2 text-[10px] text-slate-500">{assistantReply.disclaimer}</p>
            </div>
          )}
        </Panel>
      </div>

      {/* Urgency-Ranked Summary */}
      <Panel title="Urgency-Ranked Needs Snapshot" subtitle="Human verification & matching recommendations">
        <div className="grid gap-3 md:grid-cols-3">
          {(requests || []).map((r: any) => (
            <div key={r.request_id} className="rounded-xl border border-slate-200 p-3.5 dark:border-slate-800">
              <div className="flex items-center justify-between">
                <span className="font-display text-sm font-bold">{r.area_name}</span>
                <PriorityBadge priority={r.priority_level} />
              </div>
              <p className="mt-1 text-xs text-slate-500">
                {r.category}: {r.required_quantity - (r.available_supplies + r.fulfilled_quantity)} unmet · Score {r.urgency_score}
              </p>
              <div className="mt-2 flex items-center justify-between">
                <StatusBadge status={r.status} />
                <span className="text-[11px] font-medium text-slate-400">
                  <Snowflake className="mr-1 inline h-3 w-3" />
                  {r.weather_temp_c}°C
                </span>
              </div>
            </div>
          ))}
        </div>
      </Panel>
    </div>
  )
}
