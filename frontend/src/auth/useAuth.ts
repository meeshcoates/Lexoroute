import { useEffect } from 'react'
import type { Session, User } from '@supabase/supabase-js'
import { create } from 'zustand'
import { supabase, supabaseConfigured } from '../lib/supabase'

interface AuthState {
  user: User | null
  session: Session | null
  loading: boolean
  // BYO key: in-memory (React state via Zustand), never persisted to localStorage.
  // sessionStorage opt-in is in UserPage only.
  byo_key: string | null
  setByoKey: (key: string | null) => void
  signInWithEmail: (email: string) => Promise<void>
  signInWithGoogle: () => Promise<void>
  signOut: () => Promise<void>
  _setSession: (session: Session | null) => void
}

export const useAuth = create<AuthState>((set) => ({
  user: null,
  session: null,
  loading: supabaseConfigured,
  byo_key: null,

  setByoKey: (key) => set({ byo_key: key }),

  signInWithEmail: async (email) => {
    const { error } = await supabase.auth.signInWithOtp({
      email,
      options: {
        emailRedirectTo: window.location.origin,
      },
    })
    if (error) throw error
  },

  signInWithGoogle: async () => {
    const { error } = await supabase.auth.signInWithOAuth({
      provider: 'google',
      options: {
        redirectTo: window.location.origin,
      },
    })
    if (error) throw error
  },

  signOut: async () => {
    await supabase.auth.signOut()
    set({ user: null, session: null, byo_key: null })
  },

  _setSession: (session) =>
    set({ session, user: session?.user ?? null, loading: false }),
}))

// Subscribe to Supabase auth events — call once at app root.
export function useAuthInit() {
  const _setSession = useAuth((s) => s._setSession)

  useEffect(() => {
    if (!supabaseConfigured) return

    supabase.auth.getSession().then(({ data }) => _setSession(data.session))

    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      _setSession(session)
    })

    return () => subscription.unsubscribe()
  }, [_setSession])
}

export function useAccessToken(): string | null {
  return useAuth((s) => s.session?.access_token ?? null)
}
