import type { ReactNode } from "react"
import { ChartColumnIcon, FileTextIcon } from "lucide-react"
import { Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom"

import { AppShell } from "@/components/app-shell"
import { AuthGate, AuthProvider } from "@/components/auth-context"
import { useAuth } from "@/components/auth-state"
import { HealthProvider } from "@/components/health-context"
import { NotPermitted } from "@/components/not-permitted"
import { PlaceholderPage } from "@/components/placeholder-page"
import type { UserRole } from "@/lib/auth"
import { CreateRequestPage } from "@/pages/create-request-page"
import { DashboardPage } from "@/pages/dashboard-page"
import { LoginPage } from "@/pages/login-page"
import { RequestDetailPage } from "@/pages/request-detail-page"
import { RequestsListPage } from "@/pages/requests-list-page"
import { SettingsPage } from "@/pages/settings-page"

export default function App() {
  return (
    <HealthProvider>
      <AuthProvider>
        <AuthGate>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route element={<RequireAuth />}>
              <Route element={<ShellLayout />}>
                <Route path="/" element={<DashboardPage />} />
                <Route path="/requests" element={<RequestsListPage />} />
                <Route
                  path="/requests/new"
                  element={
                    <RequireRole roles={["staff", "student"]}>
                      <CreateRequestPage />
                    </RequireRole>
                  }
                />
                <Route path="/requests/:id" element={<RequestDetailPage />} />
                <Route
                  path="/reports"
                  element={
                    <RequireRole roles={["staff"]}>
                      <PlaceholderPage
                        title="Reports"
                        icon={<ChartColumnIcon />}
                        description="Management reporting is not part of this phase. This page is a navigation placeholder only."
                      />
                    </RequireRole>
                  }
                />
                <Route path="/settings" element={<SettingsPage />} />
                <Route
                  path="*"
                  element={
                    <PlaceholderPage
                      title="Page not found"
                      icon={<FileTextIcon />}
                      description="This address is not part of the app. Use the sidebar to open a page."
                    />
                  }
                />
              </Route>
            </Route>
          </Routes>
        </AuthGate>
      </AuthProvider>
    </HealthProvider>
  )
}

function ShellLayout() {
  return (
    <AppShell>
      <Outlet />
    </AppShell>
  )
}

function RequireAuth() {
  const { user } = useAuth()
  const location = useLocation()
  if (!user) {
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: `${location.pathname}${location.search}` }}
      />
    )
  }
  return <Outlet />
}

function RequireRole({
  roles,
  children,
}: {
  roles: readonly UserRole[]
  children: ReactNode
}) {
  const { user } = useAuth()
  if (!user || !roles.includes(user.role)) {
    return <NotPermitted />
  }
  return children
}
