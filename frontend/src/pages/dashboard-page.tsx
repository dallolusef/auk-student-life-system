import { useAuth } from "@/components/auth-state"
import { HealthStatus } from "@/components/health-status"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { roleLabel } from "@/lib/auth"

export function DashboardPage() {
  const { user } = useAuth()
  const role = user?.role ?? "staff"

  return (
    <section className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-2xl font-medium tracking-tight">Dashboard</h1>
        <p className="max-w-2xl text-sm text-muted-foreground">{intro(role)}</p>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <HealthStatus />
        <Card>
          <CardHeader>
            <CardTitle>{role === "student" ? "Your requests" : "What you can do"}</CardTitle>
            <CardDescription>
              Signed in as {user?.display_name ?? "your account"} · {user ? roleLabel(user.role) : ""}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="flex list-disc flex-col gap-2 pl-4 text-sm text-muted-foreground">
              {bullets(role).map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>
    </section>
  )
}

function intro(role: "staff" | "student_employee" | "student"): string {
  if (role === "student") {
    return "This is your request page. You can create a request and read the status of requests the server has attached to your account."
  }
  if (role === "student_employee") {
    return "This is the request queue. You can open a request and assign it. Creating requests, status changes, and the staff note are not available to this role."
  }
  return "Staff home for fictional student-life requests. You can record an intake request, assign it, change its status, and keep one staff note."
}

function bullets(role: "staff" | "student_employee" | "student"): string[] {
  if (role === "student") {
    return [
      "My requests lists only the rows your account owns",
      "Create Request sends the six inquiry fields. The server sets the owner",
      "A request page shows status and the activity you are allowed to see",
      "Assignee names, actors, and the staff note are not included",
    ]
  }
  if (role === "student_employee") {
    return [
      "The queue lists every request, including historical rows",
      "You can assign and reassign",
      "You cannot create a request, change status, or read the staff note",
      "Activity includes the actor username and not the staff note",
    ]
  }
  return [
    "The queue lists every request, including unowned intake",
    "Create Request records an unowned intake row",
    "Assignment, status, the staff note, and full activity are on the request page",
    "Fictional labels only — no university records",
  ]
}
