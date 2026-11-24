import { useState, type ComponentType, type ReactNode } from "react"
import { NavLink, useLocation } from "react-router-dom"
import {
  ChartColumnIcon,
  InboxIcon,
  LayoutDashboardIcon,
  SettingsIcon,
  SquarePenIcon,
} from "lucide-react"

import { useAuth } from "@/components/auth-state"
import { HealthBadge } from "@/components/health-status"
import { canCreateRequest, roleLabel, type UserRole } from "@/lib/auth"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Separator } from "@/components/ui/separator"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarRail,
  SidebarTrigger,
  useSidebar,
} from "@/components/ui/sidebar"

function navItems(role: UserRole): {
  to: string
  label: string
  icon: ComponentType
}[] {
  const items: { to: string; label: string; icon: ComponentType }[] = [
    { to: "/", label: "Dashboard", icon: LayoutDashboardIcon },
    {
      to: "/requests",
      label: role === "student" ? "My requests" : "Requests",
      icon: InboxIcon,
    },
  ]
  if (canCreateRequest(role)) {
    items.push({ to: "/requests/new", label: "Create Request", icon: SquarePenIcon })
  }
  if (role === "staff") {
    items.push({ to: "/reports", label: "Reports", icon: ChartColumnIcon })
  }
  items.push({ to: "/settings", label: "Settings", icon: SettingsIcon })
  return items
}

function isCurrent(pathname: string, to: string): boolean {
  if (to === "/") {
    return pathname === "/"
  }
  if (to === "/requests") {
    return pathname === "/requests" || /^\/requests\/\d+$/.test(pathname)
  }
  return pathname === to || pathname.startsWith(`${to}/`)
}

function AppSidebar() {
  const location = useLocation()
  const { setOpenMobile } = useSidebar()
  const { user } = useAuth()
  const items = user ? navItems(user.role) : []

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton size="lg" tooltip="AUK Student Life">
              <div className="flex aspect-square size-8 items-center justify-center rounded-lg bg-sidebar-primary text-xs font-medium text-sidebar-primary-foreground">
                A
              </div>
              <div className="grid flex-1 text-left text-sm leading-tight">
                <span className="truncate font-medium">AUK Student Life</span>
                <span className="truncate text-xs text-muted-foreground">
                  Local prototype
                </span>
              </div>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupLabel>Navigate</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              {items.map((item) => (
                <SidebarMenuItem key={item.to}>
                  <SidebarMenuButton
                    tooltip={item.label}
                    isActive={isCurrent(location.pathname, item.to)}
                    render={<NavLink to={item.to} />}
                    onClick={() => setOpenMobile(false)}
                  >
                    <item.icon />
                    <span>{item.label}</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
      <SidebarFooter>
        {user ? (
          <div className="px-2 group-data-[collapsible=icon]:hidden">
            <p className="truncate text-sm font-medium">{user.display_name}</p>
            <p className="truncate text-xs text-muted-foreground">{roleLabel(user.role)}</p>
          </div>
        ) : null}
        <div className="px-2 group-data-[collapsible=icon]:hidden">
          <Badge variant="outline">Phase D1B</Badge>
        </div>
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  )
}

export function AppShell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth()
  const [logoutError, setLogoutError] = useState<string | null>(null)
  const [loggingOut, setLoggingOut] = useState(false)

  async function onLogout() {
    if (loggingOut) {
      return
    }
    setLoggingOut(true)
    setLogoutError(null)
    try {
      await logout()
    } catch (error: unknown) {
      setLogoutError(error instanceof Error ? error.message : "Sign-out failed.")
      setLoggingOut(false)
    }
  }

  const signedInLabel = user
    ? `Signed in as ${user.display_name}, ${roleLabel(user.role)}`
    : "Signed in"

  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset>
        <header className="flex h-14 shrink-0 items-center gap-2 border-b px-3">
          <SidebarTrigger />
          <Separator orientation="vertical" />
          <div className="flex min-w-0 flex-1 flex-col">
            <p className="truncate text-sm font-medium">
              AUK Student Life Request &amp; Follow-Up System
            </p>
            <p className="truncate text-xs text-muted-foreground">
              Milestone 0 · local prototype
            </p>
          </div>
          {user ? (
            <div className="flex min-w-0 items-center gap-2" aria-label={signedInLabel}>
              <div className="min-w-0 text-right">
                <p className="truncate text-sm font-medium">{user.display_name}</p>
                <p className="truncate text-xs text-muted-foreground">{roleLabel(user.role)}</p>
              </div>
              <Button
                type="button"
                variant="outline"
                disabled={loggingOut}
                onClick={() => {
                  void onLogout()
                }}
              >
                {loggingOut ? "Signing out" : "Log out"}
              </Button>
            </div>
          ) : null}
          <HealthBadge />
        </header>
        {logoutError ? (
          <p role="alert" className="border-b px-4 py-2 text-sm text-destructive">
            {logoutError}
          </p>
        ) : null}
        <div className="flex flex-1 flex-col gap-6 p-4 md:p-6">{children}</div>
      </SidebarInset>
    </SidebarProvider>
  )
}
