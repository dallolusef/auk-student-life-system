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
          Home for the April 2027 university demo. Create Request can store
          one fictional inquiry. Listing, assignment, follow-up, and reporting
          are not implemented.
        </p>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <HealthStatus />
        <Card>
          <CardHeader>
            <CardTitle>What this phase includes</CardTitle>
            <CardDescription>
              Pieces you can run locally. Assignment and reporting are still
              deferred.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="flex list-disc flex-col gap-2 pl-4 text-sm text-muted-foreground">
              <li>Responsive shell with navigation, including Create Request</li>
              <li>FastAPI health endpoint and SQLite connectivity check</li>
              <li>Fictional labels only — no university records</li>
            </ul>
          </CardContent>
        </Card>
      </div>
    </section>
  )
}
