import React, { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowLeft, KeyRound, ShieldCheck, UserPlus } from 'lucide-react'
import { useAuth } from '@/context/AuthContext'
import { api } from '@/services/api'
import { FrostLinkLogo } from '@/components/UI'

const DEMO_QUICK_ACCOUNTS = [
  { label: 'Donor', email: 'donor@frostlink.demo', desc: 'Offer donations & track impact' },
  { label: 'NGO (Area A)', email: 'ngo.areaa@frostlink.demo', desc: 'Verify requests & receive aid' },
  { label: 'NGO (Area C Hub)', email: 'ngo.areac@frostlink.demo', desc: 'Manage surplus & approve transfers' },
  { label: 'Shelter / Beneficiary', email: 'shelter@frostlink.demo', desc: 'Request essentials & confirm QR' },
  { label: 'Volunteer', email: 'volunteer@frostlink.demo', desc: 'Accept deliveries & scan QR' },
  { label: 'System Admin', email: 'admin@frostlink.demo', desc: 'Audit logs, users & governance' },
]

export const AuthPage: React.FC = () => {
  const [searchParams] = useSearchParams()
  const initialMode = searchParams.get('mode') === 'register' ? 'register' : 'login'
  const initialRole = searchParams.get('role') || 'donor'

  const [mode, setMode] = useState<'login' | 'register' | 'reset'>(initialMode)
  const [email, setEmail] = useState('ngo.areac@frostlink.demo')
  const [password, setPassword] = useState('FrostDemo123!')
  const [fullName, setFullName] = useState('')
  const [role, setRole] = useState(initialRole)
  const [areaCode, setAreaCode] = useState('AREA-A')
  const [resetToken, setResetToken] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [resetRequested, setResetRequested] = useState(false)
  const [infoMsg, setInfoMsg] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const { login, register } = useAuth()
  const navigate = useNavigate()

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setInfoMsg(null)
    setSubmitting(true)
    try {
      if (mode === 'login') {
        await login(email, password)
        navigate('/app/overview')
      } else if (mode === 'register') {
        await register({ email, password, full_name: fullName, role, area_code: areaCode })
        navigate('/app/overview')
      } else {
        if (!resetRequested) {
          const res = await api.requestPasswordReset(email)
          setResetRequested(true)
          if (res.demo_reset_token) {
            setResetToken(res.demo_reset_token)
            setInfoMsg('Demo reset token pre-filled below. Enter your new password.')
          } else {
            setInfoMsg(res.message)
          }
        } else {
          const res = await api.confirmPasswordReset(resetToken, newPassword)
          setInfoMsg(res.message)
          setResetRequested(false)
          setMode('login')
        }
      }
    } catch (err: any) {
      setError(err.message || 'Authentication failed.')
    } finally {
      setSubmitting(false)
    }
  }

  const handleQuickDemo = async (demoEmail: string) => {
    setError(null)
    setSubmitting(true)
    try {
      await login(demoEmail, 'FrostDemo123!')
      navigate('/app/overview')
    } catch (err: any) {
      setError(err.message || 'Demo login failed.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="min-h-screen bg-[#F8FAFC] px-4 py-8 dark:bg-[#090E1A]">
      <div className="mx-auto max-w-5xl">
        <div className="mb-8 flex items-center justify-between">
          <Link to="/" className="inline-flex items-center gap-2 text-sm font-medium text-slate-600 hover:text-[#0F172A] dark:text-slate-300">
            <ArrowLeft className="h-4 w-4" />
            Back to FrostLink Home
          </Link>
          <FrostLinkLogo />
        </div>

        <div className="grid gap-8 lg:grid-cols-2">
          {/* Form */}
          <div className="rounded-2xl border border-slate-200 bg-white p-7 shadow-card dark:border-slate-800 dark:bg-slate-900">
            <div className="mb-6 flex gap-2 rounded-xl bg-slate-100 p-1 dark:bg-slate-800">
              <button
                type="button"
                onClick={() => setMode('login')}
                className={`flex-1 rounded-lg py-2 text-sm font-semibold transition ${
                  mode === 'login' ? 'bg-white text-[#0F172A] shadow-sm dark:bg-slate-900 dark:text-white' : 'text-slate-500'
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => setMode('register')}
                className={`flex-1 rounded-lg py-2 text-sm font-semibold transition ${
                  mode === 'register' ? 'bg-white text-[#0F172A] shadow-sm dark:bg-slate-900 dark:text-white' : 'text-slate-500'
                }`}
              >
                Register Account
              </button>
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === 'register' && (
                <>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                      Full Name
                    </label>
                    <input
                      required
                      type="text"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="e.g. Maya Patel"
                      className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                        Role
                      </label>
                      <select
                        value={role}
                        onChange={(e) => setRole(e.target.value)}
                        className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-950"
                      >
                        <option value="donor">Donor</option>
                        <option value="ngo">NGO Coordinator</option>
                        <option value="beneficiary">Beneficiary / Shelter</option>
                        <option value="volunteer">Volunteer Driver</option>
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                        Area Zone
                      </label>
                      <select
                        value={areaCode}
                        onChange={(e) => setAreaCode(e.target.value)}
                        className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-950"
                      >
                        <option value="AREA-A">Area A – North Valley</option>
                        <option value="AREA-B">Area B – East Ridge</option>
                        <option value="AREA-C">Area C – Central Hub</option>
                      </select>
                    </div>
                  </div>
                </>
              )}

              <div>
                <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                  Email Address
                </label>
                <input
                  required
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-950"
                />
              </div>

              {mode !== 'reset' ? (
                <div>
                  <div className="mb-1 flex items-center justify-between">
                    <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                      Password
                    </label>
                    {mode === 'login' && (
                      <button
                        type="button"
                        onClick={() => {
                          setMode('reset')
                          setResetRequested(false)
                          setError(null)
                          setInfoMsg(null)
                        }}
                        className="text-[11px] font-semibold text-[#0284C7] hover:underline dark:text-[#38BDF8]"
                      >
                        Forgot password?
                      </button>
                    )}
                  </div>
                  <input
                    required
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-950"
                  />
                </div>
              ) : resetRequested ? (
                <>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                      Reset Token
                    </label>
                    <input
                      required
                      type="text"
                      value={resetToken}
                      onChange={(e) => setResetToken(e.target.value)}
                      className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-300">
                      New Password
                    </label>
                    <input
                      required
                      type="password"
                      minLength={6}
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                      className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                </>
              ) : null}

              {infoMsg && (
                <div className="rounded-xl border border-teal-200 bg-teal-50 px-3 py-2 text-xs text-teal-800 dark:border-teal-900 dark:bg-teal-950/60 dark:text-teal-200">
                  {infoMsg}
                </div>
              )}

              {error && (
                <div className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/60 dark:text-rose-200">
                  {error}
                </div>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#0F172A] py-3 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:opacity-60 dark:bg-[#38BDF8] dark:text-[#0F172A]"
              >
                {mode === 'login' ? <KeyRound className="h-4 w-4" /> : <UserPlus className="h-4 w-4" />}
                {submitting
                  ? 'Processing...'
                  : mode === 'login'
                    ? 'Sign In to Dashboard'
                    : mode === 'register'
                      ? 'Create FrostLink Account'
                      : resetRequested
                        ? 'Confirm Password Reset'
                        : 'Request Reset Token'}
              </button>
            </form>
          </div>

          {/* Demo Role Switcher */}
          <div className="rounded-2xl border border-slate-200 bg-white p-7 shadow-card dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-sky-600 dark:text-[#38BDF8]">
              <ShieldCheck className="h-4 w-4" />
              Hackathon Demo Mode · Instant Role Access
            </div>
            <h2 className="mt-2 font-display text-xl font-bold text-[#0F172A] dark:text-white">
              One-Click Demo Accounts
            </h2>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              All demo accounts use password <code className="rounded bg-slate-100 px-1.5 py-0.5 dark:bg-slate-800">FrostDemo123!</code> and explore fictional Area A/B/C relief data.
            </p>

            <div className="mt-5 grid gap-2.5 sm:grid-cols-2">
              {DEMO_QUICK_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  disabled={submitting}
                  onClick={() => handleQuickDemo(acc.email)}
                  className="rounded-xl border border-slate-200 p-3 text-left transition hover:border-[#38BDF8] hover:bg-sky-50/50 dark:border-slate-800 dark:hover:border-[#38BDF8] dark:hover:bg-sky-950/30"
                >
                  <p className="text-sm font-bold text-[#0F172A] dark:text-white">{acc.label}</p>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400">{acc.desc}</p>
                  <p className="mt-1 truncate font-mono text-[10px] text-sky-700 dark:text-[#38BDF8]">
                    {acc.email}
                  </p>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
