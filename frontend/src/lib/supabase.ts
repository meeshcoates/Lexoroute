import { createClient } from '@supabase/supabase-js'

const supabaseUrl = import.meta.env.VITE_SUPABASE_URL as string
const supabasePublicKey = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY as string

if (!supabaseUrl || !supabasePublicKey) {
  console.warn('Supabase env vars not set — auth features unavailable.')
}

// Used for auth only — not for direct DB access.
export const supabase = createClient(supabaseUrl ?? '', supabasePublicKey ?? '')
