import { createBrowserRouter } from "react-router"
import { RouterProvider } from "react-router/dom"

import { AppShell } from "@/components/layout/app-shell"
import { DashboardPage } from "@/features/dashboard/dashboard-page"
import { SectionPage } from "@/features/shared/section-page"

function RouteErrorPage() {
  return (
    <main className="grid min-h-svh place-items-center p-6">
      <div className="max-w-md text-center">
        <p className="text-sm font-medium text-muted-foreground">McCarthy AI</p>
        <h1 className="mt-2 text-2xl font-semibold">
          This page could not be loaded
        </h1>
        <p className="mt-2 text-sm text-muted-foreground">
          Try refreshing the page. If the problem continues, check the
          application logs.
        </p>
      </div>
    </main>
  )
}

const router = createBrowserRouter([
  {
    path: "/",
    element: <AppShell />,
    errorElement: <RouteErrorPage />,
    children: [
      { index: true, element: <DashboardPage /> },
      {
        path: "datasets",
        element: (
          <SectionPage
            title="Datasets"
            description="Upload, inspect, and manage the datasets used in your experiments."
          />
        ),
      },
      {
        path: "experiments",
        element: (
          <SectionPage
            title="Experiments"
            description="Configure preprocessing, choose an algorithm, and train models."
          />
        ),
      },
      {
        path: "models",
        element: (
          <SectionPage
            title="Models"
            description="Review registered model versions and their evaluation results."
          />
        ),
      },
      {
        path: "deployments",
        element: (
          <SectionPage
            title="Deployments"
            description="Manage model deployments and the prediction APIs they expose."
          />
        ),
      },
      {
        path: "settings",
        element: (
          <SectionPage
            title="Settings"
            description="Manage your account and workspace preferences."
          />
        ),
      },
      {
        path: "*",
        element: (
          <SectionPage
            title="Page not found"
            description="The page you requested does not exist in this workspace."
          />
        ),
      },
    ],
  },
])

export function AppRouter() {
  return <RouterProvider router={router} />
}
