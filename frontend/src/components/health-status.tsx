import { RefreshCwIcon } from "lucide-react"

import { useHealth } from "@/hooks/use-health"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { Spinner } from "@/components/ui/spinner"

function statusLabel(phase: "loading" | "connected" | "unreachable"): string {
  if (phase === "loading") {
    return "Loading"
  }
  if (phase === "connected") {
    return "Connected"
  }
  return "Unreachable"
}

export function HealthBadge() {
  const { state } = useHealth()
  const variant =
    state.phase === "connected"
      ? "default"
      : state.phase === "unreachable"
        ? "destructive"
        : "secondary"

  return (
    <Badge variant={variant} aria-live="polite">
      {state.phase === "loading" ? <Spinner /> : null}
      {statusLabel(state.phase)}
    </Badge>
  )
}

export function HealthStatus() {
  const { state, reload } = useHealth()
  const databaseOk =
    state.phase === "connected" && state.data.database.status === "ok"

  return (
    <Card>
      <CardHeader>
        <CardTitle>System connectivity</CardTitle>
        <CardDescription>
          Live request to <code className="text-foreground">/api/health</code>.
          This confirms the frontend can reach the API and reports the database
          status from that response.
        </CardDescription>
        <CardAction>
          <Button
            variant="outline"
            onClick={reload}
            disabled={state.phase === "loading"}
          >
            {state.phase === "loading" ? (
              <Spinner data-icon="inline-start" />
            ) : (
              <RefreshCwIcon data-icon="inline-start" />
            )}
            Refresh
          </Button>
        </CardAction>
      </CardHeader>
      <CardContent>
        {state.phase === "loading" ? (
          <div className="flex flex-col gap-3" aria-live="polite">
            <div className="flex items-center gap-2">
              <Spinner />
              <span>Loading</span>
            </div>
            <Skeleton className="h-4 w-48" />
            <Skeleton className="h-4 w-64" />
          </div>
        ) : null}

        {state.phase === "unreachable" ? (
          <Alert variant="destructive">
            <AlertTitle>Unreachable</AlertTitle>
            <AlertDescription>{state.message}</AlertDescription>
          </Alert>
        ) : null}

        {state.phase === "connected" ? (
          <div className="flex flex-col gap-3" aria-live="polite">
            <div className="flex flex-wrap items-center gap-2">
              <Badge>Connected</Badge>
              <Badge variant={databaseOk ? "secondary" : "destructive"}>
                Database {state.data.database.status}
              </Badge>
              <Badge variant="outline">{state.data.database.dialect}</Badge>
            </div>
            <p className="text-sm text-muted-foreground">
              {state.data.app_name} · v{state.data.version}
            </p>
            <p className="text-sm text-muted-foreground">
              Checked {new Date(state.data.timestamp).toLocaleString()}
            </p>
            {state.data.database.detail ? (
              <p className="text-sm text-destructive">
                {state.data.database.detail}
              </p>
            ) : null}
          </div>
        ) : null}
      </CardContent>
    </Card>
  )
}
