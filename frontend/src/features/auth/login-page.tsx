import { useState, type FormEvent } from "react"
import { Eye, EyeOff, LoaderCircle } from "lucide-react"
import { Link, useLocation, useNavigate } from "react-router"
import { useQueryClient } from "@tanstack/react-query"

import { Button } from "@/components/ui/button"
import {
  ApiError,
  CsrfRetryRequiredError,
  loginAccount,
} from "@/features/auth/auth-api"
import {
  AuthShell,
  authInputClassName,
  authLabelClassName,
  FormAlert,
} from "@/features/auth/auth-shell"
import {
  clearSessionExpiredState,
  currentUserQueryKey,
  safeReturnPath,
} from "@/features/auth/auth-session"

function messageForLoginError(error: unknown) {
  if (error instanceof CsrfRetryRequiredError) return error.message
  if (error instanceof ApiError) {
    if (error.status === 429)
      return "Too many sign-in attempts. Please wait before trying again."
    if (error.status === 503)
      return "Sign-in is temporarily unavailable. Please try again shortly."
    return error.message
  }
  return error instanceof Error
    ? error.message
    : "We could not sign you in. Please try again."
}

export function LoginPage() {
  const location = useLocation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const params = new URLSearchParams(location.search)
  const returnTo = safeReturnPath(params.get("returnTo"))
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [rememberMe, setRememberMe] = useState(false)
  const [showPassword, setShowPassword] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)

    const normalizedEmail = email.trim().toLowerCase()
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(normalizedEmail)) {
      setError("Enter a valid email address.")
      return
    }
    if (!password) {
      setError("Enter your password.")
      return
    }

    setSubmitting(true)
    try {
      const user = await loginAccount({
        email: normalizedEmail,
        password,
        remember_me: rememberMe,
      })
      clearSessionExpiredState()
      queryClient.setQueryData(currentUserQueryKey, user)
      navigate(returnTo, { replace: true })
    } catch (caught) {
      setError(messageForLoginError(caught))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthShell
      title="Welcome back"
      description="Sign in to continue to your machine learning workspace."
      footer={
        <>
          New to McCarthy AI?{" "}
          <Link
            className="font-medium text-foreground underline-offset-4 hover:underline"
            to={`/register${location.search}`}
          >
            Create an account
          </Link>
        </>
      }
    >
      <div className="space-y-4">
        {params.get("registered") === "1" && (
          <FormAlert tone="success">
            If this email address was available, account setup is complete.
            Continue to sign in.
          </FormAlert>
        )}
        {params.get("expired") === "1" && (
          <FormAlert tone="info">
            Your session has ended. Sign in again to continue.
          </FormAlert>
        )}
        {params.get("passwordChanged") === "1" && (
          <FormAlert tone="success">
            Your password has been changed. Sign in with your new password.
          </FormAlert>
        )}
        {error && <FormAlert>{error}</FormAlert>}

        <form className="space-y-4" onSubmit={handleSubmit} noValidate>
          <div>
            <label className={authLabelClassName} htmlFor="login-email">
              Email address
            </label>
            <input
              id="login-email"
              className={authInputClassName}
              type="email"
              autoComplete="email"
              autoCapitalize="none"
              spellCheck={false}
              placeholder="you@example.com"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              required
            />
          </div>

          <div>
            <label className={authLabelClassName} htmlFor="login-password">
              Password
            </label>
            <div className="relative">
              <input
                id="login-password"
                className={`${authInputClassName} pr-11`}
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                placeholder="Enter your password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                required
              />
              <button
                type="button"
                className="absolute inset-y-0 right-0 grid w-10 place-items-center text-muted-foreground hover:text-foreground"
                aria-label={showPassword ? "Hide password" : "Show password"}
                onClick={() => setShowPassword((visible) => !visible)}
              >
                {showPassword ? (
                  <EyeOff className="size-4" />
                ) : (
                  <Eye className="size-4" />
                )}
              </button>
            </div>
          </div>

          <label className="flex items-center gap-2 text-sm text-muted-foreground">
            <input
              type="checkbox"
              className="size-4 rounded border-input accent-primary"
              checked={rememberMe}
              onChange={(event) => setRememberMe(event.target.checked)}
            />
            Remember me for up to 15 days
          </label>

          <Button className="h-10 w-full" type="submit" disabled={submitting}>
            {submitting && <LoaderCircle className="size-4 animate-spin" />}
            {submitting ? "Signing in…" : "Sign in"}
          </Button>
        </form>
      </div>
    </AuthShell>
  )
}
