import { Link } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'

export default function ProfilePage() {
  const { user, loading } = useAuth()

  if (loading || !user) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-8 text-center text-sm text-slate-500">
        Loading account profile...
      </div>
    )
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Account Profile</h1>
        <p className="text-sm text-slate-500 mt-1">
          Identity metadata returned by <code className="bg-slate-100 px-1.5 py-0.5 rounded text-slate-700">GET /api/v1/auth/me</code>.
        </p>
      </div>

      <div className="bg-white border border-slate-200 rounded-xl p-6 space-y-5">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-xl bg-slate-900 flex items-center justify-center text-white text-lg font-bold">
            {user.username[0]?.toUpperCase()}
          </div>
          <div>
            <div className="text-lg font-semibold text-slate-900">{user.username}</div>
            <div className="text-sm text-slate-500">{user.email}</div>
          </div>
        </div>

        <dl className="grid grid-cols-1 sm:grid-cols-3 gap-4 border-t border-slate-100 pt-4 text-sm">
          <div>
            <dt className="text-xs font-medium text-slate-500">User ID</dt>
            <dd className="font-mono text-slate-900 mt-0.5">#{user.id}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-slate-500">Role</dt>
            <dd className="mt-0.5">
              <span className="inline-block px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-800 uppercase">
                {user.role}
              </span>
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium text-slate-500">Account Status</dt>
            <dd className="mt-0.5">
              <span
                className={`inline-block px-2.5 py-0.5 rounded-full text-xs font-medium ${
                  user.is_active
                    ? 'bg-emerald-50 text-emerald-700'
                    : 'bg-red-50 text-red-700'
                }`}
              >
                {user.is_active ? 'Active' : 'Disabled'}
              </span>
            </dd>
          </div>
        </dl>
      </div>

      <div className="bg-slate-50 border border-slate-200 rounded-xl p-5 space-y-2 text-sm text-slate-700">
        <div className="font-semibold text-slate-900">Unsupported Account Management Actions</div>
        <p className="text-xs text-slate-600 leading-relaxed">
          Self-service password updates and user directory listing endpoints are not exposed by the current Sydrel Server API (<code className="bg-white px-1 rounded">sydrel.server</code>). To manage programmatic access tokens, open{' '}
          <Link to="/api-keys" className="text-blue-600 underline font-medium">
            API Keys
          </Link>
          .
        </p>
      </div>
    </div>
  )
}
