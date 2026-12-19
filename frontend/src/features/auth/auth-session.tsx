import { useEffect, type ReactNode } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Navigate, Outlet, useLocation } from "react-router"

import { clearCsrfToken } from "@/lib/api/csrf-token"
import { getCurrentUser } from "@/features/auth/auth-api"

export const currentUserQueryKey = ["auth", "current-user"] as const
let sessionExpired = false

export function clearSessionExpiredState() {
  sessionExpired = false
}

export function useCurrentUser() {
  return useQuery({
    queryKey: currentUserQueryKey,
    queryFn: getCurrentUser,
    staleTime: 30_000,
    retry: false,
  })
}

export function SessionExpiryMonitor() {
  const queryClient = useQueryClient()

  useEffect(() => {
    function handleExpiredSession() {
      sessionExpired = true
      clearCsrfToken()
      queryClient.setQueryData(currentUserQueryKey, null)
    }

    window.addEventListener("mccarthy:session-expired", handleExpiredSession)
    return () => {
      window.removeEventListener(
        "mccarthy:session-expired",
        handleExpiredSession
      )
    }
  }, [queryClient])

  return null
}

function FullPageMessage({
  title,
  message,
}: {
  title: string
  message: string
}) {
  return (
    <main className="grid min-h-svh place-items-center p-6">
      <div className="max-w-md text-center">
        <p className="text-sm font-medium text-muted-foreground">McCarthy AI</p>
        <h1 className="mt-2 text-xl font-semibold">{title}</h1>
        <p className="mt-2 text-sm leading-6 text-muted-foreground">
          {message}
        </p>
      </div>
    </main>
  )
}

export function RequireAuth() {
  const location = useLocation()
  const session = useCurrentUser()
  const returnTo = `${location.pathname}${location.search}${location.hash}`

  if (session.isPending) {
    return (
      <FullPageMessage
        title="Checking your session"
        message="Verifying your account…"
      />
    )
  }

  if (session.isError) {
    return (
      <FullPageMessage
        title="Unable to verify your session"
        message="The authentication service could not be reached. Refresh the page and try again."
      />
    )
  }

  if (!session.data) {
    const search = new URLSearchParams({ returnTo })
    if (sessionExpired) search.set("expired", "1")
    return <Navigate to={`/login?${search.toString()}`} replace />
  }

  return <Outlet />
}

export function PublicOnly({ children }: { children: ReactNode }) {
  const session = useCurrentUser()
  const location = useLocation()

  if (session.isPending) {
    return (
      <FullPageMessage
        title="Loading sign-in"
        message="Checking your account…"
      />
    )
  }

  if (session.isError) {
    return (
      <FullPageMessage
        title="Unable to reach the authentication service"
        message="Check that the API is running, then refresh this page."
      />
    )
  }

  if (session.data) {
    const params = new URLSearchParams(location.search)
    return <Navigate to={safeReturnPath(params.get("returnTo"))} replace />
  }

  return <>{children}</>
}

export function safeReturnPath(candidate: string | null): string {
  if (!candidate || !candidate.startsWith("/") || candidate.startsWith("//")) {
    return "/"
  }
  if (candidate.includes("\\")) return "/"

  try {
    const destination = new URL(candidate, window.location.origin)
    if (destination.origin !== window.location.origin) return "/"
    if (
      destination.pathname === "/login" ||
      destination.pathname === "/register"
    ) {
      return "/"
    }
    return `${destination.pathname}${destination.search}${destination.hash}`
  } catch {
    return "/"
  }
}
