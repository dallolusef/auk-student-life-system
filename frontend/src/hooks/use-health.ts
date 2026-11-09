import { useContext } from "react"

import {
  HealthContext,
  type HealthContextValue,
} from "@/components/health-context"

export function useHealth(): HealthContextValue {
  const value = useContext(HealthContext)
  if (!value) {
    throw new Error("useHealth must be used within a HealthProvider.")
  }
  return value
}
