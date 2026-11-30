import { useEffect, useState } from 'react'
import { api } from '../services/api'

export function useHealth() {
  const [status, setStatus] = useState<'Checking' | 'Connected' | 'Unavailable'>('Checking')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    async function check() {
      try {
        const response = await api.get('/api/health', { signal: controller.signal })
        if (!controller.signal.aborted) setStatus(response.data?.status === 'healthy' ? 'Connected' : 'Unavailable')
      } catch {
        if (!controller.signal.aborted) setStatus('Unavailable')
      }
    }
    void check()
    const timer = window.setInterval(check, 15000)
    return () => { controller.abort(); window.clearInterval(timer) }
  }, [attempt])
  return { status, retry: () => { setStatus('Checking'); setAttempt(value => value + 1) } }
}
