import { LayoutDashboard, Terminal, Bot, ShieldCheck, ClipboardCheck, ListTree, Settings, Building2, Wrench } from 'lucide-react'

export const navigation = [
  { name: 'Overview', path: '/', icon: LayoutDashboard },
  { name: 'Company Sandbox', path: '/company', icon: Building2 },
  { name: 'Tool Registry', path: '/tools', icon: Wrench },
  { name: 'AI Playground', path: '/playground', icon: Terminal, phase: 3 },
  { name: 'Agent Management', path: '/agents', icon: Bot, phase: 3 },
  { name: 'Security Policies', path: '/policies', icon: ShieldCheck, phase: 4 },
  { name: 'Approval Center', path: '/approvals', icon: ClipboardCheck, phase: 5 },
  { name: 'Activity Logs', path: '/activity', icon: ListTree, phase: 5 },
  { name: 'Settings', path: '/settings', icon: Settings, phase: 6 },
]
