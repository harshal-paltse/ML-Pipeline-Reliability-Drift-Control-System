import { createContext, useContext, useState, useEffect, ReactNode } from 'react'
import type { User, AuthState } from '../types'
import { getMe } from './useApi'

interface AuthContextType extends AuthState {
  login: (token: string, user: User) => void
  logout: () => void
}

const AuthContext = createContext<AuthContextType>({
  user: null,
  token: null,
  isAuthenticated: false,
  loading: false,
  login: () => {},
  logout: () => {},
})

export function AuthProvider({ children }: { children: ReactNode }) {
  const initialToken = localStorage.getItem('sydrel_token') || localStorage.getItem('ml_token')
  const [state, setState] = useState<AuthState>({
    user: null,
    token: initialToken,
    isAuthenticated: false,
    loading: Boolean(initialToken),
  })

  useEffect(() => {
    const token = localStorage.getItem('sydrel_token') || localStorage.getItem('ml_token')
    if (!token) {
      setState({ user: null, token: null, isAuthenticated: false, loading: false })
      return
    }
    let cancelled = false
    getMe()
      .then(user => {
        if (!cancelled) {
          setState({ user, token, isAuthenticated: true, loading: false })
        }
      })
      .catch(() => {
        localStorage.removeItem('sydrel_token')
        localStorage.removeItem('ml_token')
        if (!cancelled) {
          setState({ user: null, token: null, isAuthenticated: false, loading: false })
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  const login = (token: string, user: User) => {
    localStorage.setItem('sydrel_token', token)
    localStorage.removeItem('ml_token')
    setState({ user, token, isAuthenticated: true, loading: false })
  }

  const logout = () => {
    localStorage.removeItem('sydrel_token')
    localStorage.removeItem('ml_token')
    setState({ user: null, token: null, isAuthenticated: false, loading: false })
  }

  return (
    <AuthContext.Provider value={{ ...state, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)
