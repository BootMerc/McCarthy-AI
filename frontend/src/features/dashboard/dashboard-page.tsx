import {
  ArrowUpRight,
  Database,
  FlaskConical,
  PackageCheck,
} from "lucide-react"

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"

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
            <h2 className="text-3xl font-semibold tracking-tight">
              Build something intelligent.
            </h2>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-muted-foreground">
              Explore datasets, prepare experiments, train models, and move
              toward deployment — all from one workspace.
            </p>
          </div>
          <div className="inline-flex items-center gap-2 self-start rounded-full border bg-background px-3 py-1.5 text-xs text-muted-foreground sm:self-auto">
            <span className="size-1.5 rounded-full bg-primary" />
            Foundation workspace
          </div>
        </div>
      </section>

      <section
        aria-label="Workspace areas"
        className="grid gap-4 md:grid-cols-3"
      >
        {workspaceAreas.map(({ title, description, icon: Icon }) => (
          <Card key={title} className="shadow-none">
            <CardHeader className="flex flex-row items-start justify-between space-y-0">
              <div className="space-y-1">
                <CardDescription>{title}</CardDescription>
                <CardTitle className="text-2xl">—</CardTitle>
              </div>
              <div className="grid size-9 place-items-center rounded-lg bg-muted text-muted-foreground">
                <Icon className="size-4" aria-hidden="true" />
              </div>
            </CardHeader>
            <CardContent>
              <p className="text-xs text-muted-foreground">{description}</p>
            </CardContent>
          </Card>
        ))}
      </section>

      <section className="grid gap-4 lg:grid-cols-[1.3fr_0.7fr]">
        <Card className="shadow-none">
          <CardHeader>
            <CardTitle>Start with a dataset</CardTitle>
            <CardDescription>
              The workflow is designed to take you from raw data to a deployable
              model.
            </CardDescription>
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
                    <p className="text-sm font-medium">{title}</p>
                    <p className="text-xs leading-5 text-muted-foreground">
                      {description}
                    </p>
                  </div>
                </li>
              ))}
            </ol>
          </CardContent>
        </Card>

        <Card className="shadow-none">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              Your workspace is ready
              <ArrowUpRight
                className="size-4 text-muted-foreground"
                aria-hidden="true"
              />
            </CardTitle>
            <CardDescription>
              The application foundation is in place. Dataset and model
              workflows will be added in their implementation phases.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="rounded-lg border border-dashed bg-muted/30 p-4">
              <p className="text-sm font-medium">Nothing to show yet</p>
              <p className="mt-1 text-xs leading-5 text-muted-foreground">
                Once dataset ingestion is implemented, your recent activity and
                experiment summaries will appear here.
              </p>
            </div>
          </CardContent>
        </Card>
      </section>
    </div>
  )
}
