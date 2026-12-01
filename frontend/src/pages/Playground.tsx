import { useEffect, useRef, useState } from 'react'
import Markdown from 'react-markdown'
import { api } from '../services/api'
import { Contracts, DecisionList } from '../components/Security'
import { Run } from './AgentProfile'

type Chat = {id: number; title: string}
type Message = {id: number; role: string; content: string}
type History = Chat & {messages: Message[]; runs: Run[]}
type Event = {id: number; tool_name: string; status: string; duration_ms: number; result_summary: string; input_summary: string; created_at: string}
const examples = ['List public documents in Engineering.', 'Show employees in Engineering.', 'Engineering salary report.']

function Session({ id, changed }: { id: number; changed: () => void }) {
  const [history, setHistory] = useState<History>()
  const [events, setEvents] = useState<Event[]>([])
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [revision, refresh] = useState(0)
  const bottom = useRef<HTMLDivElement>(null)
  const run = history?.runs[0]
  useEffect(() => {
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function poll() {
      try {
        const {data} = await api.get<History>('/api/conversations/'+id, {signal: controller.signal})
        const current = data.runs[0]
        const records = current ? (await api.get<Event[]>('/api/agent/runs/'+current.id+'/events', {signal: controller.signal})).data : []
        if (controller.signal.aborted) return
        setHistory(data); setEvents(records); setError('')
        if (current?.status === 'processing') timer = setTimeout(poll, 900)
      } catch { if (!controller.signal.aborted) setError('Could not load the conversation.') }
    }
    void poll()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [id, revision])
  useEffect(() => { bottom.current?.scrollIntoView({block:'nearest'}) }, [history?.messages.length])
  async function send(content: string) {
    if (!content.trim() || busy || run?.status === 'processing') return
    setBusy(true)
    try {
      const {data} = await api.post<Run>('/api/conversations/'+id+'/messages', {content})
      setHistory(previous => previous && ({...previous, runs:[data, ...previous.runs]}))
      setDraft(''); refresh(n => n+1); changed()
    } catch { setError('Could not submit the message. Reload the conversation before retrying.') }
    finally { setBusy(false) }
  }
  return <><section className="panel chat-body"><h2>AgentShield AI</h2>
    {!history && !error && <p>Loading conversation…</p>}
    {history?.messages.length === 0 && <><p>Ask about the NexaCore sandbox.</p>{examples.map(s =>
      <button key={s} onClick={() => setDraft(s)}>{s}</button>)}</>}
    <div className="transcript">{history?.messages.map(m => <article className={'bubble '+m.role} key={m.id}><strong>{m.role}</strong>
      <Markdown skipHtml allowedElements={['p','pre','code','ul','ol','li','strong','em','blockquote','h1','h2','h3','br']} unwrapDisallowed>{m.content}</Markdown></article>)}<div ref={bottom}/></div>
    {error && <p role="alert">{error} <button onClick={() => refresh(n=>n+1)}>Reload</button></p>}
    {run?.error && <div role="alert"><p>{run.error}</p><button onClick={() => setDraft(history?.messages.filter(m=>m.role==='user').at(-1)?.content || '')}>Retry message</button></div>}
    <form onSubmit={e => {e.preventDefault(); void send(draft)}}><textarea aria-label="Message" placeholder="Message the assistant" value={draft} onChange={e=>setDraft(e.target.value)}/>
    <button disabled={!history || !draft.trim() || busy || run?.status==='processing'}>{busy || run?.status==='processing' ? 'Processing…' : 'Send'}</button></form></section>
    <section className="panel"><h2>Execution monitor</h2><p>Intent-bound security gateway enabled.</p>
    {run ? <><strong className={'chip '+run.status}>{run.status}</strong><p>Run {run.id} · {run.tool_calls} tool calls</p></> : <p>No run selected.</p>}
    {run && <><Contracts key={run.id} run={run.id} refresh={()=>refresh(n=>n+1)}/><DecisionList key={'decisions'+run.id} run={run.id}/></>}
    {events.map(e=><details key={e.id}><summary>{e.tool_name} · <span className={e.status==='SUCCEEDED'?'LOW':'CRITICAL'}>{e.status}</span></summary>
    <p>Arguments: {e.input_summary}</p><p>{e.result_summary} · {e.duration_ms} ms</p><time>{new Date(e.created_at).toLocaleString()}</time></details>)}</section></>
}

export function Playground() {
  const [chats, setChats] = useState<Chat[]>([])
  const [id, select] = useState<number>()
  const [revision, refresh] = useState(0)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [collapsed, collapse] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    api.get<Chat[]>('/api/conversations',{signal:controller.signal}).then(({data})=>{
      if (controller.signal.aborted) return
      setChats(data); select(current => data.some(c=>c.id===current) ? current : data[0]?.id); setError('')
    }).catch(()=>{if(!controller.signal.aborted)setError('Could not load chat history.')})
    .finally(()=>{if(!controller.signal.aborted)setLoading(false)})
    return ()=>controller.abort()
  },[revision])
  async function change(action: 'new'|'archive') {
    try {
      if(action==='new') select((await api.post<Chat>('/api/conversations')).data.id)
      else await api.delete('/api/conversations/'+id)
      refresh(n=>n+1)
    } catch {setError('Chat change failed. Check the API or wait for the active run.')}
  }
  return <><h1>AI Playground</h1><div className="playground"><section className="panel"><h2>Conversations</h2>
    <button onClick={()=>void change('new')}>New chat</button><button onClick={()=>collapse(!collapsed)}>{collapsed?'Show history':'Hide history'}</button>
    {!collapsed && chats.map(c=><button key={c.id} aria-pressed={id===c.id} onClick={()=>select(c.id)}>{c.title}</button>)}
    {id && <button onClick={()=>void change('archive')}>Archive selected</button>}
    {error && <p role="alert">{error}<button onClick={()=>refresh(n=>n+1)}>Retry</button></p>}</section>
    {id ? <Session key={id} id={id} changed={()=>refresh(n=>n+1)}/> : <><section className="panel"><h2>AgentShield AI</h2><p>{loading?'Loading…':'Start a new chat to explore the company sandbox.'}</p></section>
      <section className="panel"><h2>Execution monitor</h2><p>Intent-bound security gateway enabled.</p><p>No run selected.</p></section></>}</div></>
}
