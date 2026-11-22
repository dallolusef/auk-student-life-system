import type { ComponentType, ReactNode } from "react"
import { NavLink, useLocation } from "react-router-dom"
import {
  ChartColumnIcon,
  InboxIcon,
  LayoutDashboardIcon,
  SettingsIcon,
  SquarePenIcon,
} from "lucide-react"

import { HealthBadge } from "@/components/health-status"
import { Badge } from "@/components/ui/badge"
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

const NAV_ITEMS: {
  to: string
  label: string
  icon: ComponentType
}[] = [
  { to: "/", label: "Dashboard", icon: LayoutDashboardIcon },
  { to: "/requests", label: "Requests", icon: InboxIcon },
  { to: "/requests/new", label: "Create Request", icon: SquarePenIcon },
  { to: "/reports", label: "Reports", icon: ChartColumnIcon },
  { to: "/settings", label: "Settings", icon: SettingsIcon },
]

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
              {NAV_ITEMS.map((item) => (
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
        <div className="px-2 group-data-[collapsible=icon]:hidden">
          <Badge variant="outline">Phase B3</Badge>
        </div>
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  )
}

export function AppShell({ children }: { children: ReactNode }) {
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
          <HealthBadge />
        </header>
        <div className="flex flex-1 flex-col gap-6 p-4 md:p-6">{children}</div>
      </SidebarInset>
    </SidebarProvider>
  )
}
