import { useState } from 'react'
import { useAuth } from '../../auth/useAuth'

export function LoginPanel() {
  const { signInWithEmail, signInWithGoogle } = useAuth()
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  async function handleEmail(e: React.FormEvent) {
    e.preventDefault()
    if (!email.trim()) return
    setLoading(true)
    setError(null)
    try {
      await signInWithEmail(email.trim())
      setSent(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sign in failed')
    } finally {
      setLoading(false)
    }
  }

  async function handleGoogle() {
    setError(null)
    try {
      await signInWithGoogle()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Sign in failed')
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center" style={{ background: '#0d1211' }}>
      <div className="w-full max-w-sm p-8 rounded-xl" style={{ background: '#131e1c', border: '1px solid #2a3d39' }}>
        <h1 className="text-2xl font-semibold mb-1" style={{ color: '#f1ece2' }}>Sign in to Lexoroute</h1>
        <p className="text-sm mb-6" style={{ color: '#7a9e98' }}>
          Login to generate etymology stories and save your traces.
        </p>

        {sent ? (
          <div className="text-sm p-4 rounded-lg" style={{ background: '#1e3530', color: '#3baf95' }}>
            Check your email for a magic link. You can close this tab.
          </div>
        ) : (
          <>
            <button
              onClick={handleGoogle}
              className="w-full flex items-center justify-center gap-3 py-2.5 px-4 rounded-lg mb-4 font-medium text-sm transition-opacity hover:opacity-80"
              style={{ background: '#f1ece2', color: '#0d1211' }}
            >
              <svg width="18" height="18" viewBox="0 0 24 24">
                <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
                <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
                <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l3.66-2.84z"/>
                <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
              </svg>
              Continue with Google
            </button>

            <div className="flex items-center gap-3 mb-4">
              <div className="flex-1 h-px" style={{ background: '#2a3d39' }} />
              <span className="text-xs" style={{ color: '#4a6e69' }}>or</span>
              <div className="flex-1 h-px" style={{ background: '#2a3d39' }} />
            </div>

            <form onSubmit={handleEmail} className="space-y-3">
              <input
                type="email"
                placeholder="your@email.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                className="w-full px-4 py-2.5 rounded-lg text-sm outline-none"
                style={{
                  background: '#0d1211',
                  border: '1px solid #2a3d39',
                  color: '#f1ece2',
                }}
              />
              <button
                type="submit"
                disabled={loading || !email.trim()}
                className="w-full py-2.5 rounded-lg font-medium text-sm transition-opacity hover:opacity-80 disabled:opacity-50"
                style={{ background: '#3baf95', color: '#0d1211' }}
              >
                {loading ? 'Sending…' : 'Send magic link'}
              </button>
            </form>
          </>
        )}

        {error && (
          <p className="mt-4 text-sm" style={{ color: '#e05050' }}>{error}</p>
        )}
      </div>
    </div>
  )
}
