import { createBrowserRouter } from "react-router"
import { RouterProvider } from "react-router/dom"

import { AppShell } from "@/components/layout/app-shell"
import { DashboardPage } from "@/features/dashboard/dashboard-page"
import { DatasetDetailPage } from "@/features/datasets/dataset-detail-page"
import { DatasetLibraryPage } from "@/features/datasets/dataset-library-page"
import { LoginPage } from "@/features/auth/login-page"
import {
  PublicOnly,
  RequireAuth,
  SessionExpiryMonitor,
} from "@/features/auth/auth-session"
import { RegisterPage } from "@/features/auth/register-page"
import { SettingsPage } from "@/features/auth/settings-page"
import { ExperimentWizardPage } from "@/features/experiments/experiment-wizard-page"
import { ExperimentComparisonPage } from "@/features/experiments/experiment-comparison-page"
import { ExperimentsPage } from "@/features/experiments/experiments-page"
import { TrainingJobPage } from "@/features/training/training-job-page"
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
    path: "/login",
    element: (
      <PublicOnly>
        <LoginPage />
      </PublicOnly>
    ),
    errorElement: <RouteErrorPage />,
  },
  {
    path: "/register",
    element: (
      <PublicOnly>
        <RegisterPage />
      </PublicOnly>
    ),
    errorElement: <RouteErrorPage />,
  },
  {
    path: "/",
    element: <RequireAuth />,
    errorElement: <RouteErrorPage />,
    children: [
      {
        element: <AppShell />,
        children: [
          { index: true, element: <DashboardPage /> },
          { path: "datasets", element: <DatasetLibraryPage /> },
          { path: "datasets/:datasetId", element: <DatasetDetailPage /> },
          { path: "experiments/new", element: <ExperimentWizardPage /> },
          {
            path: "experiments/compare",
            element: <ExperimentComparisonPage />,
          },
          { path: "training-jobs/:jobId", element: <TrainingJobPage /> },
          {
            path: "experiments",
            element: <ExperimentsPage />,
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
          { path: "settings", element: <SettingsPage /> },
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
    ],
  },
])

export function AppRouter() {
  return (
    <>
      <SessionExpiryMonitor />
      <RouterProvider router={router} />
    </>
  )
}
