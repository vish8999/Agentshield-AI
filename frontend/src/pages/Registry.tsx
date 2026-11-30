import { Resource } from '../components/Resource'

type Tool = { name: string; description: string; resource: string; action: string; risk: string;
  side_effect: boolean; requires_approval: boolean; implementation: string }

export function Registry() {
  return <><h1>Tool Registry</h1><p>Controlled operations available in the company sandbox. Approval requirements are metadata for the planned gateway.</p>
    <Resource<Tool[]> path="/api/tools">{tools => tools.length ? <div className="tool-grid">{tools.map(tool =>
      <article className="panel" key={tool.name}><div className="row"><code>{tool.name}</code><span className={'chip '+tool.risk}>{tool.risk}</span></div>
      <p>{tool.description}</p><dl>{Object.entries({Resource: tool.resource, Action: tool.action, 'Side effect': tool.side_effect ? 'Yes' : 'No',
        'Requires approval': tool.requires_approval ? 'Yes' : 'No', Status: tool.implementation}).map(([key,value]) =>
        <div key={key} className="module"><dt>{key}</dt><dd>{value}</dd></div>)}</dl></article>)}</div> : <p>No tools registered.</p>}</Resource></>
}
