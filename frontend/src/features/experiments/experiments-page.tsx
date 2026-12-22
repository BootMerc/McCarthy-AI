import { ArrowRight, FlaskConical, Plus } from "lucide-react"
import { Link } from "react-router"

import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"

export function ExperimentsPage() {
  return (
    <div className="space-y-7">
      <section className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-2">
          <p className="text-sm font-medium text-primary">Model workspace</p>
          <h2 className="text-3xl font-semibold tracking-tight">Experiments</h2>
          <p className="max-w-2xl text-sm leading-6 text-muted-foreground">
            Prepare a dataset and define the prediction task before configuring
            features and preprocessing.
          </p>
        </div>
        <Button asChild>
          <Link to="/experiments/new">
            <Plus aria-hidden="true" /> Create New Project
          </Link>
        </Button>
      </section>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-3">
            <div className="grid size-10 place-items-center rounded-xl bg-muted text-muted-foreground">
              <FlaskConical className="size-5" aria-hidden="true" />
            </div>
            <div className="space-y-1">
              <CardTitle>No experiments yet</CardTitle>
              <CardDescription>
                Start with a ready dataset version and choose what you want to
                predict.
              </CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <Button asChild variant="outline">
            <Link to="/experiments/new">
              Set up your first experiment <ArrowRight aria-hidden="true" />
            </Link>
          </Button>
        </CardContent>
      </Card>
    </div>
  )
}
