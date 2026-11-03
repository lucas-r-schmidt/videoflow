import { useEffect, useState } from 'react'
import { Check, X, Ban, Trash2, ShieldCheck, RefreshCw } from 'lucide-react'
import axios from 'axios'
import { useAuth } from '../App'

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

  const headers = () => ({ Authorization: `Bearer ${localStorage.getItem('access_token')}` })

  async function load() {
    setLoading(true); setError('')
    try {
      const { data } = await axios.get('/auth/users', { headers: headers() })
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
      const { data } = await axios.patch(`/auth/users/${u.id}`, body, { headers: headers() })
      setUsers(list => list.map(x => (x.id === u.id ? data : x)))
    } catch (err) {
      setError(err.response?.data?.detail || 'Erro ao atualizar usuário.')
    } finally {
      setBusyId(null)
    }
  }

  async function remove(u) {
    if (!window.confirm(`Remover ${u.email}? Essa ação não pode ser desfeita.`)) return
    setBusyId(u.id); setError('')
    try {
      await axios.delete(`/auth/users/${u.id}`, { headers: headers() })
      setUsers(list => list.filter(x => x.id !== u.id))
    } catch (err) {
      setError(err.response?.data?.detail || 'Erro ao remover usuário.')
    } finally {
      setBusyId(null)
    }
  }

  const pending = users.filter(u => u.status === 'pending').length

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
            <RefreshCw size={14} /> Atualizar
          </button>
        </div>

        {error && (
          <div style={{
            background: 'rgba(239, 68, 68, 0.14)', border: '1px solid rgba(239, 68, 68, 0.35)',
            color: '#f87171', padding: '10px 12px', borderRadius: 10, fontSize: '.82rem', marginBottom: 12,
          }}>⚠️ {error}</div>
        )}

        <div className="card" style={{ padding: 0, overflowX: 'auto' }}>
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
              {loading && (
                <tr><td colSpan={5} style={{ padding: 20, color: 'var(--text-muted)' }}>Carregando…</td></tr>
              )}
              {!loading && users.length === 0 && (
                <tr><td colSpan={5} style={{ padding: 20, color: 'var(--text-muted)' }}>Nenhum usuário.</td></tr>
              )}
              {users.map(u => {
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
                      <div style={{ display: 'inline-flex', gap: 6, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
                        {u.status !== 'active' && (
                          <button type="button" className="btn btn-primary btn-xs" disabled={busy}
                            onClick={() => patch(u, { status: 'active' })}>
                            <Check size={13} /> Aprovar
                          </button>
                        )}
                        {u.status === 'pending' && !isSelf && (
                          <button type="button" className="btn btn-outline btn-xs" disabled={busy}
                            onClick={() => patch(u, { status: 'blocked' })}>
                            <X size={13} /> Recusar
                          </button>
                        )}
                        {u.status === 'active' && !isSelf && (
                          <button type="button" className="btn btn-outline btn-xs" disabled={busy}
                            onClick={() => patch(u, { status: 'blocked' })}>
                            <Ban size={13} /> Bloquear
                          </button>
                        )}
                        {!isSelf && u.status === 'active' && (
                          <button type="button" className="btn btn-outline btn-xs" disabled={busy}
                            onClick={() => patch(u, { role: u.role === 'admin' ? 'editor' : 'admin' })}>
                            {u.role === 'admin' ? 'Tornar editor' : 'Tornar admin'}
                          </button>
                        )}
                        {!isSelf && (
                          <button type="button" className="btn btn-outline btn-xs" disabled={busy}
                            onClick={() => remove(u)} title="Remover usuário">
                            <Trash2 size={13} />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
