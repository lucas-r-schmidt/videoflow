import { createContext, useContext, useState, useEffect } from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import axios from 'axios'
import './index.css'

import Login        from './pages/Login'
import Dashboard    from './pages/Dashboard'
import Settings     from './pages/Settings'
import Users        from './pages/Users'
import AuthCallback from './pages/AuthCallback'
import Nav          from './components/Nav'

// ── Auth Context ──────────────────────────────────────────────
const AuthCtx = createContext(null)
export const useAuth = () => useContext(AuthCtx)

export const api = axios.create({ baseURL: '/api/v1' })
export const authApi = axios.create()

let refreshPromise = null

function getStoredRefreshToken() {
  return localStorage.getItem('refresh_token') || localStorage.getItem('videoflow_refresh') || null
}

function storeTokens(access, refresh) {
  localStorage.setItem('access_token', access)
  localStorage.setItem('videoflow_token', access)
  if (refresh) {
    localStorage.setItem('refresh_token', refresh)
    localStorage.setItem('videoflow_refresh', refresh)
  }
  api.defaults.headers.common['Authorization'] = 'Bearer ' + access
  authApi.defaults.headers.common['Authorization'] = 'Bearer ' + access
}

function clearTokens() {
  localStorage.removeItem('access_token')
  localStorage.removeItem('refresh_token')
  localStorage.removeItem('videoflow_token')
  localStorage.removeItem('videoflow_refresh')
  delete api.defaults.headers.common['Authorization']
  delete authApi.defaults.headers.common['Authorization']
}

async function refreshAccessToken() {
  if (!refreshPromise) {
    const refreshToken = getStoredRefreshToken()
    refreshPromise = refreshToken
      ? axios.post('/auth/refresh', null, { params: { refresh_token: refreshToken } })
        .then(({ data }) => {
          storeTokens(data.access_token, data.refresh_token)
          return data.access_token
        })
        .finally(() => { refreshPromise = null })
      : Promise.reject(new Error('Refresh token ausente'))
  }
  return refreshPromise
}

function attachRefreshInterceptor(instance) {
  instance.interceptors.response.use(
    response => response,
    async error => {
      const originalRequest = error.config
      if (error.response?.status !== 401 || originalRequest?._retry || originalRequest?.url?.endsWith('/auth/refresh')) {
        throw error
      }

      originalRequest._retry = true
      try {
        const token = await refreshAccessToken()
        originalRequest.headers = originalRequest.headers || {}
        originalRequest.headers.Authorization = 'Bearer ' + token
        return instance(originalRequest)
      } catch (refreshError) {
        clearTokens()
        window.location.assign('/login')
        throw refreshError
      }
    }
  )
}

attachRefreshInterceptor(api)
attachRefreshInterceptor(authApi)

function getStoredToken() {
  return localStorage.getItem('access_token') || localStorage.getItem('videoflow_token') || null
}

function AuthProvider({ children }) {
  const [user, setUser]   = useState(null)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    const token = getStoredToken()
    if (token) {
      localStorage.setItem('access_token', token)
      localStorage.setItem('videoflow_token', token)
      api.defaults.headers.common['Authorization'] = 'Bearer ' + token
      authApi.defaults.headers.common['Authorization'] = 'Bearer ' + token
      fetchMe(token)
    } else {
      setReady(true)
    }
  }, [])

  async function fetchMe(tokenOverride) {
    const token = tokenOverride || getStoredToken()
    if (!token) {
      setUser(null)
      setReady(true)
      return null
    }
    try {
      const { data } = await axios.get('/auth/me', {
        headers: { Authorization: 'Bearer ' + token }
      })
      setUser(data)
      return data
    } catch {
      logout()
      return null
    } finally {
      setReady(true)
    }
  }

  async function saveTokens(access, refresh) {
    localStorage.setItem('access_token', access)
    localStorage.setItem('videoflow_token', access)
    if (refresh) {
      localStorage.setItem('refresh_token', refresh)
      localStorage.setItem('videoflow_refresh', refresh)
    }
    api.defaults.headers.common['Authorization'] = 'Bearer ' + access
    authApi.defaults.headers.common['Authorization'] = 'Bearer ' + access
    return await fetchMe(access)
  }

  function logout() {
    clearTokens()
    setUser(null)
  }

  if (!ready) return (
    <div style={{ display:'flex', flexDirection:'column', gap:12, alignItems:'center', justifyContent:'center', minHeight:'100vh' }}>
      <div className="nav-logo-icon" style={{ width:44, height:44, fontSize:'1.4rem' }}>🎬</div>
      <div style={{ color:'var(--text-muted)', fontSize:'.88rem', fontWeight:600 }}>Iniciando VideoFlow Studio…</div>
    </div>
  )

  return (
    <AuthCtx.Provider value={{ user, ready, saveTokens, logout, fetchMe }}>
      {children}
    </AuthCtx.Provider>
  )
}

function Protected({ children, requireAdmin = false }) {
  const { user, ready } = useAuth()
  if (!ready) return null
  if (!user) return <Navigate to="/login" replace />
  if (requireAdmin && user.role !== 'admin') return <Navigate to="/" replace />
  return children
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login"         element={<Login />} />
          <Route path="/auth/callback" element={<AuthCallback />} />
          <Route path="/" element={
            <Protected>
              <Nav />
              <Dashboard />
            </Protected>
          } />
          <Route path="/settings" element={
            <Protected>
              <Nav />
              <Settings />
            </Protected>
          } />
          <Route path="/users" element={
            <Protected requireAdmin>
              <Nav />
              <Users />
            </Protected>
          } />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}
