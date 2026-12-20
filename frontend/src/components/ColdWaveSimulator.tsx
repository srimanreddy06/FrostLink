import React, { useState } from 'react'
import { ArrowRight, CheckCircle2, RotateCcw, Snowflake, Sparkles } from 'lucide-react'
import { motion } from 'framer-motion'

export const ColdWaveSimulator: React.FC<{
  onApplyLive?: () => Promise<void>
  applyingLive?: boolean
}> = ({ onApplyLive, applyingLive = false }) => {
  const [applied, setApplied] = useState(false)

  // Before transfer: Area A has 80/400 (320 shortage), Area B has 250/350 (100 shortage), Area C has 400/250 (150 surplus)
  // After applying 150 transfer from Area C -> Area A:
  // Area A: 230 / 400 (170 shortage, 57.5% coverage)
  // Area B: 250 / 350 (100 shortage)
  // Area C: 250 / 250 (0 surplus)
  // Total people: 1,000 | Total available blankets: 730 | Remaining unmet demand: 270
  const areaA = applied ? 230 : 80
  const areaB = 250
  const areaC = applied ? 250 : 400
  const areaACoverage = ((areaA / 400) * 100).toFixed(1)
  const totalUnmet = (400 - areaA) + (350 - areaB)

  const handleApply = async () => {
    setApplied(true)
    if (onApplyLive) {
      await onApplyLive()
    }
  }

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4 dark:border-slate-800">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-sky-50 px-3 py-1 text-xs font-semibold text-sky-700 dark:bg-sky-950/70 dark:text-[#38BDF8]">
            <Snowflake className="h-3.5 w-3.5" />
            Cold-wave emergency simulation · Demo data
          </span>
          <h3 className="mt-2 font-display text-lg font-bold text-[#0F172A] dark:text-white">
            Interactive AidSync Resource Allocation
          </h3>
        </div>
        <div className="flex items-center gap-2">
          {!applied ? (
            <button
              onClick={handleApply}
              disabled={applyingLive}
              className="inline-flex items-center gap-2 rounded-xl bg-[#0F172A] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:opacity-60 dark:bg-[#38BDF8] dark:text-[#0F172A] dark:hover:bg-sky-300"
            >
              <Sparkles className="h-4 w-4" />
              {applyingLive ? 'Applying...' : 'Apply recommended transfer'}
            </button>
          ) : (
            <button
              onClick={() => setApplied(false)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Reset simulation
            </button>
          )}
        </div>
      </div>

      {/* Top KPI row */}
      <div className="mt-5 grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div className="rounded-xl bg-slate-50 p-3.5 dark:bg-slate-800/60">
          <p className="text-xs text-slate-500 dark:text-slate-400">People requiring relief</p>
          <p className="mt-1 font-display text-2xl font-extrabold text-[#0F172A] dark:text-white">1,000</p>
        </div>
        <div className="rounded-xl bg-slate-50 p-3.5 dark:bg-slate-800/60">
          <p className="text-xs text-slate-500 dark:text-slate-400">Total available blankets</p>
          <p className="mt-1 font-display text-2xl font-extrabold text-[#0F172A] dark:text-white">730</p>
        </div>
        <div className="rounded-xl bg-sky-50 p-3.5 dark:bg-sky-950/40">
          <p className="text-xs text-sky-700 dark:text-sky-300">Area A coverage</p>
          <p className="mt-1 font-display text-2xl font-extrabold text-[#0284C7] dark:text-[#38BDF8]">
            {areaACoverage}%
          </p>
        </div>
        <div className="rounded-xl bg-amber-50 p-3.5 dark:bg-amber-950/40">
          <p className="text-xs text-amber-700 dark:text-amber-300">Remaining unmet demand</p>
          <p className="mt-1 font-display text-2xl font-extrabold text-amber-700 dark:text-[#F59E0B]">
            {totalUnmet}
          </p>
        </div>
      </div>

      {/* Area A / B / C cards */}
      <div className="mt-5 grid gap-4 md:grid-cols-3">
        {[
          {
            name: 'Area A · North Valley',
            have: areaA,
            need: 400,
            badge: applied ? 'Transfer Received (+150)' : 'High Urgency (-5.4°C)',
            badgeTone: applied ? 'text-teal-700 bg-teal-50 dark:bg-teal-950/50 dark:text-teal-300' : 'text-rose-700 bg-rose-50 dark:bg-rose-950/50 dark:text-rose-300',
            sub: `${400 - areaA} blankets shortage`,
          },
          {
            name: 'Area B · East Ridge',
            have: areaB,
            need: 350,
            badge: 'Moderate Urgency (0.8°C)',
            badgeTone: 'text-amber-700 bg-amber-50 dark:bg-amber-950/50 dark:text-amber-300',
            sub: `${350 - areaB} blankets shortage`,
          },
          {
            name: 'Area C · Central Hub',
            have: areaC,
            need: 250,
            badge: applied ? 'Safety Stock Preserved' : 'Surplus Available (+150)',
            badgeTone: 'text-teal-700 bg-teal-50 dark:bg-teal-950/50 dark:text-teal-300',
            sub: applied ? '0 blankets surplus' : '150 blankets transferable',
          },
        ].map((area) => {
          const pct = Math.min(100, Math.round((area.have / area.need) * 100))
          return (
            <motion.div
              key={area.name}
              layout
              className="rounded-xl border border-slate-200/80 p-4 dark:border-slate-800"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-display text-sm font-bold text-[#0F172A] dark:text-white">
                  {area.name}
                </span>
                <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${area.badgeTone}`}>
                  {area.badge}
                </span>
              </div>
              <p className="mt-2 font-display text-xl font-bold text-[#0F172A] dark:text-slate-100">
                {area.have} / {area.need}{' '}
                <span className="text-xs font-normal text-slate-500">blankets</span>
              </p>
              <div className="mt-2.5 h-2 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
                <div
                  className="h-full rounded-full bg-[#14B8A6] transition-all duration-500"
                  style={{ width: `${pct}%` }}
                />
              </div>
              <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">{area.sub}</p>
            </motion.div>
          )
        })}
      </div>

      {/* Recommendation banner */}
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-sky-200 bg-sky-50/70 px-4 py-3 text-xs dark:border-sky-900 dark:bg-sky-950/30">
        <div className="flex items-center gap-2 font-medium text-[#0F172A] dark:text-slate-200">
          {applied ? (
            <CheckCircle2 className="h-4 w-4 text-teal-600" />
          ) : (
            <ArrowRight className="h-4 w-4 text-sky-600" />
          )}
          <span>
            {applied
              ? 'Transfer applied: 150 blankets moved from Area C to Area A. Area A coverage jumped from 20.0% to 57.5% while preserving Area C safety stock.'
              : 'Recommended Transfer: Area C → Area A · 150 blankets (raises Area A coverage from 20.0% to 57.5%).'}
          </span>
        </div>
        <span className="text-[11px] text-slate-500 dark:text-slate-400">
          Simulation assumes 1 blanket/person, Area C safety stock 250 units, and verified transport.
        </span>
      </div>
    </div>
  )
}
