import { HealthStatus } from "@/components/health-status"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"

export function DashboardPage() {
  return (
    <section className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-2xl font-medium tracking-tight">
          Dashboard
        </h1>
        <p className="max-w-2xl text-sm text-muted-foreground">
          Placeholder home for the April 2027 university demo. Phase A only
          provides the application shell, a SQLite-backed API, and this
          connectivity check. Request tracking, assignment, and reporting are
          not implemented.
        </p>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <HealthStatus />
        <Card>
          <CardHeader>
            <CardTitle>What this phase includes</CardTitle>
            <CardDescription>
              Foundation pieces you can run locally. Nothing here stores a
              student inquiry.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="flex list-disc flex-col gap-2 pl-4 text-sm text-muted-foreground">
              <li>Responsive shell with placeholder navigation</li>
              <li>FastAPI health endpoint and SQLite connectivity check</li>
              <li>Fictional labels only — no university records</li>
            </ul>
          </CardContent>
        </Card>
      </div>
    </section>
  )
}
