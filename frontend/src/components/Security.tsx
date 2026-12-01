import {useEffect,useState} from 'react'
import {api} from '../services/api'

type Scope={objective:string;tools:string[];actions:string[];resources:string[];department:string;sensitivity:string;resource_id:number|null;recipient:string|null;destination:string;side_effect:boolean;risk:string;duration_seconds:number;max_calls:number}
type Contract={id:number;status:string;scope:Scope;remaining:number;expires:string}
type Decision={id:number;tool:string;decision:string;arguments:string;risk:string;reason:string;explanation:string;policies:string[];timestamp:string;latency_ms:number}
type Policy={id:string;description:string;conditions:Record<string,string>;effect:string;priority:number;enabled:boolean}
type Passport={name:string;role:string;status:string;id:string;version:number;permissions:{tools:string[];resources:string[];actions:string[];clearance:string};restricted_tools:string[]}
function useFeed<T>(route:string){
  const [data,setData]=useState<T>()
  const [error,fail]=useState(false)
  const [revision,reload]=useState(0)
  useEffect(()=>{
    const controller=new AbortController()
    let timer:ReturnType<typeof setTimeout>
    async function read(){
      try{const response=await api.get<T>('/api/security/'+route,{signal:controller.signal})
        if(!controller.signal.aborted){setData(response.data);fail(false)}
      }catch{if(!controller.signal.aborted)fail(true)}
      if(!controller.signal.aborted)timer=setTimeout(read,2500)
    }
    void read()
    return ()=>{controller.abort();clearTimeout(timer)}
  },[route,revision])
  return {data,error,reload:()=>reload(i=>i+1)}
}
export function DecisionList({run}:{run?:number}){
  const feed=useFeed<Decision[]>('decisions'+(run?'?run_id='+run:''))
  return <section><h2>Security decisions</h2>{feed.error?<p>Decisions unavailable.</p>:feed.data?.length?feed.data.map(d=><details key={d.id}><summary>
    <span className={'chip '+({ALLOW:'LOW',BLOCK:'CRITICAL',REQUIRE_APPROVAL:'HIGH'}[d.decision])}>{d.decision}</span> {d.tool}</summary>
    <p>{d.reason} · {d.explanation}</p><p>{d.risk} · {d.arguments}</p><p>{d.policies.join(', ')} · {d.latency_ms} ms</p><time>{d.timestamp} UTC</time></details>):<p>No recorded decisions.</p>}</section>
}
export function Contracts({run,refresh}:{run?:number;refresh?:()=>void}){
  const feed=useFeed<Contract[]>('contracts'+(run?'?run_id='+run:''))
  const [error,fail]=useState('')
  async function act(id:number,action:string){
    try{await api.post('/api/security/contracts/'+id+'/'+action);fail('');feed.reload();refresh?.()}catch{fail('Contract change refused. Check its status.')}
  }
  return <section>{feed.error&&<p>Contract status unavailable.</p>}{error&&<p role="alert">{error}</p>}
    {feed.data?.filter(c=>run || c.status==='ACTIVE').map(c=><article key={c.id} className="panel"><h2>Task contract #{c.id}</h2><p>{c.scope.objective}</p><strong>{c.status}</strong>
      <dl>{Object.entries({Tools:c.scope.tools.join(', '),Actions:c.scope.actions.join(', '),Resources:c.scope.resources.join(', '),
      Department:c.scope.department,Identifier:c.scope.resource_id??'Department filter',Clearance:c.scope.sensitivity,
      Destination:c.scope.destination,Recipient:c.scope.recipient??'—','Side effects':c.scope.side_effect?'Yes':'None',Risk:c.scope.risk,
      'Duration (s)':c.scope.duration_seconds,'Call limit':c.scope.max_calls,Remaining:c.remaining,
      'Expires in (s)':Math.max(0,Math.ceil((Date.parse(c.expires+'Z')-Date.now())/1000))}).map(([k,v])=><div className="module" key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      {c.status==='PROPOSED'&&<><button onClick={()=>void act(c.id,'confirm')}>Confirm task</button><button onClick={()=>void act(c.id,'reject')}>Reject task</button></>}
      {c.status==='ACTIVE'&&<button onClick={()=>void act(c.id,'revoke')}>Revoke access</button>}</article>)}</section>
}
function AdminAction({path,label,refresh}:{path:string;label:string;refresh:()=>void}){
  const [error,fail]=useState('')
  const [editing,open]=useState(false),[key,setKey]=useState('')
  async function submit(){
    if(!window.confirm(label+'?'))return
    if(!key)return
    try{await api.post('/api/security/'+path,{}, {headers:{'X-Admin-Token':key}});fail('');open(false);refresh()}catch{fail('Change refused. Local admin mode and a valid token are required.')}
    finally{setKey('')}
  }
  return <><button onClick={()=>{open(!editing);setKey('')}}>{label}</button>{editing&&<label>Local admin token
    <input aria-label="Local admin token" type="password" autoComplete="off" value={key} onChange={e=>setKey(e.target.value)}/>
    <button disabled={!key} onClick={()=>void submit()}>Apply change</button></label>}{error&&<p role="alert">{error}</p>}</>
}
export function SecurityPolicies(){
  const feed=useFeed<Policy[]>('policies')
  const [query,search]=useState(''),[effect,filter]=useState('')
  return <><h1>Security Policies</h1><div className="filters"><label>Search<input value={query} onChange={e=>search(e.target.value)}/></label>
    <label>Effect<select value={effect} onChange={e=>filter(e.target.value)}>{['','ALLOW','DENY','REQUIRE_APPROVAL'].map(v=><option key={v} value={v}>{v||'All'}</option>)}</select></label></div>
    {feed.error&&<p>Policies unavailable.</p>}{feed.data?.filter(p=>(!effect||effect===p.effect)&&JSON.stringify(p).toLowerCase().includes(query.toLowerCase())).map(p=>
    <article className="panel" key={p.id}><h2>{p.id}</h2><p>{p.description}</p><p>{p.effect} · Priority {p.priority} · {p.enabled?'Enabled':'Disabled'}</p>
    <p>{Object.entries(p.conditions).map(([key,value])=>key+' = '+value).join(' · ')}</p>{p.effect==='ALLOW'&&<AdminAction label={p.enabled?'Disable':'Enable'} path={'policies/'+p.id+'/'+(p.enabled?'disable':'enable')} refresh={feed.reload}/>}</article>)}</>
}
export function PassportPanel(){
  const feed=useFeed<Passport>('passport'),p=feed.data
  return <section className="panel"><h2>Agent security passport</h2>{p?<><p>{p.id} · {p.role} · {p.status} · Permission version {p.version}</p>
    <p>Clearance: {p.permissions.clearance}</p><p>Resources: {p.permissions.resources.join(', ')}</p><p>Actions: {p.permissions.actions.join(', ')}</p>
    <p>Permitted tools: {p.permissions.tools.join(', ')}</p><p>Restricted tools: {p.restricted_tools.join(', ')}</p>
    {['suspend','reactivate','revoke'].map(a=><AdminAction key={a} label={a+' agent'} path={'passport/'+a} refresh={feed.reload}/>)}</>:<p>{feed.error?'Passport unavailable.':'Loading…'}</p>}
    <h2>Active task contracts</h2><Contracts/><DecisionList/></section>
}
export function SecurityStats(){
  const feed=useFeed<Record<string,string|number>>('statistics')
  return <section className="panel"><h2>Gateway activity</h2>{feed.data&&Object.entries(feed.data).map(([k,v])=><div className="module" key={k}><span>{k.replaceAll('_',' ')}</span><span>{v}</span></div>)}{feed.error&&<p>Statistics unavailable.</p>}<DecisionList/></section>
}
