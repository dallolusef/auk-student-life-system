import {
  createContext,
  useCallback,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react"

import { fetchHealth, type HealthResponse } from "@/lib/api"

export type HealthState =
  | { phase: "loading" }
  | { phase: "connected"; data: HealthResponse }
  | { phase: "unreachable"; message: string }

export type HealthContextValue = {
  state: HealthState
  reload: () => void
}

export const HealthContext = createContext<HealthContextValue | null>(null)

function messageFrom(error: unknown): string {
  if (error instanceof Error && error.name !== "AbortError") {
    return error.message
  }
  return "The API could not be reached."
}

export function HealthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<HealthState>({ phase: "loading" })
  const requestId = useRef(0)
  const abortRef = useRef<AbortController | null>(null)

  const reload = useCallback(() => {
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    const id = ++requestId.current
    setState({ phase: "loading" })

    void fetchHealth(controller.signal)
      .then((data) => {
        if (id !== requestId.current) {
          return
        }
        setState({ phase: "connected", data })
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted || id !== requestId.current) {
          return
        }
        setState({ phase: "unreachable", message: messageFrom(error) })
      })
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    abortRef.current = controller
    const id = ++requestId.current

    void fetchHealth(controller.signal)
      .then((data) => {
        if (id !== requestId.current) {
          return
        }
        setState({ phase: "connected", data })
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted || id !== requestId.current) {
          return
        }
        setState({ phase: "unreachable", message: messageFrom(error) })
      })

    return () => controller.abort()
  }, [])

  return (
    <HealthContext.Provider value={{ state, reload }}>
      {children}
    </HealthContext.Provider>
  )
}
