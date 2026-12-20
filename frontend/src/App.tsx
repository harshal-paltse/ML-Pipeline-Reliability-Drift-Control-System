import { Navigate, NavLink, Route, Routes, useNavigate } from 'react-router-dom'
import sydrelLogo from './assets/sydrel-logo.png'
import { AuthProvider, useAuth } from './hooks/useAuth'
import AnalyticsPage from './pages/AnalyticsPage'
import ApiKeysPage from './pages/ApiKeysPage'
import BatchPredictPage from './pages/BatchPredictPage'
import DashboardPage from './pages/DashboardPage'
import LoginPage from './pages/LoginPage'
import ModelComparePage from './pages/ModelComparePage'
import ModelUploadPage from './pages/ModelUploadPage'
import PipelineAnalysisPage from './pages/PipelineAnalysisPage'
import PredictionPage from './pages/PredictionPage'
import ProfilePage from './pages/ProfilePage'

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, loading } = useAuth()
  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center text-sm text-slate-500">
        Verifying session...
      </div>
    )
  }
  if (!isAuthenticated) {
    return <Navigate to="/login" replace />
  }
  return <>{children}</>
}

const NAV_LINKS = [
  { to: '/dashboard', label: 'Dashboard' },
  { to: '/models', label: 'Models & Reference' },
  { to: '/ingest', label: 'Telemetry Ingest' },
  { to: '/diagnosis', label: 'Diagnosis & Gate' },
  { to: '/api-keys', label: 'API Keys' },
]

function Layout({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  const handleLogout = () => {
    logout()
    navigate('/login')
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col">
      <nav className="sticky top-0 z-50 bg-white border-b border-slate-200 px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
        <div className="flex items-center gap-6 overflow-x-auto">
          <NavLink to="/dashboard" className="flex items-center gap-2.5 shrink-0">
            <img
              src={sydrelLogo}
              alt="Sydrel"
              className="h-8 w-auto object-contain"
            />
            <span className="font-bold text-slate-900 tracking-tight hidden sm:inline">
              Sydrel
            </span>
          </NavLink>

          <div className="flex items-center gap-1">
            {NAV_LINKS.map((link) => (
              <NavLink
                key={link.to}
                to={link.to}
                className={({ isActive }) =>
                  `px-3 py-1.5 rounded-lg text-sm font-medium whitespace-nowrap transition-colors ${
                    isActive
                      ? 'bg-slate-900 text-white'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                  }`
                }
              >
                {link.label}
              </NavLink>
            ))}
          </div>
        </div>

        <div className="flex items-center gap-3 shrink-0">
          {user && (
            <NavLink
              to="/profile"
              className={({ isActive }) =>
                `flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-sm transition-colors ${
                  isActive ? 'bg-slate-100 text-slate-900' : 'text-slate-600 hover:bg-slate-100'
                }`
              }
            >
              <span className="w-7 h-7 rounded-full bg-slate-900 text-white flex items-center justify-center text-xs font-bold">
                {user.username[0]?.toUpperCase()}
              </span>
              <span className="hidden md:inline font-medium text-slate-800">{user.username}</span>
              <span className="hidden lg:inline text-[11px] uppercase px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 font-medium">
                {user.role}
              </span>
            </NavLink>
          )}
          <button
            type="button"
            onClick={handleLogout}
            className="px-3 py-1.5 text-sm font-medium text-slate-600 border border-slate-200 rounded-lg hover:bg-slate-100"
          >
            Sign Out
          </button>
        </div>
      </nav>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6 sm:py-8">
        {children}
      </main>
    </div>
  )
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/" element={<Navigate to="/dashboard" replace />} />

      <Route
        path="/dashboard"
        element={
          <ProtectedRoute>
            <Layout>
              <DashboardPage />
            </Layout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/models"
        element={
          <ProtectedRoute>
            <Layout>
              <ModelUploadPage />
            </Layout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/ingest"
        element={
          <ProtectedRoute>
            <Layout>
              <BatchPredictPage />
            </Layout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/batch"
        element={
          <ProtectedRoute>
            <Layout>
              <BatchPredictPage />
            </Layout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/diagnosis"
        element={
          <ProtectedRoute>
            <Layout>
              <PipelineAnalysisPage />
            </Layout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/pipeline"
        element={
          <ProtectedRoute>
            <Layout>
              <PipelineAnalysisPage />
            </Layout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/api-keys"
        element={
          <ProtectedRoute>
            <Layout>
              <ApiKeysPage />
            </Layout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/profile"
        element={
          <ProtectedRoute>
            <Layout>
              <ProfilePage />
            </Layout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/predict"
        element={
          <ProtectedRoute>
            <Layout>
              <PredictionPage />
            </Layout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/analytics"
        element={
          <ProtectedRoute>
            <Layout>
              <AnalyticsPage />
            </Layout>
          </ProtectedRoute>
        }
      />
      <Route
        path="/compare"
        element={
          <ProtectedRoute>
            <Layout>
              <ModelComparePage />
            </Layout>
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <AppRoutes />
    </AuthProvider>
  )
}
