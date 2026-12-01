import { Resource } from '../components/Resource'

export type Run = { id: number; conversation_id: number; status: string; error: string | null; tool_calls: number; started_at: string }
type Profile = { name: string; identifier: string; provider: string; model: string; configured: boolean;
  connectivity_verified: boolean; sandbox: string; registered: number; available: number; restricted: number;
  conversations: number; runs: number; successful_calls: number; failed_calls: number; recent: Run[] }

export function AgentProfile({ overview = false }: { overview?: boolean }) {
  return <section className="panel"><Resource<Profile> path="/api/agent/status">{p => <>
    <h2>{overview ? 'Agent activity' : p.name}</h2>
    <dl>{Object.entries({...(overview ? {} : {Identifier: p.identifier, Provider: p.provider, Model: p.model,
      'Registered tools': p.registered, 'Permitted tools': p.available, 'Restricted tools': p.restricted, Sandbox: p.sandbox}),
      'Gemini configuration': p.configured ? 'Key configured' : 'Key required',
      'Agent availability': p.configured ? 'Ready to request' : 'Awaiting configuration',
      'Provider connectivity': p.connectivity_verified ? 'Verified this session' : 'Unverified',
      Conversations: p.conversations, Runs: p.runs, 'Successful tool executions': p.successful_calls,
      'Failed or restricted executions': p.failed_calls}).map(([key,value]) => <div className="module" key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>
    <h2>Recent runs</h2>{p.recent.length ? p.recent.map(r => <p key={r.id}>Run {r.id} · {r.status} · {new Date(r.started_at).toLocaleString()}</p>) : <p>No agent runs yet.</p>}
    </>}</Resource></section>
}
