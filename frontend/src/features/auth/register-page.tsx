import { useState, type FormEvent } from "react"
import { Eye, EyeOff, LoaderCircle } from "lucide-react"
import { Link, useLocation, useNavigate } from "react-router"

import { Button } from "@/components/ui/button"
import {
  ApiError,
  CsrfRetryRequiredError,
  registerAccount,
} from "@/features/auth/auth-api"
import {
  AuthShell,
  authInputClassName,
  authLabelClassName,
  FormAlert,
} from "@/features/auth/auth-shell"

function passwordLength(value: string) {
  return [...value.normalize("NFC")].length
}

function registrationError(error: unknown) {
  if (error instanceof CsrfRetryRequiredError) return error.message
  if (error instanceof ApiError) {
    if (error.status === 429)
      return "Too many account-creation attempts. Please try again later."
    if (error.status === 503)
      return "Account creation is temporarily unavailable. Please try again shortly."
    return error.message
  }
  return error instanceof Error
    ? error.message
    : "We could not create your account. Please try again."
}

export function RegisterPage() {
  const location = useLocation()
  const navigate = useNavigate()
  const [displayName, setDisplayName] = useState("")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [confirmPassword, setConfirmPassword] = useState("")
  const [showPassword, setShowPassword] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)

    const normalizedEmail = email.trim().toLowerCase()
    const normalizedName = displayName.trim()
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(normalizedEmail)) {
      setError("Enter a valid email address.")
      return
    }
    const nameLength = [...normalizedName].length
    if (nameLength < 4 || nameLength > 50) {
      setError("Display name must contain 4 to 50 characters.")
      return
    }
    const length = passwordLength(password)
    if (length < 15 || length > 128) {
      setError("Password must contain 15 to 128 characters.")
      return
    }
    if (password !== confirmPassword) {
      setError("The passwords do not match.")
      return
    }

    setSubmitting(true)
    try {
      await registerAccount({
        email: normalizedEmail,
        display_name: normalizedName,
        password,
      })
      const loginParams = new URLSearchParams(location.search)
      loginParams.delete("registered")
      loginParams.delete("expired")
      loginParams.delete("passwordChanged")
      loginParams.set("registered", "1")
      navigate(`/login?${loginParams.toString()}`, { replace: true })
    } catch (caught) {
      setError(registrationError(caught))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthShell
      title="Create your account"
      description="Set up your account to start building and managing machine learning projects."
      footer={
        <>
          Already have an account?{" "}
          <Link
            className="font-medium text-foreground underline-offset-4 hover:underline"
            to={`/login${location.search}`}
          >
            Sign in
          </Link>
        </>
      }
    >
      <div className="space-y-4">
        {error && <FormAlert>{error}</FormAlert>}
        <form className="space-y-4" onSubmit={handleSubmit} noValidate>
          <div>
            <label className={authLabelClassName} htmlFor="register-name">
              Display name
            </label>
            <input
              id="register-name"
              className={authInputClassName}
              type="text"
              autoComplete="name"
              maxLength={50}
              placeholder="Your name"
              value={displayName}
              onChange={(event) => setDisplayName(event.target.value)}
              required
            />
            <p className="mt-1 text-xs text-muted-foreground">
              4–50 characters
            </p>
          </div>

          <div>
            <label className={authLabelClassName} htmlFor="register-email">
              Email address
            </label>
            <input
              id="register-email"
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
            <label className={authLabelClassName} htmlFor="register-password">
              Password
            </label>
            <div className="relative">
              <input
                id="register-password"
                className={`${authInputClassName} pr-11`}
                type={showPassword ? "text" : "password"}
                autoComplete="new-password"
                placeholder="At least 15 characters"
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
            <p className="mt-1 text-xs text-muted-foreground">
              15–128 characters. Spaces and Unicode are supported.
            </p>
          </div>

          <div>
            <label
              className={authLabelClassName}
              htmlFor="register-confirm-password"
            >
              Confirm password
            </label>
            <input
              id="register-confirm-password"
              className={authInputClassName}
              type={showPassword ? "text" : "password"}
              autoComplete="new-password"
              placeholder="Enter your password again"
              value={confirmPassword}
              onChange={(event) => setConfirmPassword(event.target.value)}
              required
            />
          </div>

          <Button className="h-10 w-full" type="submit" disabled={submitting}>
            {submitting && <LoaderCircle className="size-4 animate-spin" />}
            {submitting ? "Creating account…" : "Create account"}
          </Button>
        </form>
        <p className="text-xs leading-5 text-muted-foreground">
          Account creation does not sign you in. You will continue to the
          sign-in page afterward.
        </p>
      </div>
    </AuthShell>
  )
}
