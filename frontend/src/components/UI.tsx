import React from 'react'
import { AlertTriangle, Loader2, Snowflake } from 'lucide-react'
import { clsx } from 'clsx'

export const FrostLinkLogo: React.FC<{ compact?: boolean }> = ({ compact = false }) => (
  <div className="flex items-center gap-2.5">
    <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#0F172A] text-[#38BDF8] shadow-sm dark:bg-[#38BDF8] dark:text-[#0F172A]">
      <Snowflake className="h-5 w-5" />
    </div>
    {!compact && (
      <div className="leading-tight">
        <span className="font-display text-lg font-bold tracking-tight text-[#0F172A] dark:text-white">
          Frost<span className="text-[#0284C7] dark:text-[#38BDF8]">Link</span>
        </span>
        <p className="text-[10px] font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
          WarmthOS · AidSync
        </p>
      </div>
    )}
  </div>
)

export const Panel: React.FC<{
  title?: string
  subtitle?: string
  action?: React.ReactNode
  children: React.ReactNode
  className?: string
}> = ({ title, subtitle, action, children, className }) => (
  <div
    className={clsx(
      'rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900',
      className,
    )}
  >
    {(title || action) && (
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          {title && (
            <h3 className="font-display text-base font-semibold text-[#0F172A] dark:text-slate-100">
              {title}
            </h3>
          )}
          {subtitle && (
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">{subtitle}</p>
          )}
        </div>
        {action && <div>{action}</div>}
      </div>
    )}
    {children}
  </div>
)

export const StatCard: React.FC<{
  label: string
  value: string | number
  hint?: string
  icon?: React.ReactNode
  tone?: 'navy' | 'frost' | 'teal' | 'amber' | 'rose'
}> = ({ label, value, hint, icon, tone = 'frost' }) => {
  const toneClasses: Record<string, string> = {
    navy: 'bg-slate-100 text-[#0F172A] dark:bg-slate-800 dark:text-slate-100',
    frost: 'bg-sky-50 text-sky-600 dark:bg-sky-950/60 dark:text-[#38BDF8]',
    teal: 'bg-teal-50 text-teal-600 dark:bg-teal-950/60 dark:text-[#14B8A6]',
    amber: 'bg-amber-50 text-amber-600 dark:bg-amber-950/60 dark:text-[#F59E0B]',
    rose: 'bg-rose-50 text-rose-600 dark:bg-rose-950/60 dark:text-rose-400',
  }
  return (
    <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card dark:border-slate-800 dark:bg-slate-900">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
            {label}
          </p>
          <p className="mt-2 font-display text-2xl font-bold text-[#0F172A] dark:text-white">
            {value}
          </p>
          {hint && <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{hint}</p>}
        </div>
        {icon && (
          <div className={clsx('flex h-10 w-10 items-center justify-center rounded-xl', toneClasses[tone])}>
            {icon}
          </div>
        )}
      </div>
    </div>
  )
}

export const PriorityBadge: React.FC<{ priority: string }> = ({ priority }) => {
  const styles: Record<string, string> = {
    Critical: 'bg-rose-100 text-rose-800 border-rose-200 dark:bg-rose-950/70 dark:text-rose-300 dark:border-rose-800',
    High: 'bg-amber-100 text-amber-800 border-amber-200 dark:bg-amber-950/70 dark:text-amber-300 dark:border-amber-800',
    Moderate: 'bg-sky-100 text-sky-800 border-sky-200 dark:bg-sky-950/70 dark:text-sky-300 dark:border-sky-800',
    Low: 'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
    Severe: 'bg-rose-100 text-rose-800 border-rose-200 dark:bg-rose-950/70 dark:text-rose-300 dark:border-rose-800',
  }
  return (
    <span
      className={clsx(
        'inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold',
        styles[priority] || styles.Moderate,
      )}
    >
      {priority}
    </span>
  )
}

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const lower = status.toLowerCase()
  let cls = 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300'
  if (lower.includes('deliver') || lower.includes('receiv') || lower.includes('fulfill') || lower === 'available' || lower === 'resolved') {
    cls = 'bg-teal-100 text-teal-800 dark:bg-teal-950/70 dark:text-teal-300'
  } else if (lower.includes('approv') || lower.includes('reserv') || lower.includes('verif') || lower.includes('transit') || lower.includes('assign')) {
    cls = 'bg-sky-100 text-sky-800 dark:bg-sky-950/70 dark:text-sky-300'
  } else if (lower.includes('pend') || lower.includes('partial') || lower.includes('recommend') || lower.includes('request')) {
    cls = 'bg-amber-100 text-amber-800 dark:bg-amber-950/70 dark:text-amber-300'
  } else if (lower.includes('reject') || lower.includes('expir') || lower.includes('quarant') || lower.includes('flag')) {
    cls = 'bg-rose-100 text-rose-800 dark:bg-rose-950/70 dark:text-rose-300'
  }
  return (
    <span className={clsx('inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium', cls)}>
      {status}
    </span>
  )
}

export const LoadingBlock: React.FC<{ label?: string }> = ({ label = 'Loading FrostLink data...' }) => (
  <div className="flex items-center justify-center gap-2.5 rounded-2xl border border-slate-200/80 bg-white p-10 text-sm text-slate-500 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400">
    <Loader2 className="h-5 w-5 animate-spin text-[#38BDF8]" />
    <span>{label}</span>
  </div>
)

export const ErrorBanner: React.FC<{ message: string; onRetry?: () => void }> = ({ message, onRetry }) => (
  <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-200">
    <div className="flex items-center gap-2">
      <AlertTriangle className="h-4 w-4 shrink-0" />
      <span>{message}</span>
    </div>
    {onRetry && (
      <button
        onClick={onRetry}
        className="rounded-lg bg-rose-600 px-3 py-1 text-xs font-semibold text-white hover:bg-rose-700"
      >
        Retry
      </button>
    )}
  </div>
)

export const EmptyState: React.FC<{ title: string; description: string; action?: React.ReactNode }> = ({
  title,
  description,
  action,
}) => (
  <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-slate-50/70 p-10 text-center dark:border-slate-700 dark:bg-slate-900/50">
    <p className="font-display text-sm font-semibold text-slate-800 dark:text-slate-200">{title}</p>
    <p className="mt-1 max-w-md text-xs text-slate-500 dark:text-slate-400">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
)
