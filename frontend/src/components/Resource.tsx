import { ReactNode, useEffect, useState } from 'react'
import { api } from '../services/api'

export function Resource<T>({ path, children }: { path: string; children: (value: T) => ReactNode }) {
  const [data, setData] = useState<T>()
  const [failed, setFailed] = useState(false)
  const [attempt, retry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setData(undefined)
    setFailed(false)
    api.get<T>(path, { signal: controller.signal }).then(response => {
      if (!controller.signal.aborted) setData(response.data)
    }).catch(() => { if (!controller.signal.aborted) setFailed(true) })
    return () => controller.abort()
  }, [path, attempt])
  if (failed) return <div role="alert"><p>Could not load this resource.</p><button onClick={() => retry(attempt + 1)}>Retry</button></div>
  if (data === undefined) return <p role="status">Loading…</p>
  return <>{children(data)}</>
}
