import type { ReactNode } from "react"

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
} from "@/components/ui/card"

export function AuthShell({
  title,
  description,
  children,
  footer,
}: {
  title: string
  description: string
  children: ReactNode
  footer: ReactNode
}) {
  return (
    <main className="relative isolate grid min-h-svh place-items-center overflow-hidden bg-muted/30 px-4 py-10">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,var(--color-muted),transparent_60%)]" />
      <div className="relative w-full max-w-md">
        <div className="mb-7 flex items-center justify-center gap-3">
          <div
            role="img"
            aria-label="McCarthy AI"
            className="size-10 shrink-0 overflow-hidden rounded-xl shadow-sm"
          >
            <img src="/favicon.svg" alt="" className="size-full" />
          </div>
          <div>
            <p className="text-sm font-semibold tracking-tight">McCarthy AI</p>
            <p className="text-xs text-muted-foreground">
              Your machine learning workspace
            </p>
          </div>
        </div>
        <Card className="gap-0 py-0 shadow-lg shadow-foreground/5">
          <CardHeader className="px-6 pt-6 pb-5">
            <h1 className="font-heading text-2xl font-semibold tracking-tight">
              {title}
            </h1>
            <CardDescription className="leading-6">
              {description}
            </CardDescription>
          </CardHeader>
          <CardContent className="px-6 pb-6">{children}</CardContent>
        </Card>
        <div className="mt-5 text-center text-sm text-muted-foreground">
          {footer}
        </div>
      </div>
    </main>
  )
}

export const authInputClassName =
  "h-10 w-full rounded-lg border bg-background px-3 text-sm shadow-xs outline-none transition focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20 placeholder:text-muted-foreground/70 disabled:cursor-not-allowed disabled:opacity-60"

export const authLabelClassName = "mb-1.5 block text-sm font-medium"

export function FormAlert({
  children,
  tone = "error",
}: {
  children: ReactNode
  tone?: "error" | "success" | "info"
}) {
  const style =
    tone === "error"
      ? "border-destructive/30 bg-destructive/5 text-destructive"
      : tone === "success"
        ? "border-emerald-600/25 bg-emerald-600/5 text-emerald-700 dark:text-emerald-400"
        : "border-border bg-muted/60 text-muted-foreground"

  return (
    <div
      role="status"
      className={`rounded-lg border px-3 py-2.5 text-sm leading-5 ${style}`}
    >
      {children}
    </div>
  )
}
