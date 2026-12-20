const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1'

export function getStoredToken(): string | null {
  return localStorage.getItem('frostlink_token')
}

export function getStoredRefreshToken(): string | null {
  return localStorage.getItem('frostlink_refresh_token')
}

async function tryRefreshTokens(): Promise<string | null> {
  const rt = getStoredRefreshToken()
  if (!rt) return null
  try {
    const res = await fetch(`${API_BASE}/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: rt }),
    })
    if (!res.ok) return null
    const data = await res.json()
    localStorage.setItem('frostlink_token', data.access_token)
    if (data.refresh_token) {
      localStorage.setItem('frostlink_refresh_token', data.refresh_token)
    }
    return data.access_token
  } catch {
    return null
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  _retried = false,
): Promise<T> {
  const token = getStoredToken()
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string> | undefined),
  }
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  })

  if (res.status === 401 && !_retried && !path.startsWith('/auth/login') && !path.startsWith('/auth/refresh')) {
    const newToken = await tryRefreshTokens()
    if (newToken) {
      return apiRequest<T>(path, options, true)
    }
  }

  if (!res.ok) {
    let message = `Request failed (${res.status})`
    try {
      const errBody = await res.json()
      if (typeof errBody.detail === 'string') {
        message = errBody.detail
      } else if (Array.isArray(errBody.detail)) {
        message = errBody.detail.map((d: any) => d.msg || JSON.stringify(d)).join(', ')
      }
    } catch {
      // ignore json parse failure
    }
    throw new Error(message)
  }

  if (res.status === 204) {
    return {} as T
  }
  return res.json() as Promise<T>
}

export const api = {
  // Auth
  login: (email: string, password: string) =>
    apiRequest<any>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  register: (payload: any) =>
    apiRequest<any>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  logoutSession: (refresh_token: string) =>
    apiRequest<any>('/auth/logout', {
      method: 'POST',
      body: JSON.stringify({ refresh_token }),
    }),
  requestPasswordReset: (email: string) =>
    apiRequest<any>('/auth/password-reset/request', {
      method: 'POST',
      body: JSON.stringify({ email }),
    }),
  confirmPasswordReset: (reset_token: string, new_password: string) =>
    apiRequest<any>('/auth/password-reset/confirm', {
      method: 'POST',
      body: JSON.stringify({ reset_token, new_password }),
    }),
  uploadProfileImage: (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return apiRequest<{ profile_image_url: string }>('/auth/profile/upload-image', {
      method: 'POST',
      body: fd,
    })
  },
  uploadNgoVerificationDoc: (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return apiRequest<{ verification_doc_url: string }>('/auth/ngo-verification-doc', {
      method: 'POST',
      body: fd,
    })
  },
  getProfile: () => apiRequest<any>('/auth/profile'),
  getDemoAccounts: () => apiRequest<any[]>('/auth/demo-accounts'),

  // Organisations & Volunteers
  getOrganisations: () => apiRequest<any[]>('/organisations'),
  updateOrganisation: (orgId: string, payload: any) =>
    apiRequest<any>(`/organisations/${orgId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  getVolunteers: () => apiRequest<any[]>('/volunteers'),

  // Donations
  getDonations: () => apiRequest<any[]>('/donations'),
  createDonation: (payload: any) =>
    apiRequest<any>('/donations', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateDonationStatus: (id: string, payload: any) =>
    apiRequest<any>(`/donations/${id}/status`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  classifyDonationImage: (payload: { filename: string; image_base64?: string; hint?: string }) =>
    apiRequest<any>('/donations/classify-image', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  uploadDonationImage: (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return apiRequest<{ image_url: string }>('/donations/upload-image', {
      method: 'POST',
      body: fd,
    })
  },

  // Relief Requests & WarmthOS
  getRequests: () => apiRequest<any[]>('/requests'),
  createRequest: (payload: any) =>
    apiRequest<any>('/requests', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  verifyRequest: (id: string, action: 'verify' | 'reject' | 'flag', reason?: string) =>
    apiRequest<any>(`/requests/${id}/verify`, {
      method: 'PATCH',
      body: JSON.stringify({ action, reason }),
    }),
  recalculateUrgency: (id: string, payload: any = {}) =>
    apiRequest<any>(`/requests/${id}/calculate-urgency`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Inventory
  getInventory: () => apiRequest<any[]>('/inventory'),
  createInventory: (payload: any) =>
    apiRequest<any>('/inventory', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateInventory: (id: string, payload: any) =>
    apiRequest<any>(`/inventory/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  getShortages: () => apiRequest<any>('/inventory/shortages'),
  getSurplus: () => apiRequest<any>('/inventory/surplus'),
  getExpiring: (notify = false) => apiRequest<any>(`/inventory/expiring?notify=${notify}`),

  // Matching
  runMatching: (payload: any = {}) =>
    apiRequest<any[]>('/matching/recommend', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getRecommendations: () => apiRequest<any[]>('/matching/recommendations'),
  approveAllocation: (id: string, payload: any = {}) =>
    apiRequest<any>(`/matching/${id}/approve`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  rejectAllocation: (id: string, reason?: string) =>
    apiRequest<any>(`/matching/${id}/reject`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),

  // Transfers
  getTransfers: () => apiRequest<any[]>('/transfers'),
  getRecommendedTransfers: () => apiRequest<any>('/transfers/recommended'),
  createTransfer: (payload: any) =>
    apiRequest<any>('/transfers', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  approveTransfer: (id: string) =>
    apiRequest<any>(`/transfers/${id}/approve`, { method: 'PATCH' }),
  dispatchTransfer: (id: string) =>
    apiRequest<any>(`/transfers/${id}/dispatch`, { method: 'PATCH' }),
  receiveTransfer: (id: string) =>
    apiRequest<any>(`/transfers/${id}/receive`, { method: 'PATCH' }),

  // Deliveries & QR
  getDeliveries: () => apiRequest<any[]>('/deliveries'),
  updateDeliveryStatus: (id: string, payload: any) =>
    apiRequest<any>(`/deliveries/${id}/status`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  uploadDeliveryEvidence: (id: string, file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return apiRequest<any>(`/deliveries/${id}/upload-evidence`, {
      method: 'POST',
      body: fd,
    })
  },
  generateQR: (id: string, step_type: 'pickup' | 'dispatch' | 'delivery' = 'delivery') =>
    apiRequest<any>(`/deliveries/${id}/generate-qr`, {
      method: 'POST',
      body: JSON.stringify({ step_type }),
    }),
  verifyQR: (payload: { qr_payload: string; evidence_url?: string; notes?: string }) =>
    apiRequest<any>('/deliveries/verify-qr', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Intelligence, Weather, Analytics, Notifications
  getWeather: () => apiRequest<any>('/weather'),
  getRiskAreas: () => apiRequest<any>('/intelligence/risk-areas'),
  askAssistant: (question: string) =>
    apiRequest<any>('/ai/assistant', {
      method: 'POST',
      body: JSON.stringify({ question }),
    }),
  getAnalyticsOverview: () => apiRequest<any>('/analytics/overview'),
  getNotifications: () => apiRequest<any[]>('/notifications'),
  markNotificationRead: (id: string) =>
    apiRequest<any>(`/notifications/${id}/read`, { method: 'PATCH' }),
  getEmergencyMode: () => apiRequest<any>('/intelligence/emergency-mode'),
  toggleEmergencyMode: (enabled: boolean, reason?: string) =>
    apiRequest<any>('/intelligence/emergency-mode', {
      method: 'POST',
      body: JSON.stringify({ enabled, reason }),
    }),

  // Admin & Complaints
  getAdminUsers: () => apiRequest<any[]>('/admin/users'),
  toggleUserActive: (id: string) =>
    apiRequest<any>(`/admin/users/${id}/toggle-active`, { method: 'PATCH' }),
  verifyUserAccount: (id: string) =>
    apiRequest<any>(`/admin/users/${id}/verify`, { method: 'PATCH' }),
  runScheduledChecks: () =>
    apiRequest<any>('/intelligence/run-scheduled-checks', { method: 'POST' }),
  getAuditLogs: () => apiRequest<any[]>('/admin/audit-logs'),
  getComplaints: () => apiRequest<any[]>('/complaints'),
  createComplaint: (payload: any) =>
    apiRequest<any>('/complaints', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateComplaint: (id: string, payload: any) =>
    apiRequest<any>(`/complaints/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  resetDemo: () => apiRequest<any>('/admin/reset-demo', { method: 'POST' }),
}
