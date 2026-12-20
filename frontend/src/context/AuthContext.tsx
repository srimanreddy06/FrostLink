import React, { createContext, useContext, useEffect, useState } from 'react'
import { api } from '@/services/api'
import type { AuthResponse, UserProfile } from '@/types'

interface AuthContextValue {
  user: UserProfile | null
  token: string | null
  loading: boolean
  login: (email: string, password: string) => Promise<UserProfile>
  register: (payload: any) => Promise<UserProfile>
  logout: () => void
  refreshProfile: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined)

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(null)
  const [token, setToken] = useState<string | null>(() => localStorage.getItem('frostlink_token'))
  const [loading, setLoading] = useState<boolean>(true)

  const refreshProfile = async () => {
    const stored = localStorage.getItem('frostlink_token')
    if (!stored) {
      setUser(null)
      setLoading(false)
      return
    }
    try {
      const profile = await api.getProfile()
      setUser(profile)
      setToken(stored)
    } catch {
      localStorage.removeItem('frostlink_token')
      setUser(null)
      setToken(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refreshProfile()
  }, [])

  const login = async (email: string, password: string) => {
    const res: AuthResponse = await api.login(email, password)
    localStorage.setItem('frostlink_token', res.access_token)
    if (res.refresh_token) {
      localStorage.setItem('frostlink_refresh_token', res.refresh_token)
    }
    setToken(res.access_token)
    setUser(res.user)
    return res.user
  }

  const register = async (payload: any) => {
    const res: AuthResponse = await api.register(payload)
    localStorage.setItem('frostlink_token', res.access_token)
    if (res.refresh_token) {
      localStorage.setItem('frostlink_refresh_token', res.refresh_token)
    }
    setToken(res.access_token)
    setUser(res.user)
    return res.user
  }

  const logout = () => {
    const rt = localStorage.getItem('frostlink_refresh_token')
    if (rt) {
      api.logoutSession(rt).catch(() => {})
    }
    localStorage.removeItem('frostlink_token')
    localStorage.removeItem('frostlink_refresh_token')
    setToken(null)
    setUser(null)
  }

  return (
    <AuthContext.Provider value={{ user, token, loading, login, register, logout, refreshProfile }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
