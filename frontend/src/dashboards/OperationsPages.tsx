import React, { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Bell,
  Check,
  ClockAlert,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Users,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import { useTheme } from '@/context/ThemeContext'
import { EmptyState, ErrorBanner, LoadingBlock, Panel, StatCard, StatusBadge } from '@/components/UI'

const PIE_COLORS = ['#0F172A', '#38BDF8', '#14B8A6', '#F59E0B', '#6366F1']

export const VolunteersPage: React.FC = () => {
  const { data: volunteers, isLoading, error, refetch } = useQuery({
    queryKey: ['volunteers'],
    queryFn: api.getVolunteers,
  })

  if (isLoading) return <LoadingBlock />
  if (error) return <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold">Volunteer Fleet</h1>
        <p className="text-sm text-slate-500">Registered winter relief drivers, capacity, and availability.</p>
      </div>
      <Panel>
        {!volunteers?.length ? (
          <EmptyState title="No volunteers registered" description="Volunteers can sign up via the registration page." />
        ) : (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {volunteers.map((v: any) => (
              <div key={v.volunteer_id} className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
                <div className="flex items-center justify-between">
                  <span className="font-display text-sm font-bold">{v.full_name}</span>
                  <StatusBadge status={v.availability_status} />
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  {v.vehicle_type} · Capacity {v.capacity_units} units · {v.area_code}
                </p>
                <p className="mt-2 text-xs font-semibold text-teal-600">
                  {v.completed_deliveries} completed deliveries
                </p>
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  )
}

export const ExpiryMonitorPage: React.FC = () => {
  const qc = useQueryClient()
  const [scanMsg, setScanMsg] = useState<string | null>(null)
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['expiring-inventory'],
    queryFn: () => api.getExpiring(false),
  })

  const scanMut = useMutation({
    mutationFn: () => api.getExpiring(true),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ['expiring-inventory'] })
      qc.invalidateQueries({ queryKey: ['notifications'] })
      setScanMsg(`Expiry scan complete: ${res.expiring_soon.length} near-expiry batch(es), ${res.quarantined_units} expired units quarantined.`)
    },
  })

  if (isLoading) return <LoadingBlock />
  if (error) return <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold">Expiry & Waste Prevention Monitor</h1>
          <p className="text-sm text-slate-500">
            First-Expiry-First-Out (FEFO) prioritization and automated quarantine of expired food rations.
          </p>
        </div>
        <button
          onClick={() => scanMut.mutate()}
          disabled={scanMut.isPending}
          className="inline-flex items-center gap-2 rounded-xl bg-[#0F172A] px-4 py-2.5 text-xs font-semibold text-white hover:bg-slate-800 dark:bg-[#38BDF8] dark:text-[#0F172A]"
        >
          <RefreshCw className="h-4 w-4" />
          Run Scheduled Expiry Scan & Notify
        </button>
      </div>

      {scanMsg && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs font-semibold text-amber-900 dark:border-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
          {scanMsg}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        <StatCard label="At-Risk Perishable Units (FEFO)" value={data?.at_risk_units ?? 0} icon={<ClockAlert className="h-5 w-5" />} tone="amber" />
        <StatCard label="Quarantined Expired Units" value={data?.quarantined_units ?? 0} icon={<ShieldAlert className="h-5 w-5" />} tone="rose" />
      </div>

      <Panel title="Near-Expiry Batches (FEFO Priority)" subtitle="Never recommend expired stock for distribution">
        {!data?.expiring_soon?.length ? (
          <EmptyState title="No near-expiry batches" description="All perishable stock is well within safe shelf life." />
        ) : (
          <div className="space-y-3">
            {data.expiring_soon.map((item: any) => (
              <div key={item.inventory_id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50/40 p-4 dark:border-amber-900 dark:bg-amber-950/20">
                <div>
                  <p className="font-display text-sm font-bold">{item.item_name}</p>
                  <p className="text-xs text-slate-600 dark:text-slate-300">
                    {item.org_name} · {item.quantity_available} units · Expires {item.expiry_date}
                  </p>
                </div>
                <div className="text-right">
                  <span className="rounded-full bg-amber-500 px-2.5 py-1 text-xs font-bold text-white">
                    {item.days_left} days left
                  </span>
                  <p className="mt-1 text-[11px] font-medium text-amber-700 dark:text-amber-300">{item.fefo_action}</p>
                </div>
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  )
}

export const AnalyticsPage: React.FC = () => {
  const { data: overview, isLoading, error, refetch } = useQuery({
    queryKey: ['analytics-overview'],
    queryFn: api.getAnalyticsOverview,
  })

  if (isLoading) return <LoadingBlock />
  if (error) return <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold">Impact & Operations Analytics</h1>
        <p className="text-sm text-slate-500">Verified relief impact, fulfillment metrics, and wastage prevention.</p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Requests Fulfilled" value={`${overview?.requests_fulfilled ?? 0} / ${overview?.requests_total ?? 0}`} tone="teal" />
        <StatCard label="Avg Fulfillment Time" value={`${overview?.average_fulfillment_hours ?? 14.2} hrs`} tone="frost" />
        <StatCard label="Active NGOs" value={overview?.active_ngos ?? 0} tone="navy" />
        <StatCard label="Expired Wastage Units" value={overview?.expiry_wastage_units ?? 0} hint="Blocked via quarantine" tone="amber" />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Area-Wise Unmet Demand" subtitle="Covered vs remaining shortage by relief zone">
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={overview?.area_unmet_demand || []}>
                <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                <XAxis dataKey="area_code" />
                <YAxis />
                <Tooltip />
                <Bar dataKey="covered" name="Covered" fill="#14B8A6" radius={[6, 6, 0, 0]} />
                <Bar dataKey="unmet" name="Unmet Demand" fill="#F59E0B" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Panel>

        <Panel title="Available Inventory by Category" subtitle="Current active units across verified hubs">
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={overview?.inventory_distribution || []}
                  dataKey="units"
                  nameKey="category"
                  cx="50%"
                  cy="50%"
                  outerRadius={95}
                  label={(e) => `${e.category}: ${e.units}`}
                >
                  {(overview?.inventory_distribution || []).map((_: any, i: number) => (
                    <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Panel>
      </div>
    </div>
  )
}

export const NotificationsPage: React.FC = () => {
  const qc = useQueryClient()
  const { data: notifications, isLoading, error, refetch } = useQuery({
    queryKey: ['notifications'],
    queryFn: api.getNotifications,
  })

  const readMut = useMutation({
    mutationFn: api.markNotificationRead,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['notifications'] }),
  })

  if (isLoading) return <LoadingBlock />
  if (error) return <ErrorBanner message={(error as Error).message} onRetry={() => refetch()} />

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold">Notifications & Alerts</h1>
        <p className="text-sm text-slate-500">Cold-wave warnings, expiry alerts, transfer approvals, and delivery confirmations.</p>
      </div>

      <Panel>
        {!notifications?.length ? (
          <EmptyState title="No notifications" description="You are all caught up." />
        ) : (
          <div className="space-y-3">
            {notifications.map((n: any) => (
              <div
                key={n.notification_id}
                className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border p-4 ${
                  n.is_read ? 'border-slate-200 opacity-70 dark:border-slate-800' : 'border-sky-200 bg-sky-50/40 dark:border-sky-900 dark:bg-sky-950/20'
                }`}
              >
                <div className="flex items-start gap-3">
                  <Bell className="mt-0.5 h-4 w-4 text-[#38BDF8]" />
                  <div>
                    <p className="text-sm font-bold">{n.title}</p>
                    <p className="text-xs text-slate-600 dark:text-slate-300">{n.message}</p>
                    <p className="mt-1 text-[10px] text-slate-400">{new Date(n.created_at).toLocaleString()}</p>
                  </div>
                </div>
                {!n.is_read && (
                  <button
                    onClick={() => readMut.mutate(n.notification_id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1 text-xs font-semibold hover:bg-white dark:border-slate-700"
                  >
                    <Check className="h-3.5 w-3.5" />
                    Mark Read
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </Panel>
    </div>
  )
}

export const AdminPage: React.FC = () => {
  const qc = useQueryClient()
  const [msg, setMsg] = useState<string | null>(null)

  const { data: users } = useQuery({ queryKey: ['admin-users'], queryFn: api.getAdminUsers })
  const { data: orgs } = useQuery({ queryKey: ['organisations'], queryFn: api.getOrganisations })
  const { data: logs } = useQuery({ queryKey: ['audit-logs'], queryFn: api.getAuditLogs })
  const { data: complaints } = useQuery({ queryKey: ['complaints'], queryFn: api.getComplaints })

  const toggleUserMut = useMutation({
    mutationFn: api.toggleUserActive,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-users'] }),
  })

  const verifyUserMut = useMutation({
    mutationFn: api.verifyUserAccount,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['admin-users'] })
      setMsg('User account verified and approved.')
    },
  })

  const verifyOrgMut = useMutation({
    mutationFn: ({ id, verified }: { id: string; verified: boolean }) =>
      api.updateOrganisation(id, { verified }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['organisations'] }),
  })

  const resolveCmpMut = useMutation({
    mutationFn: (id: string) => api.updateComplaint(id, { status: 'Resolved', resolution_note: 'Reviewed and resolved by Admin' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['complaints'] }),
  })

  const resetMut = useMutation({
    mutationFn: api.resetDemo,
    onSuccess: (res) => {
      qc.invalidateQueries()
      setMsg(res.message)
    },
  })

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold">System Administration & Audit Logs</h1>
          <p className="text-sm text-slate-500">User governance, NGO/shelter verification, complaints, and immutable audit trail.</p>
        </div>
        <button
          onClick={() => resetMut.mutate()}
          disabled={resetMut.isPending}
          className="inline-flex items-center gap-2 rounded-xl border border-amber-300 bg-amber-50 px-4 py-2 text-xs font-semibold text-amber-800 hover:bg-amber-100"
        >
          <RotateCcw className="h-3.5 w-3.5" />
          Reset Area A/B/C Demo Data
        </button>
      </div>

      {msg && (
        <div className="rounded-xl border border-teal-200 bg-teal-50 px-4 py-2.5 text-xs font-semibold text-teal-800">
          {msg}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Organisations & Verification">
          <div className="space-y-2.5">
            {(orgs || []).map((o: any) => (
              <div key={o.org_id} className="flex items-center justify-between rounded-xl border border-slate-100 p-3 dark:border-slate-800">
                <div>
                  <p className="text-sm font-bold">{o.name}</p>
                  <p className="text-xs text-slate-500">
                    {o.org_type.toUpperCase()} · Safety Stock {o.safety_stock_units}
                  </p>
                </div>
                <button
                  onClick={() => verifyOrgMut.mutate({ id: o.org_id, verified: !o.verified })}
                  className={`rounded-lg px-3 py-1 text-xs font-semibold ${
                    o.verified ? 'bg-teal-100 text-teal-800' : 'bg-amber-100 text-amber-800'
                  }`}
                >
                  {o.verified ? 'Verified' : 'Verify Now'}
                </button>
              </div>
            ))}
          </div>
        </Panel>

        <Panel title="Complaints & Escalations">
          <div className="space-y-2.5">
            {(complaints || []).map((c: any) => (
              <div key={c.complaint_id} className="flex items-center justify-between rounded-xl border border-slate-100 p-3 dark:border-slate-800">
                <div>
                  <p className="text-sm font-bold">{c.subject}</p>
                  <p className="text-xs text-slate-500">{c.description}</p>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={c.status} />
                  {c.status !== 'Resolved' && (
                    <button
                      onClick={() => resolveCmpMut.mutate(c.complaint_id)}
                      className="rounded-lg bg-[#0F172A] px-2.5 py-1 text-xs font-semibold text-white"
                    >
                      Resolve
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </Panel>
      </div>

      <Panel title="Registered Users">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 text-slate-400 dark:border-slate-800">
              <tr>
                <th className="py-2 pr-3">Name</th>
                <th className="py-2 pr-3">Email</th>
                <th className="py-2 pr-3">Role</th>
                <th className="py-2 pr-3">Verified</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {(users || []).map((u: any) => (
                <tr key={u.user_id}>
                  <td className="py-2.5 pr-3 font-semibold">{u.full_name}</td>
                  <td className="py-2.5 pr-3">{u.email}</td>
                  <td className="py-2.5 pr-3 uppercase">{u.role}</td>
                  <td className="py-2.5 pr-3">
                    <StatusBadge status={u.is_verified ? 'Verified' : 'Pending'} />
                  </td>
                  <td className="py-2.5 pr-3"><StatusBadge status={u.is_active ? 'Active' : 'Suspended'} /></td>
                  <td className="py-2.5 flex flex-wrap gap-1.5">
                    {!u.is_verified && (
                      <button
                        onClick={() => verifyUserMut.mutate(u.user_id)}
                        className="rounded-lg bg-[#14B8A6] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-teal-600"
                      >
                        Approve
                      </button>
                    )}
                    {u.role !== 'admin' && (
                      <button
                        onClick={() => toggleUserMut.mutate(u.user_id)}
                        className="rounded-lg border border-slate-200 px-2.5 py-1 text-[11px] font-semibold hover:bg-slate-50"
                      >
                        {u.is_active ? 'Suspend' : 'Activate'}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel title="Audit Trail" subtitle="CloudWatch-ready security and operational event logs">
        <div className="max-h-72 space-y-2 overflow-y-auto text-xs">
          {(logs || []).map((l: any) => (
            <div key={l.log_id} className="flex flex-wrap items-center justify-between rounded-lg bg-slate-50 px-3 py-2 dark:bg-slate-800/60">
              <span>
                <strong className="font-mono">{l.action}</strong> · {l.entity_type} ({l.entity_id || '-'}) ·{' '}
                <span className="text-slate-500">{l.actor_email}</span>
              </span>
              <span className="text-[11px] text-slate-400">{new Date(l.created_at).toLocaleString()}</span>
            </div>
          ))}
        </div>
      </Panel>
    </div>
  )
}

export const SettingsPage: React.FC = () => {
  const { user, refreshProfile } = useAuth()
  const { dark, toggleTheme } = useTheme()
  const [subject, setSubject] = useState('')
  const [description, setDescription] = useState('')
  const [sent, setSent] = useState(false)
  const [uploadMsg, setUploadMsg] = useState<string | null>(null)
  const [uploadErr, setUploadErr] = useState<string | null>(null)

  const cmpMut = useMutation({
    mutationFn: api.createComplaint,
    onSuccess: () => {
      setSent(true)
      setSubject('')
      setDescription('')
    },
  })

  const handleProfileUpload = async (file?: File) => {
    if (!file) return
    setUploadErr(null)
    setUploadMsg(null)
    try {
      await api.uploadProfileImage(file)
      await refreshProfile()
      setUploadMsg('Profile photo updated.')
    } catch (e: any) {
      setUploadErr(e.message)
    }
  }

  const handleNgoDocUpload = async (file?: File) => {
    if (!file) return
    setUploadErr(null)
    setUploadMsg(null)
    try {
      await api.uploadNgoVerificationDoc(file)
      await refreshProfile()
      setUploadMsg('NGO verification document uploaded securely.')
    } catch (e: any) {
      setUploadErr(e.message)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold">Account & Platform Settings</h1>
        <p className="text-sm text-slate-500">Manage preferences, upload verification media, or report an operational issue.</p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Profile & Appearance">
          <div className="space-y-3 text-sm">
            <p><strong>Name:</strong> {user?.full_name}</p>
            <p><strong>Email:</strong> {user?.email}</p>
            <p><strong>Role:</strong> <span className="uppercase">{user?.role}</span> · {user?.is_verified ? 'Verified' : 'Pending Verification'}</p>
            <p><strong>Area:</strong> {user?.area_code || 'Network-wide'}</p>
            <div className="flex flex-wrap gap-2 pt-2">
              <button
                onClick={toggleTheme}
                className="rounded-xl bg-[#0F172A] px-4 py-2 text-xs font-semibold text-white dark:bg-[#38BDF8] dark:text-[#0F172A]"
              >
                Switch to {dark ? 'Light' : 'Dark'} Mode
              </button>
              <label className="cursor-pointer rounded-xl border border-slate-200 px-3.5 py-2 text-xs font-semibold hover:bg-slate-50 dark:border-slate-700">
                Upload Profile Photo
                <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => handleProfileUpload(e.target.files?.[0])} className="hidden" />
              </label>
              {(user?.role === 'ngo' || user?.role === 'admin') && (
                <label className="cursor-pointer rounded-xl border border-sky-200 bg-sky-50 px-3.5 py-2 text-xs font-semibold text-sky-800 hover:bg-sky-100">
                  Upload NGO Verification Doc
                  <input type="file" accept="image/png,image/jpeg,image/webp,application/pdf" onChange={(e) => handleNgoDocUpload(e.target.files?.[0])} className="hidden" />
                </label>
              )}
            </div>
            {uploadMsg && <p className="text-xs font-semibold text-teal-600">{uploadMsg}</p>}
            {uploadErr && <p className="text-xs font-semibold text-rose-600">{uploadErr}</p>}
          </div>
        </Panel>

        <Panel title="Report Issue / Complaint">
          <form
            onSubmit={(e) => {
              e.preventDefault()
              cmpMut.mutate({ subject, description })
            }}
            className="space-y-3"
          >
            <input
              required
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              placeholder="Subject"
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
            <textarea
              required
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Describe the delivery, inventory, or access issue..."
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
            {sent && (
              <p className="text-xs font-semibold text-teal-600">
                Complaint submitted for administrator review.
              </p>
            )}
            <button
              type="submit"
              disabled={cmpMut.isPending}
              className="rounded-xl bg-[#14B8A6] px-4 py-2 text-xs font-semibold text-white hover:bg-teal-600"
            >
              Submit Report
            </button>
          </form>
        </Panel>
      </div>
    </div>
  )
}
