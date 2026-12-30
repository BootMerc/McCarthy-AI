import { useState } from "react"
import {
  Boxes,
  Database,
  LayoutDashboard,
  Rocket,
  Settings2,
  Workflow,
} from "lucide-react"
import { NavLink, Outlet, useLocation, useNavigate } from "react-router"
import { useQuery, useQueryClient } from "@tanstack/react-query"

import { AmbientAscii } from "@/components/layout/ambient-ascii"
import { listDatasets } from "@/features/datasets/datasets-api"
import { logoutCurrentSession } from "@/features/auth/auth-api"
import { useCurrentUser } from "@/features/auth/auth-session"
import { listModels } from "@/features/models/models-api"
import { listDeployments } from "@/features/deployments/deployments-api"
import { listTrainingJobs } from "@/features/training/training-api"
import { cn } from "@/lib/utils"

const primaryNavigation = [
  {
    label: "Overview",
    to: "/",
    icon: LayoutDashboard,
    end: true,
    description: "Workspace activity and a summary of your ML projects.",
  },
  {
    label: "Datasets",
    to: "/datasets",
    icon: Database,
    description: "Upload, inspect and manage data used in your experiments.",
  },
  {
    label: "Experiments",
    to: "/experiments",
    icon: Workflow,
    description: "Prepare datasets and define experiment targets.",
  },
  {
    label: "Models",
    to: "/models",
    icon: Boxes,
    description: "Review registered model versions and evaluation results.",
  },
  {
    label: "Deployments",
    to: "/deployments",
    icon: Rocket,
    description: "Manage model deployments and prediction endpoints.",
  },
]

const settingsNavigation = {
  label: "Settings",
  to: "/settings",
  icon: Settings2,
  end: false,
  description: "Manage workspace preferences and application settings.",
}

export function AppShell() {
  const location = useLocation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { data: user } = useCurrentUser()
  const [isSidebarExpanded, setIsSidebarExpanded] = useState(false)
  const isSidebarCollapsed = !isSidebarExpanded
  const isOverviewPage = location.pathname === "/"
  const datasetsQuery = useQuery({
    queryKey: ["datasets", "list", 0],
    queryFn: () => listDatasets(25, 0),
    enabled: isOverviewPage || isSidebarExpanded,
  })
  const experimentsQuery = useQuery({
    queryKey: ["training-jobs", "list"],
    queryFn: () => listTrainingJobs(25, 0),
    enabled: isOverviewPage || isSidebarExpanded,
  })
  const modelsQuery = useQuery({
    queryKey: ["models", "list"],
    queryFn: () => listModels(50, 0),
    enabled: isOverviewPage || isSidebarExpanded,
  })
  const deploymentsQuery = useQuery({
    queryKey: ["deployments", "list", 25, 0],
    queryFn: () => listDeployments(25, 0),
    enabled: isOverviewPage || isSidebarExpanded,
  })
  const [signOutBusy, setSignOutBusy] = useState(false)
  const [signOutError, setSignOutError] = useState<string | null>(null)
  const initials = user?.display_name
    .split(/\s+/)
    .map((part) => part[0] ?? "")
    .join("")
    .slice(0, 2)
    .toUpperCase()
  const currentInitials = initials || "MA"
  const currentPage =
    [...primaryNavigation, settingsNavigation].find(
      (item) => item.to === location.pathname
    )?.label ??
    (location.pathname.startsWith("/datasets/")
      ? "Dataset details"
      : location.pathname.startsWith("/experiments/")
        ? "New experiment"
        : location.pathname.startsWith("/models/")
          ? "Model details"
          : location.pathname.startsWith("/deployments/")
            ? "Deployment details"
            : "Workspace")

  async function handleSignOut() {
    setSignOutError(null)
    setSignOutBusy(true)
    try {
      await logoutCurrentSession()
      queryClient.clear()
      navigate("/login", { replace: true })
    } catch (error) {
      setSignOutError(
        error instanceof Error
          ? error.message
          : "Could not sign out. Please try again."
      )
    } finally {
      setSignOutBusy(false)
    }
  }

  return (
    <div className="relative isolate min-h-svh bg-muted/30 text-foreground">
      <AmbientAscii />
      <aside
        aria-label="Application sidebar"
        className={cn(
          "fixed inset-y-0 left-0 z-20 hidden flex-col border-r bg-sidebar text-sidebar-foreground transition-[width] duration-300 ease-in-out motion-reduce:transition-none lg:flex",
          isSidebarCollapsed ? "w-[4.5rem]" : "w-64"
        )}
        onMouseEnter={() => setIsSidebarExpanded(true)}
        onMouseLeave={() => setIsSidebarExpanded(false)}
        onFocusCapture={() => setIsSidebarExpanded(true)}
        onBlurCapture={(event) => {
          if (
            !(event.relatedTarget instanceof Node) ||
            !event.currentTarget.contains(event.relatedTarget)
          ) {
            setIsSidebarExpanded(false)
          }
        }}
      >
        <div
          className={cn(
            "flex h-16 shrink-0 items-center border-b transition-[padding] duration-300 motion-reduce:transition-none",
            isSidebarCollapsed ? "justify-center px-2" : "gap-3 px-5"
          )}
        >
          <div
            role="img"
            aria-label="McCarthy AI"
            className="size-9 shrink-0 overflow-hidden rounded-xl"
          >
            <img src="/favicon.svg" alt="" className="size-full" />
          </div>
          <div
            className={cn(
              "min-w-0 overflow-hidden whitespace-nowrap transition-[width,opacity] duration-200 motion-reduce:transition-none",
              isSidebarCollapsed ? "w-0 opacity-0" : "w-auto opacity-100"
            )}
            aria-hidden={isSidebarCollapsed}
          >
            <p className="truncate text-sm font-semibold tracking-tight">
              McCarthy AI
            </p>
            <p className="text-xs text-muted-foreground">ML workspace</p>
          </div>
        </div>

        <nav
          id="main-navigation"
          aria-label="Main navigation"
          className={cn(
            "flex-1 space-y-1 py-5",
            isSidebarCollapsed ? "px-2" : "px-3"
          )}
        >
          <p
            className={cn(
              "mb-3 overflow-hidden px-3 text-[11px] font-semibold tracking-[0.14em] whitespace-nowrap text-muted-foreground uppercase transition-opacity duration-200 motion-reduce:transition-none",
              isSidebarCollapsed ? "h-0 opacity-0" : "opacity-100"
            )}
            aria-hidden={isSidebarCollapsed}
          >
            Workspace
          </p>
          {primaryNavigation.map(
            ({ label, to, icon: Icon, end, description }) => {
              const resourceCount =
                to === "/datasets"
                  ? datasetsQuery.data?.total
                  : to === "/experiments"
                    ? experimentsQuery.data?.total
                    : to === "/models"
                      ? modelsQuery.data?.total
                      : to === "/deployments"
                        ? deploymentsQuery.data?.total
                        : undefined
              const resourceCountError =
                to === "/datasets"
                  ? datasetsQuery.isError
                  : to === "/experiments"
                    ? experimentsQuery.isError
                    : to === "/models"
                      ? modelsQuery.isError
                      : to === "/deployments"
                        ? deploymentsQuery.isError
                        : false
              const isResource =
                to === "/datasets" ||
                to === "/experiments" ||
                to === "/models" ||
                to === "/deployments"
              const resourceNoun =
                to === "/datasets"
                  ? "dataset"
                  : to === "/experiments"
                    ? "experiment"
                    : to === "/models"
                      ? "model"
                      : "deployment"
              const resourceCountLabel =
                resourceCount === 1 ? resourceNoun : `${resourceNoun}s`

              return (
                <NavLink
                  key={to}
                  to={to}
                  end={end}
                  title={`${label} — ${description}`}
                  className={({ isActive }) =>
                    cn(
                      "flex h-10 items-center rounded-lg text-sm font-medium text-muted-foreground transition-[background-color,color,padding] duration-200 ease-out hover:bg-sidebar-accent hover:text-sidebar-accent-foreground motion-reduce:transition-none",
                      isSidebarCollapsed ? "justify-center px-0" : "gap-3 px-3",
                      isActive &&
                        "bg-sidebar-accent text-sidebar-accent-foreground"
                    )
                  }
                >
                  <Icon className="size-4 shrink-0" aria-hidden="true" />
                  <span
                    className={cn(
                      "overflow-hidden whitespace-nowrap transition-[width,opacity] duration-200 motion-reduce:transition-none",
                      isSidebarCollapsed
                        ? "w-0 opacity-0"
                        : "w-auto opacity-100"
                    )}
                    aria-hidden={isSidebarCollapsed}
                  >
                    {label}
                  </span>
                  {isResource && !isSidebarCollapsed && (
                    <span
                      aria-label={
                        resourceCountError
                          ? `${label} count unavailable`
                          : `${resourceCount ?? "Loading"} ${resourceCountLabel}`
                      }
                      className="ml-auto shrink-0 font-mono text-xs text-muted-foreground tabular-nums"
                    >
                      {resourceCountError
                        ? "—"
                        : resourceCount === undefined
                          ? "…"
                          : resourceCount.toLocaleString()}
                    </span>
                  )}
                  {isSidebarCollapsed && (
                    <span className="sr-only">{label}</span>
                  )}
                </NavLink>
              )
            }
          )}
        </nav>

        <div className="shrink-0 border-t p-3">
          <NavLink
            to={settingsNavigation.to}
            title={`${settingsNavigation.label} — ${settingsNavigation.description}`}
            className={({ isActive }) =>
              cn(
                "flex h-10 items-center rounded-lg text-sm font-medium text-muted-foreground transition-[background-color,color,padding] duration-200 ease-out hover:bg-sidebar-accent hover:text-sidebar-accent-foreground motion-reduce:transition-none",
                isSidebarCollapsed ? "justify-center px-0" : "gap-3 px-3",
                isActive && "bg-sidebar-accent text-sidebar-accent-foreground"
              )
            }
          >
            <Settings2 className="size-4 shrink-0" aria-hidden="true" />
            <span
              className={cn(
                "overflow-hidden whitespace-nowrap transition-[width,opacity] duration-200 motion-reduce:transition-none",
                isSidebarCollapsed ? "w-0 opacity-0" : "w-auto opacity-100"
              )}
              aria-hidden={isSidebarCollapsed}
            >
              Settings
            </span>
            {isSidebarCollapsed && <span className="sr-only">Settings</span>}
          </NavLink>
          <div
            className={cn(
              "mt-3 flex items-center overflow-hidden rounded-lg bg-sidebar-accent/60 p-2 transition-[gap,padding] duration-200 motion-reduce:transition-none",
              isSidebarCollapsed ? "justify-center" : "gap-3 p-3"
            )}
            title={isSidebarCollapsed ? "My workspace · Personal" : undefined}
          >
            <div className="grid size-8 shrink-0 place-items-center rounded-full bg-background text-xs font-semibold">
              {currentInitials}
            </div>
            <div
              className={cn(
                "min-w-0 overflow-hidden whitespace-nowrap transition-[width,opacity] duration-200 motion-reduce:transition-none",
                isSidebarCollapsed ? "w-0 opacity-0" : "w-auto opacity-100"
              )}
              aria-hidden={isSidebarCollapsed}
            >
              <p className="truncate text-xs font-medium">
                {user?.display_name ?? "My workspace"}
              </p>
              <p className="truncate text-[11px] text-muted-foreground">
                {user?.email ?? "Personal"}
              </p>
            </div>
          </div>
        </div>
      </aside>

      <div
        className={cn(
          "relative z-10 transition-[padding] duration-300 ease-in-out motion-reduce:transition-none",
          isSidebarCollapsed ? "lg:pl-[4.5rem]" : "lg:pl-64"
        )}
      >
        <header className="sticky top-0 z-10 flex h-16 items-center justify-between border-b bg-background/90 px-5 backdrop-blur md:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <div className="min-w-0">
              <p className="text-xs text-muted-foreground">McCarthy AI</p>
              <h1 className="truncate text-sm font-semibold">{currentPage}</h1>
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            <details className="relative shrink-0">
              <summary
                aria-label="Account menu"
                title="Account menu"
                className="flex h-9 cursor-pointer list-none items-center gap-2 rounded-lg border bg-background px-2.5 text-xs font-medium hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none [&::-webkit-details-marker]:hidden"
              >
                <span className="grid size-6 place-items-center rounded-full bg-muted text-[10px] font-semibold">
                  {currentInitials}
                </span>
                <span className="hidden max-w-32 truncate sm:inline">
                  {user?.display_name ?? "Account"}
                </span>
              </summary>
              <div className="absolute top-11 right-0 z-30 w-64 origin-top-right rounded-xl border bg-popover p-3 text-popover-foreground shadow-lg">
                <p className="truncate text-sm font-semibold">
                  {user?.display_name}
                </p>
                <p className="mb-3 truncate text-xs text-muted-foreground">
                  {user?.email}
                </p>
                <NavLink
                  to="/settings"
                  className="block rounded-md px-2.5 py-2 text-sm hover:bg-muted"
                >
                  Account settings
                </NavLink>
                {signOutError && (
                  <p
                    role="alert"
                    className="px-2.5 py-2 text-xs text-destructive"
                  >
                    {signOutError}
                  </p>
                )}
                <button
                  type="button"
                  disabled={signOutBusy}
                  onClick={() => void handleSignOut()}
                  className="mt-1 w-full rounded-md px-2.5 py-2 text-left text-sm text-destructive hover:bg-destructive/5 disabled:opacity-50"
                >
                  {signOutBusy ? "Signing out…" : "Sign out"}
                </button>
              </div>
            </details>
          </div>
        </header>

        <nav
          aria-label="Mobile navigation"
          className="flex gap-1 overflow-x-auto border-b bg-background px-3 py-2 lg:hidden"
        >
          {[...primaryNavigation, settingsNavigation].map(
            ({ label, to, icon: Icon, end, description }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                title={description}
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
            )
          )}
        </nav>

        <main className="mx-auto w-full max-w-7xl p-5 md:p-8">
          <div key={location.pathname} className="page-enter">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
