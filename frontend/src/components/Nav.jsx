import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Sparkles, Settings, LogOut, Users, Menu, X } from 'lucide-react'
import { useAuth } from '../App'

export default function Nav() {
  const { user, logout } = useAuth()
  const { pathname } = useLocation()
  const nav = useNavigate()
  const [menuOpen, setMenuOpen] = useState(false)

  const handleLogout = () => {
    setMenuOpen(false)
    logout()
    nav('/login')
  }

  return (
    <>
      <nav className="nav" aria-label="Navegação principal">
        <Link to="/" className="nav-brand" onClick={() => setMenuOpen(false)}>
          <div className="nav-logo-icon" aria-hidden="true">🎬</div>
          <span className="nav-logo">VideoFlow</span>
          <span className="nav-badge">
            <span className="nav-badge-dot" />
            Studio 2.0
          </span>
        </Link>

        <div className="nav-links">
          <Link to="/" className={`nav-link ${pathname === '/' ? 'active' : ''}`}>
            <Sparkles size={15} />
            Studio de Cortes
          </Link>
          <Link to="/settings" className={`nav-link ${pathname === '/settings' ? 'active' : ''}`}>
            <Settings size={15} />
            Conexões & Conta
          </Link>
        </div>

        <div className="nav-right">
          {user?.role === 'admin' && (
            <Link to="/users" className={`nav-link nav-desktop-users ${pathname === '/users' ? 'active' : ''}`}>
              <Users size={15} />
              Usuários
            </Link>
          )}
          <span className="nav-user-name" style={{ fontSize: '.8rem', fontWeight: 600, color: 'var(--text-muted)' }}>
            {user?.name?.split(' ')[0] || 'Admin'}
          </span>
          {user?.avatar_url ? (
            <img src={user.avatar_url} alt={user?.name || 'Avatar do usuário'} className="avatar" />
          ) : (
            <div
              aria-hidden="true"
              style={{
                width: 30, height: 30, borderRadius: '50%',
                background: 'rgba(124, 58, 237, 0.25)',
                border: '1px solid rgba(124, 58, 237, 0.5)',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                fontSize: '.76rem', fontWeight: 800, color: 'var(--primary-lit)'
              }}
            >
              {(user?.name || 'A')[0].toUpperCase()}
            </div>
          )}
          <button
            type="button"
            className="btn btn-outline btn-xs"
            aria-label="Sair da sessão"
            title="Sair da sessão"
            onClick={handleLogout}
          >
            <LogOut size={13} />
            Sair
          </button>
          <button
            type="button"
            className="btn btn-outline btn-xs nav-mobile-toggle"
            aria-label={menuOpen ? 'Fechar menu' : 'Abrir menu'}
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen(o => !o)}
          >
            {menuOpen ? <X size={16} /> : <Menu size={16} />}
          </button>
        </div>
      </nav>

      {menuOpen && (
        <div className="nav-mobile-drawer" role="navigation" aria-label="Menu mobile">
          <Link to="/" className={`nav-link ${pathname === '/' ? 'active' : ''}`} onClick={() => setMenuOpen(false)}>
            <Sparkles size={15} />
            Studio de Cortes
          </Link>
          <Link to="/settings" className={`nav-link ${pathname === '/settings' ? 'active' : ''}`} onClick={() => setMenuOpen(false)}>
            <Settings size={15} />
            Conexões & Conta
          </Link>
          {user?.role === 'admin' && (
            <Link to="/users" className={`nav-link ${pathname === '/users' ? 'active' : ''}`} onClick={() => setMenuOpen(false)}>
              <Users size={15} />
              Usuários
            </Link>
          )}
        </div>
      )}
    </>
  )
}
