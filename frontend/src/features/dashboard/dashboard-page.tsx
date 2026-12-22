import {
  ArrowUpRight,
  Database,
  FlaskConical,
  PackageCheck,
  Plus,
} from "lucide-react"
import { Link } from "react-router"

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Button } from "@/components/ui/button"

const workspaceAreas = [
  {
    title: "Datasets",
    description: "Your uploaded data will appear here.",
    icon: Database,
  },
  {
    title: "Experiments",
    description: "Track preprocessing and training runs.",
    icon: FlaskConical,
  },
  {
    title: "Registered models",
    description: "Review evaluated model versions.",
    icon: PackageCheck,
  },
]

export function DashboardPage() {
  return (
    <div className="space-y-8">
      <section className="space-y-2">
        <p className="text-sm font-medium text-primary">Workspace overview</p>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2
              title="Explore datasets, prepare experiments, train models and manage deployments from one workspace."
              className="w-fit cursor-help text-3xl font-semibold tracking-tight decoration-dotted underline-offset-4 hover:underline"
            >
              Build something intelligent.
            </h2>
          </div>
          <Button asChild>
            <Link to="/experiments/new">
              <Plus aria-hidden="true" /> Create New Project
            </Link>
          </Button>
        </div>
      </section>

      <section
        aria-label="Workspace areas"
        className="grid gap-4 md:grid-cols-3"
      >
        {workspaceAreas.map(({ title, description, icon: Icon }) => (
          <Card key={title}>
            <CardHeader className="flex flex-row items-start justify-between space-y-0">
              <div className="space-y-1">
                <CardDescription title={description} className="cursor-help">
                  {title}
                </CardDescription>
                <CardTitle className="text-2xl">—</CardTitle>
              </div>
              <div className="grid size-9 place-items-center rounded-lg bg-muted text-muted-foreground">
                <Icon className="size-4" aria-hidden="true" />
              </div>
            </CardHeader>
          </Card>
        ))}
      </section>

      <section className="grid gap-4 lg:grid-cols-[1.3fr_0.7fr]">
        <Card>
          <CardHeader>
            <CardTitle
              title="The workflow is designed to take you from raw data to a deployable model."
              className="cursor-help"
            >
              Start with a dataset
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ol className="grid gap-4 sm:grid-cols-2">
              {[
                ["01", "Upload", "Bring in a CSV, XLSX, or XLS dataset."],
                [
                  "02",
                  "Explore",
                  "Inspect columns, distributions, and data quality.",
                ],
                [
                  "03",
                  "Prepare",
                  "Choose a target and configure preprocessing.",
                ],
                ["04", "Train", "Run an experiment and evaluate its results."],
              ].map(([number, title, description]) => (
                <li key={number} className="flex gap-3">
                  <span className="mt-0.5 font-mono text-xs text-muted-foreground">
                    {number}
                  </span>
                  <div className="space-y-1">
                    <p
                      title={description}
                      className="w-fit cursor-help text-sm font-medium decoration-dotted underline-offset-4 hover:underline"
                    >
                      {title}
                    </p>
                  </div>
                </li>
              ))}
            </ol>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle
              title="Your experiment preparation is available now; saved runs and model results will appear as later workflows are completed."
              className="flex cursor-help items-center gap-2"
            >
              Your workspace is ready
              <ArrowUpRight
                className="size-4 text-muted-foreground"
                aria-hidden="true"
              />
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="rounded-lg border border-dashed bg-muted/30 p-4">
              <p className="text-sm font-medium">Nothing to show yet</p>
              <p className="mt-1 text-xs leading-5 text-muted-foreground">
                Your recent activity and saved experiment summaries will appear
                here as you build your workspace.
              </p>
            </div>
          </CardContent>
        </Card>
      </section>
    </div>
  )
}
