import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import sydrelLogo from '../assets/sydrel-logo.png'
import { bootstrapAdmin, extractApiError, loginUser, registerUser } from '../hooks/useApi'
import { useAuth } from '../hooks/useAuth'

type AuthMode = 'login' | 'register' | 'bootstrap'

export default function LoginPage() {
  const [mode, setMode] = useState<AuthMode>('login')
  const [form, setForm] = useState({
    username: '',
    email: '',
    password: '',
    bootstrapToken: '',
  })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { login } = useAuth()
  const navigate = useNavigate()

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm(f => ({ ...f, [e.target.name]: e.target.value }))

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    try {
      let res
      if (mode === 'login') {
        res = await loginUser({ username: form.username, password: form.password })
      } else if (mode === 'register') {
        res = await registerUser({
          username: form.username,
          email: form.email,
          password: form.password,
        })
      } else {
        res = await bootstrapAdmin(
          { username: form.username, email: form.email, password: form.password },
          form.bootstrapToken,
        )
      }
      login(res.access_token, {
        id: res.user_id,
        username: res.username,
        role: res.role,
        email: form.email,
        is_active: true,
      })
      navigate('/dashboard')
    } catch (err) {
      setError(extractApiError(err, 'Authentication failed.'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-surface flex items-center justify-center px-4 py-8">
      <div className="w-full max-w-md">
        <div className="text-center mb-6">
          <img
            src={sydrelLogo}
            alt="Sydrel"
            className="h-14 mx-auto mb-3 object-contain"
          />
          <p className="text-subtext text-sm">The Reliability Layer for AI</p>
        </div>

        <div className="card p-8">
          <div className="flex bg-surface rounded-lg p-1 mb-6 gap-1">
            {(
              [
                { id: 'login', label: 'Sign In' },
                { id: 'register', label: 'Register' },
                { id: 'bootstrap', label: 'Admin Setup' },
              ] as const
            ).map(tab => (
              <button
                key={tab.id}
                type="button"
                onClick={() => {
                  setMode(tab.id)
                  setError(null)
                }}
                className={`flex-1 py-2 text-xs font-medium rounded-md transition-all ${
                  mode === tab.id ? 'bg-white text-text shadow-sm' : 'text-subtext hover:text-text'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <div>
              <label
                htmlFor="auth-username"
                className="block text-xs font-semibold text-subtext uppercase tracking-wider mb-1.5"
              >
                Username
              </label>
              <input
                id="auth-username"
                name="username"
                value={form.username}
                onChange={handleChange}
                required
                minLength={3}
                placeholder="Enter username"
                className="w-full border border-border rounded-lg px-3 py-2.5 text-sm text-text bg-white"
              />
            </div>

            {mode !== 'login' && (
              <div>
                <label
                  htmlFor="auth-email"
                  className="block text-xs font-semibold text-subtext uppercase tracking-wider mb-1.5"
                >
                  Email
                </label>
                <input
                  id="auth-email"
                  name="email"
                  type="email"
                  value={form.email}
                  onChange={handleChange}
                  required
                  placeholder="you@example.com"
                  className="w-full border border-border rounded-lg px-3 py-2.5 text-sm text-text bg-white"
                />
              </div>
            )}

            <div>
              <label
                htmlFor="auth-password"
                className="block text-xs font-semibold text-subtext uppercase tracking-wider mb-1.5"
              >
                Password
              </label>
              <input
                id="auth-password"
                name="password"
                type="password"
                value={form.password}
                onChange={handleChange}
                required
                minLength={mode === 'bootstrap' ? 12 : mode === 'register' ? 8 : 1}
                placeholder={
                  mode === 'bootstrap'
                    ? 'Minimum 12 characters'
                    : mode === 'register'
                      ? 'Minimum 8 characters'
                      : 'Enter password'
                }
                className="w-full border border-border rounded-lg px-3 py-2.5 text-sm text-text bg-white"
              />
            </div>

            {mode === 'bootstrap' && (
              <div>
                <label
                  htmlFor="auth-bootstrap-token"
                  className="block text-xs font-semibold text-subtext uppercase tracking-wider mb-1.5"
                >
                  Bootstrap Token (X-Bootstrap-Token)
                </label>
                <input
                  id="auth-bootstrap-token"
                  name="bootstrapToken"
                  type="password"
                  value={form.bootstrapToken}
                  onChange={handleChange}
                  required
                  placeholder="SYDREL_ADMIN_BOOTSTRAP_TOKEN"
                  className="w-full border border-border rounded-lg px-3 py-2.5 text-sm text-text bg-white"
                />
                <p className="text-xs text-subtext mt-1">
                  One-time initial admin setup; public registration always creates analyst accounts.
                </p>
              </div>
            )}

            {error && (
              <div
                role="alert"
                className="bg-red-50 border border-red-200 text-danger text-sm rounded-lg px-3 py-2.5"
              >
                {error}
              </div>
            )}

            <button type="submit" disabled={loading} className="btn-primary py-2.5 text-sm mt-1">
              {loading
                ? 'Please wait...'
                : mode === 'login'
                  ? 'Sign In'
                  : mode === 'register'
                    ? 'Create Analyst Account'
                    : 'Bootstrap Admin'}
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
