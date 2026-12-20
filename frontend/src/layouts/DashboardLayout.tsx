import React, { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  AlertOctagon,
  ArrowLeftRight,
  BarChart3,
  Bell,
  Boxes,
  BrainCircuit,
  ClockAlert,
  GitCompareArrows,
  HandHeart,
  HeartHandshake,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  Moon,
  QrCode,
  Settings,
  ShieldAlert,
  Sun,
  Truck,
  Users,
  X,
} from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { useAuth } from '@/context/AuthContext'
import { useTheme } from '@/context/ThemeContext'
import { api } from '@/services/api'
import { FrostLinkLogo } from '@/components/UI'
import type { UserRole } from '@/types'

interface NavItem {
  label: string
  to: string
  icon: React.ReactNode
  roles: UserRole[]
}

const NAV_ITEMS: NavItem[] = [
  { label: 'Overview', to: '/app/overview', icon: <LayoutDashboard className="h-4 w-4" />, roles: ['donor', 'ngo', 'beneficiary', 'volunteer', 'admin'] },
  { label: 'Donations', to: '/app/donations', icon: <HeartHandshake className="h-4 w-4" />, roles: ['donor', 'ngo', 'admin'] },
  { label: 'Relief Requests', to: '/app/requests', icon: <HandHeart className="h-4 w-4" />, roles: ['beneficiary', 'ngo', 'admin'] },
  { label: 'Inventory', to: '/app/inventory', icon: <Boxes className="h-4 w-4" />, roles: ['ngo', 'admin'] },
  { label: 'Intelligence Center', to: '/app/intelligence', icon: <BrainCircuit className="h-4 w-4" />, roles: ['ngo', 'admin'] },
  { label: 'Resource Matching', to: '/app/matching', icon: <GitCompareArrows className="h-4 w-4" />, roles: ['ngo', 'admin'] },
  { label: 'NGO Exchange', to: '/app/exchange', icon: <ArrowLeftRight className="h-4 w-4" />, roles: ['ngo', 'admin'] },
  { label: 'Relief Map', to: '/app/map', icon: <MapPin className="h-4 w-4" />, roles: ['donor', 'ngo', 'beneficiary', 'volunteer', 'admin'] },
  { label: 'Deliveries', to: '/app/deliveries', icon: <Truck className="h-4 w-4" />, roles: ['donor', 'ngo', 'beneficiary', 'volunteer', 'admin'] },
  { label: 'QR Scanner', to: '/app/qr-scanner', icon: <QrCode className="h-4 w-4" />, roles: ['ngo', 'beneficiary', 'volunteer', 'admin'] },
  { label: 'Volunteers', to: '/app/volunteers', icon: <Users className="h-4 w-4" />, roles: ['ngo', 'volunteer', 'admin'] },
  { label: 'Expiry Monitor', to: '/app/expiry', icon: <ClockAlert className="h-4 w-4" />, roles: ['ngo', 'admin'] },
  { label: 'Analytics', to: '/app/analytics', icon: <BarChart3 className="h-4 w-4" />, roles: ['donor', 'ngo', 'beneficiary', 'volunteer', 'admin'] },
  { label: 'Notifications', to: '/app/notifications', icon: <Bell className="h-4 w-4" />, roles: ['donor', 'ngo', 'beneficiary', 'volunteer', 'admin'] },
  { label: 'Admin & Audit', to: '/app/admin', icon: <ShieldAlert className="h-4 w-4" />, roles: ['admin'] },
  { label: 'Settings', to: '/app/settings', icon: <Settings className="h-4 w-4" />, roles: ['donor', 'ngo', 'beneficiary', 'volunteer', 'admin'] },
]

export const DashboardLayout: React.FC = () => {
  const { user, logout } = useAuth()
  const { dark, toggleTheme } = useTheme()
  const navigate = useNavigate()
  const [sidebarOpen, setSidebarOpen] = useState(false)

  const { data: emergency } = useQuery({
    queryKey: ['emergency-mode'],
    queryFn: api.getEmergencyMode,
    refetchInterval: 20000,
  })

  const { data: notifications } = useQuery({
    queryKey: ['notifications'],
    queryFn: api.getNotifications,
    enabled: !!user,
    refetchInterval: 20000,
  })

  const unreadCount = (notifications || []).filter((n: any) => !n.is_read).length
  const visibleNav = NAV_ITEMS.filter((item) => user && item.roles.includes(user.role))

  const handleLogout = () => {
    logout()
    navigate('/auth')
  }

  return (
    <div className="flex min-h-screen bg-[#F8FAFC] dark:bg-[#090E1A]">
      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-200 bg-white transition-transform duration-200 dark:border-slate-800 dark:bg-slate-900 lg:static lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4 dark:border-slate-800">
          <NavLink to="/" className="block">
            <FrostLinkLogo />
          </NavLink>
          <button
            onClick={() => setSidebarOpen(false)}
            className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 lg:hidden dark:hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-3 py-4">
          <p className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            {user?.role} workspace
          </p>
          <nav className="space-y-1">
            {visibleNav.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  `flex items-center justify-between rounded-xl px-3 py-2.5 text-sm font-medium transition ${
                    isActive
                      ? 'bg-[#0F172A] text-white shadow-sm dark:bg-[#38BDF8] dark:text-[#0F172A]'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-[#0F172A] dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white'
                  }`
                }
              >
                <span className="flex items-center gap-2.5">
                  {item.icon}
                  {item.label}
                </span>
                {item.to === '/app/notifications' && unreadCount > 0 && (
                  <span className="rounded-full bg-amber-500 px-1.5 py-0.5 text-[10px] font-bold text-white">
                    {unreadCount}
                  </span>
                )}
              </NavLink>
            ))}
          </nav>
        </div>

        <div className="border-t border-slate-100 p-4 dark:border-slate-800">
          <div className="mb-3 rounded-xl bg-slate-50 p-3 dark:bg-slate-800/70">
            <p className="truncate text-xs font-semibold text-[#0F172A] dark:text-white">
              {user?.full_name}
            </p>
            <p className="truncate text-[11px] text-slate-500 dark:text-slate-400">{user?.email}</p>
            <span className="mt-1.5 inline-block rounded-full bg-sky-100 px-2 py-0.5 text-[10px] font-bold uppercase text-sky-800 dark:bg-sky-950 dark:text-[#38BDF8]">
              {user?.role}
            </span>
          </div>
          <button
            onClick={handleLogout}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        {emergency?.enabled && (
          <div className="flex items-center justify-center gap-2 bg-rose-600 px-4 py-2 text-xs font-semibold text-white">
            <AlertOctagon className="h-4 w-4 shrink-0" />
            <span>
              EMERGENCY RELIEF MODE ACTIVE: {emergency.reason || 'Severe cold-wave response prioritized.'}
            </span>
          </div>
        )}

        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-slate-200/80 bg-white/90 px-4 py-3 backdrop-blur dark:border-slate-800 dark:bg-slate-900/90 lg:px-8">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen(true)}
              className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden dark:text-slate-300 dark:hover:bg-slate-800"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div>
              <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
                {user?.org_name || 'FrostLink Humanitarian Network'}
              </span>
              {user?.is_demo && (
                <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                  Demo Mode · Fictional Data
                </span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <button
              onClick={toggleTheme}
              title="Toggle light / dark mode"
              className="rounded-xl border border-slate-200 p-2 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <NavLink
              to="/app/notifications"
              className="relative rounded-xl border border-slate-200 p-2 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-amber-500 text-[10px] font-bold text-white">
                  {unreadCount}
                </span>
              )}
            </NavLink>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
