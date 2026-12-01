import { createRoot } from 'react-dom/client'
import { BrowserRouter, Routes, Route, Link } from 'react-router-dom'
import { navigation } from './components/navigation'
import { Shell } from './layouts/Shell'
import { Overview } from './pages/Overview'
import { Sandbox } from './pages/Sandbox'
import { Registry } from './pages/Registry'
import { Playground } from './pages/Playground'
import { AgentProfile } from './pages/AgentProfile'
import { SecurityPolicies, PassportPanel } from './components/Security'
import './style.css'

createRoot(document.getElementById('root')!).render(<BrowserRouter><Routes><Route element={<Shell/>}>
  <Route index element={<Overview/>}/>
  <Route path="/company" element={<Sandbox/>}/>
  <Route path="/tools" element={<Registry/>}/>
  <Route path="/playground" element={<Playground/>}/>
  <Route path="/agents" element={<><h1>Agent Management</h1><AgentProfile/><PassportPanel/></>}/>
  <Route path="/policies" element={<SecurityPolicies/>}/>
  {navigation.filter(item => item.phase && item.phase > 4).map(({ path, name, phase }) => <Route key={path} path={path} element={<><h1>{name}</h1><p>This section is planned for Phase {phase}.</p></>}/>)}
  <Route path="*" element={<><h1>Page unavailable</h1><Link to="/">Return to overview</Link></>}/>
</Route></Routes></BrowserRouter>)
