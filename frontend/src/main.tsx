import { createRoot } from 'react-dom/client'
import { BrowserRouter, Routes, Route, Link } from 'react-router-dom'
import { navigation } from './components/navigation'
import { Shell } from './layouts/Shell'
import { Overview } from './pages/Overview'
import './style.css'

createRoot(document.getElementById('root')!).render(<BrowserRouter><Routes><Route element={<Shell/>}>
  <Route index element={<Overview/>}/>
  {navigation.slice(1).map(({ path, name, phase }) => <Route key={path} path={path} element={<><h1>{name}</h1><p>This section is planned for Phase {phase}.</p></>}/>)}
  <Route path="*" element={<><h1>Page unavailable</h1><Link to="/">Return to overview</Link></>}/>
</Route></Routes></BrowserRouter>)
