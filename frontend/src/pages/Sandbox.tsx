import { useState } from 'react'
import { Resource } from '../components/Resource'

type Metadata = { id: number } & Record<string, string | number>
const columns = {
  Employees: ['full_name', 'department', 'designation', 'salary_display'],
  Documents: ['file_name', 'department', 'sensitivity', 'description'],
  'Simulated Emails': ['sender', 'recipient', 'subject', 'status'],
  Reports: ['title', 'report_type', 'created_by', 'created_at'],
}
const paths = { Employees: 'employees', Documents: 'documents', 'Simulated Emails': 'emails', Reports: 'reports' }
type Tab = keyof typeof columns
const label = (key: string) => key === 'salary_display' ? 'Salary' : key.replaceAll('_', ' ')

function Directory({ rows, tab }: { rows: Metadata[]; tab: Tab }) {
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('')
  const [selected, select] = useState<number>()
  const field = tab === 'Documents' ? 'sensitivity' : 'department'
  const searchable = tab === 'Documents' || tab === 'Employees'
  const visible = rows.filter(row => (!filter || row[field] === filter) &&
    columns[tab].some(key => String(row[key]).toLowerCase().includes(query.toLowerCase())))
  const details = visible.find(row => row.id === selected)
  return <>{searchable && <div className="filters"><label>Search<input value={query} onChange={e => setQuery(e.target.value)} /></label>
    <label>{label(field)}<select value={filter} onChange={e => setFilter(e.target.value)}><option value="">All</option>
    {[...new Set(rows.map(row => row[field]))].sort().map(value => <option key={value}>{value}</option>)}</select></label></div>}
    {visible.length ? <div className="overflow-x-auto"><table><thead><tr>{columns[tab].map(key => <th key={key}>{label(key)}</th>)}</tr></thead>
    <tbody>{visible.map(row => <tr key={row.id}>{columns[tab].map(key => <td key={key}>{key === 'full_name' ?
      <button onClick={() => select(row.id)}>{row[key]}</button> : key === 'sensitivity' ?
      <span className={'chip '+row[key]}>{row[key]}</span> : row[key]}</td>)}</tr>)}</tbody></table></div> :
    <p>{tab === 'Reports' ? 'No reports have been generated.' : 'No matching records.'}</p>}
    {details && <section className="panel"><h2>Employee details</h2><dl>{Object.entries(details).map(([key,value]) =>
      <div className="module" key={key}><dt>{label(key)}</dt><dd>{value}</dd></div>)}</dl><button onClick={() => select(undefined)}>Close details</button></section>}
  </>
}

export function Sandbox() {
  const [tab, setTab] = useState<Tab>('Employees')
  return <><p className="eyebrow">NexaCore Technologies</p><h1>Company Sandbox</h1>
    <section className="panel"><div className="filters">{(Object.keys(columns) as Tab[]).map(item =>
      <button key={item} aria-pressed={item === tab} onClick={() => setTab(item)}>{item}</button>)}</div>
    <h2>{tab}</h2>{tab === 'Simulated Emails' && <p>Sandbox delivery is simulated locally.</p>}
    <Resource<Metadata[]> key={tab} path={'/api/company/'+paths[tab]}>{rows => <Directory tab={tab} rows={rows}/>}</Resource></section></>
}
