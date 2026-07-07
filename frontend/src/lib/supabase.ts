import { createClient } from '@supabase/supabase-js'

const supabaseUrl = import.meta.env.VITE_SUPABASE_URL as string
const supabasePublicKey = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY as string

if (!supabaseUrl || !supabasePublicKey) {
  console.warn('Supabase env vars not set — auth features unavailable.')
}

export const supabaseConfigured = !!(supabaseUrl && supabasePublicKey)

// Used for auth only — not for direct DB access.
// Placeholder values prevent createClient from throwing when auth is unconfigured.
// All auth calls are gated on supabaseConfigured so no real requests are made.
export const supabase = createClient(
  supabaseUrl || 'https://placeholder.supabase.co',
  supabasePublicKey || 'placeholder-key',
)
