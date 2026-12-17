import { useEffect, useState } from 'react'

export type ApiState<T> = {
  data: T | null
  error: string | null
}

export function useApi<T>(load: (signal: AbortSignal) => Promise<T>): ApiState<T> {
  const [state, setState] = useState<ApiState<T>>({ data: null, error: null })

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
      .then((data) => setState({ data, error: null }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setState({ data: null, error: error instanceof Error ? error.message : String(error) })
      })
    return () => controller.abort()
  }, [load])

  return state
}
