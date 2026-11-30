import { Activity, ArrowUpRight, RefreshCw, Server } from 'lucide-react'
import { useHealth } from '../hooks/useHealth'
import { api } from '../services/api'

export function Overview() {
  const { status, retry } = useHealth()
  return <><div className="intro"><p className="eyebrow">Workspace overview</p><h1>AgentShield AI</h1><p>Verify intent before execution.</p></div>
    <section className="panel"><div className="row"><Server size={22}/><h2>Backend connection</h2>
    <strong className={'badge ' + status} role="status">{status}</strong></div>
    <p>FastAPI health check</p><code>GET /api/health</code>
    <div className="actions"><button onClick={retry} disabled={status === 'Checking'}><RefreshCw size={15}/>Check again</button>
    <a href={api.defaults.baseURL + '/docs'} target="_blank" rel="noreferrer">API documentation <ArrowUpRight size={15}/></a></div></section>
    <section className="panel"><div className="row"><Activity size={20}/><h2>Implementation status</h2></div>
    {['AI agent', 'Security gateway', 'Company database'].map(name => <div className="module" key={name}>{name}<small>Planned</small></div>)}</section></>
}
