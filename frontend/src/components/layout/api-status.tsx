import { useQuery } from "@tanstack/react-query"
import { CircleAlert, CircleCheck, CircleDashed } from "lucide-react"

import { apiClient, getReadiness, type ApiClient } from "@/lib/api/client"
import { cn } from "@/lib/utils"

type ApiStatusProps = {
  client?: ApiClient
}

export function ApiStatus({ client = apiClient }: ApiStatusProps) {
  const readiness = useQuery({
    queryKey: ["system", "readiness"],
    queryFn: () => getReadiness(client),
    refetchInterval: 30_000,
    retry: false,
  })

  const status = readiness.isPending
    ? {
        label: "Checking API",
        icon: CircleDashed,
        tone: "text-muted-foreground",
      }
    : readiness.isError
      ? {
          label: "API unavailable",
          icon: CircleAlert,
          tone: "text-destructive",
        }
      : { label: "API connected", icon: CircleCheck, tone: "text-emerald-600" }
  const Icon = status.icon

  return (
    <div
      aria-live="polite"
      className="flex items-center gap-2 rounded-full border bg-background px-3 py-1.5 text-xs font-medium"
    >
      <Icon className={cn("size-3.5", status.tone)} aria-hidden="true" />
      <span>{status.label}</span>
    </div>
  )
}
