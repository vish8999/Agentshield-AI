import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { ShieldCheck } from 'lucide-react'
import { navigation } from '../components/navigation'

export function Shell() {
  const location = useLocation()
  return <div className="shell"><aside>
    <div className="brand"><ShieldCheck size={26}/>AgentShield AI</div>
    <nav aria-label="Workspace">{navigation.map(({ name, path, icon: Icon }) =>
      <NavLink to={path} end key={path}><Icon size={18}/>{name}</NavLink>)}</nav>
    <small className="version">Development · v0.1.0</small>
  </aside><main><header>Workspace <span>/</span> {navigation.find(n => n.path === location.pathname)?.name ?? 'Page'}</header>
    <section className="content"><Outlet/></section></main></div>
}
