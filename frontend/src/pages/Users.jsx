import { useEffect, useState } from 'react'
import { Check, X, Ban, Trash2, ShieldCheck, RefreshCw } from 'lucide-react'
import { authApi, useAuth } from '../App'

const STATUS_LABEL = {
  pending: ['Aguardando aprovação', 'badge-warn'],
  active:  ['Ativo', 'badge-success'],
  blocked: ['Bloqueado', 'badge-danger'],
}

function fmt(iso) {
  if (!iso) return '—'
  const d = new Date(iso + (iso.endsWith('Z') ? '' : 'Z'))
  return d.toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })
}

export default function Users() {
  const { user: me } = useAuth()
  const [users, setUsers] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busyId, setBusyId] = useState(null)
  const [confirmDeleteId, setConfirmDeleteId] = useState(null)

  async function load() {
    setLoading(true); setError('')
    try {
      const { data } = await authApi.get('/auth/users')
      setUsers(data)
    } catch (err) {
      setError(err.response?.data?.detail || 'Erro ao carregar usuários.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  async function patch(u, body) {
    setBusyId(u.id); setError('')
    try {
      const { data } = await authApi.patch(`/auth/users/${u.id}`, body)
      setUsers(list => list.map(x => (x.id === u.id ? data : x)))
    } catch (err) {
      setError(err.response?.data?.detail || 'Erro ao atualizar usuário.')
    } finally {
      setBusyId(null)
    }
  }

  async function remove(u) {
    setBusyId(u.id); setError(''); setConfirmDeleteId(null)
    try {
      await authApi.delete(`/auth/users/${u.id}`)
      setUsers(list => list.filter(x => x.id !== u.id))
    } catch (err) {
      setError(err.response?.data?.detail || 'Erro ao remover usuário.')
    } finally {
      setBusyId(null)
    }
  }

  const pending = users.filter(u => u.status === 'pending').length

  const renderActions = (u, isSelf, busy) => {
    if (confirmDeleteId === u.id) {
      return (
        <div style={{ display: 'inline-flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}>
          <span style={{ fontSize: '.74rem', color: '#fca5a5' }}>Remover {u.email}?</span>
          <button type="button" className="btn btn-xs" style={{ background: 'var(--danger)', color: '#fff' }} disabled={busy} onClick={() => remove(u)}>
            Confirmar
          </button>
          <button type="button" className="btn btn-outline btn-xs" disabled={busy} onClick={() => setConfirmDeleteId(null)}>
            Cancelar
          </button>
        </div>
      )
    }
    return (
      <div style={{ display: 'inline-flex', gap: 6, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
        {u.status !== 'active' && (
          <button type="button" className="btn btn-primary btn-xs" disabled={busy} onClick={() => patch(u, { status: 'active' })}>
            <Check size={13} /> Aprovar
          </button>
        )}
        {u.status === 'pending' && !isSelf && (
          <button type="button" className="btn btn-outline btn-xs" disabled={busy} onClick={() => patch(u, { status: 'blocked' })}>
            <X size={13} /> Recusar
          </button>
        )}
        {u.status === 'active' && !isSelf && (
          <button type="button" className="btn btn-outline btn-xs" disabled={busy} onClick={() => patch(u, { status: 'blocked' })}>
            <Ban size={13} /> Bloquear
          </button>
        )}
        {!isSelf && u.status === 'active' && (
          <button type="button" className="btn btn-outline btn-xs" disabled={busy} onClick={() => patch(u, { role: u.role === 'admin' ? 'editor' : 'admin' })}>
            {u.role === 'admin' ? 'Tornar editor' : 'Tornar admin'}
          </button>
        )}
        {!isSelf && (
          <button
            type="button"
            className="btn btn-outline btn-xs"
            disabled={busy}
            onClick={() => setConfirmDeleteId(u.id)}
            aria-label={`Remover usuário ${u.email}`}
            title="Remover usuário"
          >
            <Trash2 size={13} />
          </button>
        )}
      </div>
    )
  }

  return (
    <div className="page" style={{ alignItems: 'stretch' }}>
      <div style={{ width: '100%', maxWidth: 980, margin: '0 auto' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16, gap: 10, flexWrap: 'wrap' }}>
          <div>
            <h2 className="section-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <ShieldCheck size={20} /> Usuários e acessos
            </h2>
            <p className="section-sub">
              {pending > 0 ? `${pending} cadastro(s) aguardando sua aprovação.` : 'Nenhum cadastro pendente.'}
            </p>
          </div>
          <button type="button" className="btn btn-outline btn-sm" onClick={load} disabled={loading}>
            <RefreshCw size={14} className={loading ? 'spin' : ''} /> Atualizar
          </button>
        </div>

        {error && (
          <div className="error-banner" role="alert" style={{ marginBottom: 12 }}>
            <span>{error}</span>
            <button type="button" className="btn btn-outline btn-xs" onClick={load}>Tentar novamente</button>
          </div>
        )}

        <div className="card users-table-wrap" style={{ padding: 0, overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '.84rem' }}>
            <thead>
              <tr style={{ textAlign: 'left', color: 'var(--text-muted)', borderBottom: '1px solid var(--border)' }}>
                <th style={{ padding: '12px 14px' }}>Usuário</th>
                <th style={{ padding: '12px 14px' }}>Perfil</th>
                <th style={{ padding: '12px 14px' }}>Status</th>
                <th style={{ padding: '12px 14px' }}>Último acesso</th>
                <th style={{ padding: '12px 14px', textAlign: 'right' }}>Ações</th>
              </tr>
            </thead>
            <tbody>
              {loading && [1, 2, 3].map(n => (
                <tr key={n} style={{ borderBottom: '1px solid var(--border)' }}>
                  <td colSpan={5} style={{ padding: '12px 14px' }}>
                    <div className="skeleton" style={{ height: 22, width: '100%' }} />
                  </td>
                </tr>
              ))}
              {!loading && users.length === 0 && (
                <tr><td colSpan={5} style={{ padding: 20, color: 'var(--text-muted)' }}>Nenhum usuário encontrado.</td></tr>
              )}
              {!loading && users.map(u => {
                const [label, cls] = STATUS_LABEL[u.status] || [u.status, 'badge-muted']
                const isSelf = u.id === me?.id
                const busy = busyId === u.id
                return (
                  <tr key={u.id} style={{ borderBottom: '1px solid var(--border)' }}>
                    <td style={{ padding: '12px 14px' }}>
                      <div style={{ fontWeight: 700 }}>{u.name || '—'}{isSelf && ' (você)'}</div>
                      <div style={{ color: 'var(--text-muted)', fontSize: '.76rem' }}>{u.email}</div>
                    </td>
                    <td style={{ padding: '12px 14px' }}>
                      <span className={`badge ${u.role === 'admin' ? 'badge-info' : 'badge-muted'}`}>
                        {u.role === 'admin' ? 'Admin' : 'Editor'}
                      </span>
                    </td>
                    <td style={{ padding: '12px 14px' }}>
                      <span className={`badge ${cls}`}>{label}</span>
                    </td>
                    <td style={{ padding: '12px 14px', color: 'var(--text-muted)' }}>{fmt(u.last_login_at)}</td>
                    <td style={{ padding: '12px 14px', textAlign: 'right' }}>
                      {renderActions(u, isSelf, busy)}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>

        <div className="users-mobile-list">
          {loading && [1, 2, 3].map(n => (
            <div key={n} className="card">
              <div className="skeleton" style={{ height: 54, width: '100%' }} />
            </div>
          ))}
          {!loading && users.map(u => {
            const [label, cls] = STATUS_LABEL[u.status] || [u.status, 'badge-muted']
            const isSelf = u.id === me?.id
            const busy = busyId === u.id
            return (
              <div key={u.id} className="card" style={{ padding: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                  <div>
                    <div style={{ fontWeight: 700, fontSize: '.9rem' }}>{u.name || '—'}{isSelf && ' (você)'}</div>
                    <div style={{ color: 'var(--text-muted)', fontSize: '.76rem' }}>{u.email}</div>
                  </div>
                  <span className={`badge ${cls}`}>{label}</span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '.75rem', color: 'var(--text-muted)' }}>
                  <span className={`badge ${u.role === 'admin' ? 'badge-info' : 'badge-muted'}`}>
                    {u.role === 'admin' ? 'Admin' : 'Editor'}
                  </span>
                  <span>Último acesso: {fmt(u.last_login_at)}</span>
                </div>
                {renderActions(u, isSelf, busy)}
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
