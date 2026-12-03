import { create } from 'zustand'
import i18n from '@/i18n/i18n'
import { apiFetch } from '@/lib/api'

export interface AuthUser {
  id: number
  role: 'PUBLIC' | 'WORKER' | 'ADMIN_OFFICER'
  full_name: string
  phone?: string
  email?: string
  worker_code?: string
  preferred_lang: 'ta' | 'en'
  department_id?: number
  ward_id?: number
  plagiarism_strikes?: number
  focus_priority_score?: number
  last_plagiarism_at?: string | null
  plagiarism_note?: string | null
  is_synthetic?: boolean
}

interface AuthState {
  user: AuthUser | null
  lang: 'ta' | 'en'
  loading: boolean
  setAuth: (user: AuthUser, token?: string) => void
  setLang: (lang: 'ta' | 'en') => void
  fetchMe: () => Promise<void>
  logout: () => Promise<void>
}

export const useAuthStore = create<AuthState>((set, get) => ({
  user: null,
  lang: (localStorage.getItem('mv_lang') as 'ta' | 'en') || 'ta',
  loading: true,
  setAuth: (user, token) => {
    if (token) localStorage.setItem('mv_access_token', token)
    set({ user, loading: false })
  },
  setLang: (lang) => {
    localStorage.setItem('mv_lang', lang)
    i18n.changeLanguage(lang)
    set({ lang })
    if (get().user) {
      apiFetch('/api/auth/language', {
        method: 'PATCH',
        body: JSON.stringify({ preferred_lang: lang }),
      }).catch(() => {})
    }
  },
  fetchMe: async () => {
    try {
      const res = await apiFetch<{ authenticated: boolean; user: AuthUser | null }>('/api/auth/session')
      set({ user: res.user, loading: false })
    } catch {
      set({ user: null, loading: false })
    }
  },
  logout: async () => {
    try {
      await apiFetch('/api/auth/logout', { method: 'POST' })
    } catch {
      // ignore
    }
    localStorage.removeItem('mv_access_token')
    set({ user: null })
  },
}))
