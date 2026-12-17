import { useEffect, useState } from 'react'
import { ApiError } from './api.ts'

export type ApiState<T> = {
  data: T | null
  error: string | null
  status: number | null
}

export function useApi<T>(load: (signal: AbortSignal) => Promise<T>): ApiState<T> {
  const [state, setState] = useState<ApiState<T>>({ data: null, error: null, status: null })

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
      .then((data) => setState({ data, error: null, status: null }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setState({
          data: null,
          error: error instanceof Error ? error.message : String(error),
          status: error instanceof ApiError ? error.status : null,
        })
      })
    return () => controller.abort()
  }, [load])

  return state
}
