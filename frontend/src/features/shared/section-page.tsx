import { Construction } from "lucide-react"

import { Card, CardContent } from "@/components/ui/card"

type SectionPageProps = {
  title: string
  description: string
}

export function SectionPage({ title, description }: SectionPageProps) {
  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <h2 className="text-3xl font-semibold tracking-tight">{title}</h2>
        <p className="max-w-2xl text-sm leading-6 text-muted-foreground">
          {description}
        </p>
      </div>
      <Card className="shadow-none">
        <CardContent className="flex min-h-64 flex-col items-center justify-center px-6 text-center">
          <div className="grid size-12 place-items-center rounded-xl bg-muted text-muted-foreground">
            <Construction className="size-5" aria-hidden="true" />
          </div>
          <h3 className="mt-4 text-base font-semibold">
            This area is not implemented yet
          </h3>
          <p className="mt-1 max-w-md text-sm leading-6 text-muted-foreground">
            This route is part of the application skeleton. Its workflows will
            be implemented in the corresponding backend and product phases.
          </p>
        </CardContent>
      </Card>
    </div>
  )
}
