import { NavLink, Outlet } from 'react-router-dom';
import { useAuth } from '../auth';

export default function AppLayout() {
  const { user, signOut } = useAuth();
  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">PL</span>
          <div>
            <p className="brand-name">PipelineLab</p>
            <p className="brand-subtitle">Local data pipelines</p>
          </div>
        </div>
        <nav aria-label="Primary navigation">
          <NavLink to="/" end>Overview</NavLink>
          <NavLink to="/datasets">Datasets</NavLink>
          <NavLink to="/pipelines">Pipelines</NavLink>
        </nav>
        <div className="topbar-user">
          <span className="topbar-username" title={user?.is_guest ? 'Demo workspace' : undefined}>
            {user?.username}
            {user?.is_guest ? ' · demo' : ''}
          </span>
          <button type="button" className="button-ghost" onClick={() => void signOut()}>
            Sign out
          </button>
        </div>
      </header>
      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}
