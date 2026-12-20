import React from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AuthProvider, useAuth } from '@/context/AuthContext'
import { ThemeProvider } from '@/context/ThemeContext'
import { DashboardLayout } from '@/layouts/DashboardLayout'
import { LandingPage } from '@/pages/LandingPage'
import { AuthPage } from '@/pages/AuthPage'
import { OverviewPage } from '@/dashboards/OverviewPage'
import { DonationsPage } from '@/dashboards/DonationsPage'
import { RequestsPage } from '@/dashboards/RequestsPage'
import { InventoryPage } from '@/dashboards/InventoryPage'
import { IntelligenceCenterPage } from '@/dashboards/IntelligenceCenterPage'
import { MatchingPage } from '@/dashboards/MatchingPage'
import { ExchangePage } from '@/dashboards/ExchangePage'
import { DeliveriesPage, QRScannerPage, ReliefMapPage } from '@/dashboards/DeliveriesAndQRPages'
import {
  AdminPage,
  AnalyticsPage,
  ExpiryMonitorPage,
  NotificationsPage,
  SettingsPage,
  VolunteersPage,
} from '@/dashboards/OperationsPages'
import { LoadingBlock } from '@/components/UI'
import type { UserRole } from '@/types'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      staleTime: 10000,
    },
  },
})

const ProtectedRoute: React.FC<{ roles?: UserRole[]; children: React.ReactNode }> = ({
  roles,
  children,
}) => {
  const { user, loading } = useAuth()
  if (loading) {
    return (
      <div className="p-8">
        <LoadingBlock label="Checking FrostLink session..." />
      </div>
    )
  }
  if (!user) return <Navigate to="/auth" replace />
  if (roles && !roles.includes(user.role)) return <Navigate to="/app/overview" replace />
  return <>{children}</>
}

export const App: React.FC = () => {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/" element={<LandingPage />} />
              <Route path="/auth" element={<AuthPage />} />

              <Route
                path="/app"
                element={
                  <ProtectedRoute>
                    <DashboardLayout />
                  </ProtectedRoute>
                }
              >
                <Route index element={<Navigate to="/app/overview" replace />} />
                <Route path="overview" element={<OverviewPage />} />
                <Route
                  path="donations"
                  element={
                    <ProtectedRoute roles={['donor', 'ngo', 'admin']}>
                      <DonationsPage />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="requests"
                  element={
                    <ProtectedRoute roles={['beneficiary', 'ngo', 'admin']}>
                      <RequestsPage />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="inventory"
                  element={
                    <ProtectedRoute roles={['ngo', 'admin']}>
                      <InventoryPage />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="intelligence"
                  element={
                    <ProtectedRoute roles={['ngo', 'admin']}>
                      <IntelligenceCenterPage />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="matching"
                  element={
                    <ProtectedRoute roles={['ngo', 'admin']}>
                      <MatchingPage />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="exchange"
                  element={
                    <ProtectedRoute roles={['ngo', 'admin']}>
                      <ExchangePage />
                    </ProtectedRoute>
                  }
                />
                <Route path="map" element={<ReliefMapPage />} />
                <Route path="deliveries" element={<DeliveriesPage />} />
                <Route
                  path="qr-scanner"
                  element={
                    <ProtectedRoute roles={['ngo', 'beneficiary', 'volunteer', 'admin']}>
                      <QRScannerPage />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="volunteers"
                  element={
                    <ProtectedRoute roles={['ngo', 'volunteer', 'admin']}>
                      <VolunteersPage />
                    </ProtectedRoute>
                  }
                />
                <Route
                  path="expiry"
                  element={
                    <ProtectedRoute roles={['ngo', 'admin']}>
                      <ExpiryMonitorPage />
                    </ProtectedRoute>
                  }
                />
                <Route path="analytics" element={<AnalyticsPage />} />
                <Route path="notifications" element={<NotificationsPage />} />
                <Route
                  path="admin"
                  element={
                    <ProtectedRoute roles={['admin']}>
                      <AdminPage />
                    </ProtectedRoute>
                  }
                />
                <Route path="settings" element={<SettingsPage />} />
              </Route>

              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </ThemeProvider>
    </QueryClientProvider>
  )
}

export default App
