import { ChartColumnIcon, FileTextIcon, InboxIcon } from "lucide-react"
import { Route, Routes } from "react-router-dom"

import { AppShell } from "@/components/app-shell"
import { HealthProvider } from "@/components/health-context"
import { PlaceholderPage } from "@/components/placeholder-page"
import { CreateRequestPage } from "@/pages/create-request-page"
import { DashboardPage } from "@/pages/dashboard-page"
import { SettingsPage } from "@/pages/settings-page"

export default function App() {
  return (
    <HealthProvider>
      <AppShell>
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route
            path="/requests"
            element={
              <PlaceholderPage
                title="Requests"
                icon={<InboxIcon />}
                description="The request list is not in this phase. Use Create Request to record a fictional inquiry. Assignment and follow-up are still deferred."
              />
            }
          />
          <Route path="/requests/new" element={<CreateRequestPage />} />
          <Route
            path="/reports"
            element={
              <PlaceholderPage
                title="Reports"
                icon={<ChartColumnIcon />}
                description="Management reporting is not part of Phase A. This page is a navigation placeholder only."
              />
            }
          />
          <Route path="/settings" element={<SettingsPage />} />
          <Route
            path="*"
            element={
              <PlaceholderPage
                title="Page not found"
                icon={<FileTextIcon />}
                description="This address is not part of the foundation shell. Use the sidebar to open a placeholder page."
              />
            }
          />
        </Routes>
      </AppShell>
    </HealthProvider>
  )
}
