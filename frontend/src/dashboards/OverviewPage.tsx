import React from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  AlertOctagon,
  ArrowLeftRight,
  Boxes,
  CheckCircle2,
  HandHeart,
  HeartHandshake,
  QrCode,
  Snowflake,
  Truck,
  Users,
} from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import { LoadingBlock, Panel, PriorityBadge, StatCard, StatusBadge } from '@/components/UI'

export const OverviewPage: React.FC = () => {
  const { user } = useAuth()
  const qc = useQueryClient()

  const { data: overview, isLoading } = useQuery({
    queryKey: ['analytics-overview'],
    queryFn: api.getAnalyticsOverview,
  })
  const { data: requests } = useQuery({
    queryKey: ['requests'],
    queryFn: api.getRequests,
    enabled: user?.role !== 'donor',
  })
  const { data: donations } = useQuery({
    queryKey: ['donations'],
    queryFn: api.getDonations,
    enabled: ['donor', 'ngo', 'admin'].includes(user?.role || ''),
  })
  const { data: deliveries } = useQuery({
    queryKey: ['deliveries'],
    queryFn: api.getDeliveries,
  })
  const { data: weather } = useQuery({
    queryKey: ['weather'],
    queryFn: api.getWeather,
  })

  const emergencyMut = useMutation({
    mutationFn: (enabled: boolean) =>
      api.toggleEmergencyMode(
        enabled,
        enabled ? 'Severe cold-wave alert active in Area A (-5.4°C)' : 'Returned to standard monitoring',
      ),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['analytics-overview'] })
      qc.invalidateQueries({ queryKey: ['emergency-mode'] })
    },
  })

  if (isLoading) return <LoadingBlock />

  const emergencyEnabled = overview?.emergency_mode?.enabled

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-[#0F172A] dark:text-white">
            Welcome back, {user?.full_name}
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Role: <span className="font-semibold capitalize">{user?.role}</span> · Live Winter Relief Network Overview
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {user?.role === 'donor' && (
            <Link
              to="/app/donations"
              className="inline-flex items-center gap-2 rounded-xl bg-[#0F172A] px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 dark:bg-[#38BDF8] dark:text-[#0F172A]"
            >
              <HeartHandshake className="h-4 w-4" />
              Create Donation
            </Link>
          )}
          {user?.role === 'beneficiary' && (
            <Link
              to="/app/requests"
              className="inline-flex items-center gap-2 rounded-xl bg-[#14B8A6] px-4 py-2.5 text-sm font-semibold text-white hover:bg-teal-600"
            >
              <HandHeart className="h-4 w-4" />
              Submit Relief Request
            </Link>
          )}
          {user?.role === 'volunteer' && (
            <Link
              to="/app/qr-scanner"
              className="inline-flex items-center gap-2 rounded-xl bg-[#0F172A] px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 dark:bg-[#38BDF8] dark:text-[#0F172A]"
            >
              <QrCode className="h-4 w-4" />
              Open QR Scanner
            </Link>
          )}
          {(user?.role === 'ngo' || user?.role === 'admin') && (
            <button
              onClick={() => emergencyMut.mutate(!emergencyEnabled)}
              disabled={emergencyMut.isPending}
              className={`inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition ${
                emergencyEnabled
                  ? 'bg-rose-600 text-white hover:bg-rose-700'
                  : 'border border-rose-300 bg-rose-50 text-rose-700 hover:bg-rose-100 dark:border-rose-800 dark:bg-rose-950/50 dark:text-rose-300'
              }`}
            >
              <AlertOctagon className="h-4 w-4" />
              {emergencyEnabled ? 'Disable Emergency Mode' : 'Activate Emergency Mode'}
            </button>
          )}
        </div>
      </div>

      {/* Role-aware KPIs */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="People Supported"
          value={overview?.people_supported ?? 0}
          hint="Verified relief coverage"
          icon={<Users className="h-5 w-5" />}
          tone="teal"
        />
        <StatCard
          label="Total Donations"
          value={overview?.total_donations ?? 0}
          hint={`${overview?.total_donated_units ?? 0} total units offered`}
          icon={<HeartHandshake className="h-5 w-5" />}
          tone="frost"
        />
        <StatCard
          label="Pending Transfers"
          value={overview?.pending_transfers ?? 0}
          hint="NGO-to-NGO redistribution"
          icon={<ArrowLeftRight className="h-5 w-5" />}
          tone="amber"
        />
        <StatCard
          label="Verified Deliveries"
          value={overview?.deliveries_completed ?? 0}
          hint={`${overview?.active_volunteers ?? 0} active volunteers`}
          icon={<Truck className="h-5 w-5" />}
          tone="navy"
        />
      </div>

      {/* Cold-Wave Weather Strip */}
      <Panel
        title="Cold-Wave Weather Pulse (Open-Meteo)"
        subtitle="WarmthOS calculated risk indicators are distinct from official government weather warnings."
        action={
          (user?.role === 'ngo' || user?.role === 'admin') && (
            <Link to="/app/intelligence" className="text-xs font-semibold text-[#0284C7] hover:underline dark:text-[#38BDF8]">
              Open Intelligence Center →
            </Link>
          )
        }
      >
        <div className="grid gap-3 md:grid-cols-3">
          {(weather?.areas || []).map((w: any) => (
            <div
              key={w.area_code}
              className="flex items-center justify-between rounded-xl border border-slate-200/80 bg-slate-50/70 p-3.5 dark:border-slate-800 dark:bg-slate-800/40"
            >
              <div>
                <p className="text-xs font-bold text-[#0F172A] dark:text-white">{w.area_name}</p>
                <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                  Min 24h: {w.min_forecast_temp_c}°C · Wind {w.wind_speed_kmh} km/h
                </p>
              </div>
              <div className="text-right">
                <p className="font-display text-lg font-extrabold text-[#0F172A] dark:text-white">
                  {w.temperature_c}°C
                </p>
                <PriorityBadge priority={w.cold_wave_risk} />
              </div>
            </div>
          ))}
        </div>
      </Panel>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Area Unmet Demand Chart */}
        <Panel title="Area-Wise Relief Coverage vs Unmet Demand" subtitle="Blankets & winter essentials across active regions">
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={overview?.area_unmet_demand || []}>
                <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                <XAxis dataKey="area_code" tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="covered" name="Covered Units" fill="#14B8A6" radius={[6, 6, 0, 0]} />
                <Bar dataKey="unmet" name="Unmet Demand" fill="#F59E0B" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>

        {/* Role-specific live queue */}
        {user?.role === 'donor' ? (
          <Panel
            title="My Recent Donations"
            subtitle="Track verification, pickup, and anonymized delivery confirmation"
            action={<Link to="/app/donations" className="text-xs font-semibold text-[#0284C7] hover:underline">View all</Link>}
          >
            <div className="space-y-3">
              {(donations || []).slice(0, 4).map((d: any) => (
                <div key={d.donation_id} className="flex items-center justify-between rounded-xl border border-slate-100 p-3 dark:border-slate-800">
                  <div>
                    <p className="text-sm font-semibold">{d.title}</p>
                    <p className="text-xs text-slate-500">
                      {d.quantity} {d.category} · {d.area_code}
                    </p>
                  </div>
                  <StatusBadge status={d.status} />
                </div>
              ))}
            </div>
          </Panel>
        ) : user?.role === 'volunteer' ? (
          <Panel
            title="Active & Available Delivery Routes"
            subtitle="Accept pending routes or scan QR codes at handover"
            action={<Link to="/app/deliveries" className="text-xs font-semibold text-[#0284C7] hover:underline">Manage deliveries</Link>}
          >
            <div className="space-y-3">
              {(deliveries || []).slice(0, 4).map((del: any) => (
                <div key={del.delivery_id} className="flex items-center justify-between rounded-xl border border-slate-100 p-3 dark:border-slate-800">
                  <div>
                    <p className="text-sm font-semibold">
                      {del.delivery_id} · {del.quantity} {del.category}
                    </p>
                    <p className="text-xs text-slate-500">
                      {del.pickup_location} → {del.dropoff_location}
                    </p>
                  </div>
                  <StatusBadge status={del.status} />
                </div>
              ))}
            </div>
          </Panel>
        ) : (
          <Panel
            title="Top Urgency Relief Requests"
            subtitle="Ranked automatically by WarmthOS weather-aware scoring"
            action={<Link to="/app/requests" className="text-xs font-semibold text-[#0284C7] hover:underline">Open queue</Link>}
          >
            <div className="space-y-3">
              {(requests || []).slice(0, 4).map((r: any) => {
                const unmet = Math.max(0, r.required_quantity - (r.available_supplies + r.fulfilled_quantity))
                return (
                  <div key={r.request_id} className="flex items-center justify-between rounded-xl border border-slate-100 p-3 dark:border-slate-800">
                    <div>
                      <p className="text-sm font-semibold">
                        {r.area_name} · {r.category}
                      </p>
                      <p className="text-xs text-slate-500">
                        {r.people_affected} people · {unmet} unmet units · Score {r.urgency_score}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <PriorityBadge priority={r.priority_level} />
                      <StatusBadge status={r.status} />
                    </div>
                  </div>
                )
              })}
            </div>
          </Panel>
        )}
      </div>
    </div>
  )
}
