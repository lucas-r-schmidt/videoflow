import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Loader2, AlertTriangle } from 'lucide-react'
import { useAuth } from '../App'

export default function AuthCallback() {
  const [params] = useSearchParams()
  const { saveTokens } = useAuth()
  const nav = useNavigate()
  const [error, setError] = useState('')

  useEffect(() => {
    const access = params.get('access_token')
    const refresh = params.get('refresh_token')
    if (access && refresh) {
      saveTokens(access, refresh)
        .then(userData => {
          if (userData) {
            nav('/', { replace: true })
          } else {
            setError('Não foi possível validar sua sessão.')
          }
        })
        .catch(() => setError('Falha ao autenticar sessão.'))
    } else {
      setError('Tokens de autenticação ausentes ou inválidos.')
    }
  }, [])

  return (
    <div className="page" style={{ justifyContent: 'center' }}>
      <div className="card" style={{ maxWidth: 400, width: '100%', textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 12 }}>
        {error ? (
          <>
            <AlertTriangle size={28} color="var(--danger)" />
            <div style={{ fontWeight: 700, fontSize: '.96rem' }}>Falha no login</div>
            <p style={{ color: 'var(--text-muted)', fontSize: '.84rem' }} role="alert">{error}</p>
            <Link to="/login" className="btn btn-primary btn-sm">Voltar para o login</Link>
          </>
        ) : (
          <>
            <Loader2 size={28} className="spin" color="var(--primary-lit)" />
            <div style={{ fontWeight: 700, fontSize: '.96rem' }}>Autenticando…</div>
            <p style={{ color: 'var(--text-muted)', fontSize: '.82rem' }}>Validando credenciais e preparando o Studio.</p>
          </>
        )}
      </div>
    </div>
  )
}
