import {
  Activity,
  Boxes,
  Database,
  LayoutDashboard,
  Rocket,
  Settings2,
  Workflow,
} from "lucide-react"
import { NavLink, Outlet, useLocation } from "react-router"

import { ApiStatus } from "@/components/layout/api-status"
import { cn } from "@/lib/utils"

const primaryNavigation = [
  { label: "Overview", to: "/", icon: LayoutDashboard, end: true },
  { label: "Datasets", to: "/datasets", icon: Database },
  { label: "Experiments", to: "/experiments", icon: Workflow },
  { label: "Models", to: "/models", icon: Boxes },
  { label: "Deployments", to: "/deployments", icon: Rocket },
]
const mobileNavigation = [
  ...primaryNavigation,
  { label: "Settings", to: "/settings", icon: Settings2 },
]

export function AppShell() {
  const location = useLocation()
  const currentPage =
    primaryNavigation.find((item) => item.to === location.pathname)?.label ??
    (location.pathname === "/settings" ? "Settings" : "Workspace")

  return (
    <div className="min-h-svh bg-muted/30 text-foreground">
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-64 flex-col border-r bg-sidebar text-sidebar-foreground lg:flex">
        <div className="flex h-16 items-center gap-3 border-b px-5">
          <div className="grid size-9 place-items-center rounded-xl bg-sidebar-primary text-sidebar-primary-foreground">
            <Activity className="size-5" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold tracking-tight">
              McCarthy AI
            </p>
            <p className="text-xs text-muted-foreground">ML workspace</p>
          </div>
        </div>

        <nav
          aria-label="Main navigation"
          className="flex-1 space-y-1 px-3 py-5"
        >
          <p className="mb-3 px-3 text-[11px] font-semibold tracking-[0.14em] text-muted-foreground uppercase">
            Workspace
          </p>
          {primaryNavigation.map(({ label, to, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn(
                  "flex h-10 items-center gap-3 rounded-lg px-3 text-sm font-medium text-muted-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                  isActive && "bg-sidebar-accent text-sidebar-accent-foreground"
                )
              }
            >
              <Icon className="size-4" aria-hidden="true" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="border-t p-3">
          <NavLink
            to="/settings"
            className={({ isActive }) =>
              cn(
                "flex h-10 items-center gap-3 rounded-lg px-3 text-sm font-medium text-muted-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                isActive && "bg-sidebar-accent text-sidebar-accent-foreground"
              )
            }
          >
            <Settings2 className="size-4" aria-hidden="true" />
            Settings
          </NavLink>
          <div className="mt-3 flex items-center gap-2 rounded-lg bg-sidebar-accent/60 p-3">
            <div className="grid size-8 place-items-center rounded-full bg-background text-xs font-semibold">
              MA
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-medium">My workspace</p>
              <p className="text-[11px] text-muted-foreground">Personal</p>
            </div>
          </div>
        </div>
      </aside>

      <div className="lg:pl-64">
        <header className="sticky top-0 z-10 flex h-16 items-center justify-between border-b bg-background/90 px-5 backdrop-blur md:px-8">
          <div>
            <p className="text-xs text-muted-foreground">
              McCarthy AI / Workspace
            </p>
            <h1 className="text-sm font-semibold">{currentPage}</h1>
          </div>
          <ApiStatus />
        </header>

        <nav
          aria-label="Mobile navigation"
          className="flex gap-1 overflow-x-auto border-b bg-background px-3 py-2 lg:hidden"
        >
          {mobileNavigation.map(({ label, to, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn(
                  "flex shrink-0 items-center gap-2 rounded-md px-3 py-2 text-xs font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground",
                  isActive && "bg-muted text-foreground"
                )
              }
            >
              <Icon className="size-3.5" aria-hidden="true" />
              {label}
            </NavLink>
          ))}
        </nav>

        <main className="mx-auto w-full max-w-7xl p-5 md:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
