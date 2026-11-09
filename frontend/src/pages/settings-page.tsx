import { apiBaseLabel, healthUrl } from "@/lib/api"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"

export function SettingsPage() {
  return (
    <section className="flex max-w-2xl flex-col gap-4">
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-2xl font-medium tracking-tight">
          Settings
        </h1>
        <p className="text-sm text-muted-foreground">Placeholder page</p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle>Local configuration</CardTitle>
          <CardDescription>
            Non-secret defaults for this prototype. Authentication, roles, and
            saved preferences are deferred.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <dl className="flex flex-col gap-4 text-sm">
            <div className="flex flex-col gap-1">
              <dt className="text-muted-foreground">API base</dt>
              <dd>{apiBaseLabel()}</dd>
            </div>
            <div className="flex flex-col gap-1">
              <dt className="text-muted-foreground">Health request</dt>
              <dd>
                <code>{healthUrl()}</code>
              </dd>
            </div>
            <div className="flex flex-col gap-1">
              <dt className="text-muted-foreground">Credentials</dt>
              <dd>None. This phase does not configure accounts or secrets.</dd>
            </div>
          </dl>
        </CardContent>
      </Card>
    </section>
  )
}
