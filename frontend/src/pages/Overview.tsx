import { Activity, ArrowUpRight, RefreshCw, Server } from 'lucide-react'
import { useHealth } from '../hooks/useHealth'
import { api } from '../services/api'
import { Resource } from '../components/Resource'
import { SecurityStats } from '../components/Security'
import { AgentProfile } from './AgentProfile'

type Stats = { company: string; employees: number; documents: number; tools: number; emails: number; database: string }

export function Overview() {
  const { status, retry } = useHealth()
  return <><div className="intro"><p className="eyebrow">Workspace overview</p><h1>AgentShield AI</h1><p>Verify intent before execution.</p></div>
    <section className="panel"><div className="row"><Server size={22}/><h2>Backend connection</h2>
    <strong className={'badge ' + status} role="status">{status}</strong></div>
    <p>FastAPI health check</p><code>GET /api/health</code>
    <div className="actions"><button onClick={retry} disabled={status === 'Checking'}><RefreshCw size={15}/>Check again</button>
    <a href={api.defaults.baseURL + '/docs'} target="_blank" rel="noreferrer">API documentation <ArrowUpRight size={15}/></a></div></section>
    <section className="panel"><div className="row"><Activity size={20}/><h2>Implementation status</h2></div>
    {['Approval workflow'].map(name => <div className="module" key={name}>{name}<small>Planned</small></div>)}</section>
    <SecurityStats/><AgentProfile overview/>
    <section className="panel"><h2>Company sandbox</h2><Resource<Stats> path="/api/company/overview">{stats =>
      <dl>{Object.entries({Employees: stats.employees, Documents: stats.documents, 'Registered tools': stats.tools,
        'Simulated emails': stats.emails, Database: stats.database}).map(([key,value]) =>
        <div className="module" key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>}</Resource></section></>
}
