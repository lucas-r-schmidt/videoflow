import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import axios from 'axios'
import { Lock, Sparkles, ArrowRight, ShieldCheck, Mail, UserPlus } from 'lucide-react'
import { useAuth } from '../App'

const BOX = {
  err: {
    background: 'rgba(239, 68, 68, 0.14)',
    border: '1px solid rgba(239, 68, 68, 0.35)',
    color: '#f87171',
  },
  ok: {
    background: 'rgba(34, 197, 94, 0.12)',
    border: '1px solid rgba(34, 197, 94, 0.35)',
    color: '#4ade80',
  },
}

export default function Login() {
  const { user, saveTokens } = useAuth()
  const nav = useNavigate()
  const [params] = useSearchParams()
  const [loading, setLoading] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')
  const [okMsg, setOkMsg] = useState('')
  const [pin, setPin] = useState('')
  const [authTab, setAuthTab] = useState('pin') // 'pin' | 'login' | 'register' | 'google'

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [adminPin, setAdminPin] = useState('')

  useEffect(() => { if (user) nav('/') }, [user])

  useEffect(() => {
    if (params.get('pending')) setOkMsg('Cadastro recebido! Aguarde a aprovação do administrador para acessar.')
    if (params.get('blocked')) setErrorMsg('Conta bloqueada. Fale com o administrador.')
  }, [])

  function switchTab(tab) {
    setAuthTab(tab)
    setErrorMsg('')
    setOkMsg('')
  }

  function errText(err) {
    const detail = err.response?.data?.detail
    if (Array.isArray(detail)) return detail.map(d => d.msg).join(' ')
    if (detail) return detail
    if (err.response?.status >= 500) {
      return 'Backend local indisponível (porta 8000). Inicie o Docker Desktop e execute start-backend.bat.'
    }
    return err.message || 'Erro ao conectar ao servidor.'
  }

  async function finishLogin(data) {
    const loadedUser = await saveTokens(data.access_token, data.refresh_token)
    if (loadedUser) nav('/')
    else setErrorMsg('Falha ao validar sessão.')
  }

  async function handlePinLogin() {
    const trimmed = (pin || '').trim()
    if (!trimmed) {
      setErrorMsg('Por favor, informe o PIN de acesso.')
      return
    }
    setLoading(true); setErrorMsg('')
    try {
      const { data } = await axios.post('/auth/dev-login', { pin: trimmed })
      await finishLogin(data)
    } catch (err) {
      setErrorMsg(errText(err))
    } finally {
      setLoading(false)
    }
  }

  async function handleEmailLogin(e) {
    e?.preventDefault()
    if (!email.trim() || !password) {
      setErrorMsg('Informe e-mail e senha.')
      return
    }
    setLoading(true); setErrorMsg(''); setOkMsg('')
    try {
      const { data } = await axios.post('/auth/login', { email: email.trim(), password })
      await finishLogin(data)
    } catch (err) {
      setErrorMsg(errText(err))
    } finally {
      setLoading(false)
    }
  }

  async function handleRegister(e) {
    e?.preventDefault()
    if (!name.trim() || !email.trim() || !password) {
      setErrorMsg('Preencha nome, e-mail e senha.')
      return
    }
    setLoading(true); setErrorMsg(''); setOkMsg('')
    try {
      const { data } = await axios.post('/auth/register', {
        name: name.trim(),
        email: email.trim(),
        password,
        pin: adminPin.trim() || null,
      })
      setOkMsg(data.message || 'Cadastro enviado!')
      setPassword('')
      if (data.status === 'active') setAuthTab('login')
    } catch (err) {
      setErrorMsg(errText(err))
    } finally {
      setLoading(false)
    }
  }

  const msgStyle = (kind) => ({
    ...BOX[kind],
    padding: '10px 12px',
    borderRadius: 10,
    fontSize: '.8rem',
    marginBottom: 14,
    textAlign: 'left',
  })

  const inputStyle = { padding: '12px' }

  return (
    <div className="page" style={{ justifyContent: 'center', padding: '24px' }}>
      <div className="card" style={{
        width: '100%',
        maxWidth: 430,
        padding: '32px 30px',
        textAlign: 'center',
        border: '1px solid rgba(124, 58, 237, 0.3)',
        boxShadow: '0 24px 60px rgba(0, 0, 0, 0.65), 0 0 40px rgba(124, 58, 237, 0.14)'
      }}>
        <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6, marginBottom: 14 }} className="nav-badge">
          <span className="nav-badge-dot" />
          VideoFlow Studio 2.0
        </div>

        <h1 style={{
          fontSize: '1.75rem',
          fontWeight: 800,
          letterSpacing: '-0.03em',
          marginBottom: 8,
          background: 'linear-gradient(135deg, #ffffff 30%, #a78bfa 100%)',
          WebkitBackgroundClip: 'text',
          WebkitTextFillColor: 'transparent'
        }}>
          Cortes Virais 9:16 com IA
        </h1>
        <p style={{ color: 'var(--text-muted)', fontSize: '.86rem', marginBottom: 22, lineHeight: 1.55 }}>
          Entre com sua conta. Novos cadastros precisam da aprovação do administrador.
        </p>

        <div className="tabs" style={{ marginBottom: 18, flexWrap: 'wrap' }}>
          <button type="button" className={`tab ${authTab === 'pin' ? 'active' : ''}`} onClick={() => switchTab('pin')}>
            <Lock size={14} /> PIN
          </button>
          <button type="button" className={`tab ${authTab === 'login' ? 'active' : ''}`} onClick={() => switchTab('login')}>
            <Mail size={14} /> E-mail
          </button>
          <button type="button" className={`tab ${authTab === 'register' ? 'active' : ''}`} onClick={() => switchTab('register')}>
            <UserPlus size={14} /> Criar conta
          </button>
          <button type="button" className={`tab ${authTab === 'google' ? 'active' : ''}`} onClick={() => switchTab('google')}>
            <ShieldCheck size={14} /> Google
          </button>
        </div>

        {errorMsg && <div style={msgStyle('err')} role="alert">⚠️ {errorMsg}</div>}
        {okMsg && <div style={msgStyle('ok')} aria-live="polite">✅ {okMsg}</div>}

        {authTab === 'login' && (
          <form onSubmit={handleEmailLogin} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <input
              type="email" placeholder="E-mail" value={email}
              onChange={e => setEmail(e.target.value)}
              className="input" style={inputStyle} autoComplete="email" autoFocus
            />
            <input
              type="password" placeholder="Senha" value={password}
              onChange={e => setPassword(e.target.value)}
              className="input" style={inputStyle} autoComplete="current-password"
            />
            <button type="submit" disabled={loading || !email.trim() || !password} className="btn btn-cta">
              <Sparkles size={16} />
              {loading ? 'Entrando…' : 'Entrar'}
              <ArrowRight size={16} />
            </button>
          </form>
        )}

        {authTab === 'register' && (
          <form onSubmit={handleRegister} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <input
              type="text" placeholder="Seu nome" value={name}
              onChange={e => setName(e.target.value)}
              className="input" style={inputStyle} autoComplete="name" autoFocus
            />
            <input
              type="email" placeholder="E-mail" value={email}
              onChange={e => setEmail(e.target.value)}
              className="input" style={inputStyle} autoComplete="email"
            />
            <input
              type="password" placeholder="Senha (mín. 6 caracteres)" value={password}
              onChange={e => setPassword(e.target.value)}
              className="input" style={inputStyle} autoComplete="new-password"
            />
            <input
              type="password" placeholder="PIN (apenas para o e-mail do administrador)" value={adminPin}
              onChange={e => setAdminPin(e.target.value)}
              className="input" style={{ ...inputStyle, fontSize: '.8rem' }} autoComplete="off"
            />
            <button type="submit" disabled={loading} className="btn btn-cta">
              <UserPlus size={16} />
              {loading ? 'Enviando…' : 'Solicitar acesso'}
            </button>
          </form>
        )}

        {authTab === 'pin' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <input
              type="password"
              placeholder="Digite o PIN de acesso"
              value={pin}
              onChange={e => setPin(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && handlePinLogin()}
              className="input"
              style={{ textAlign: 'center', letterSpacing: 5, fontWeight: 800, fontSize: '1.1rem', padding: '13px' }}
              autoFocus
            />
            <button type="button" onClick={handlePinLogin} disabled={loading || !pin.trim()} className="btn btn-cta">
              <Sparkles size={16} />
              {loading ? 'Desbloqueando Studio…' : 'Desbloquear Studio'}
              <ArrowRight size={16} />
            </button>
          </div>
        )}

        {authTab === 'google' && (
          <div>
            <a href="/auth/google/login" style={{ display: 'block', textDecoration: 'none' }}>
              <button type="button" className="btn btn-google" style={{ width: '100%', padding: '13px' }}>
                <svg width="18" height="18" viewBox="0 0 48 48">
                  <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/>
                  <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/>
                  <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/>
                  <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/>
                </svg>
                Continuar com Google OAuth
              </button>
            </a>
          </div>
        )}
      </div>
    </div>
  )
}
