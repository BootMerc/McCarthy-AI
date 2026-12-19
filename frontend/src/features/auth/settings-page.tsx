import { useState, type FormEvent } from "react"
import { LoaderCircle, ShieldCheck, UserRound } from "lucide-react"
import { useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "react-router"

import { Button } from "@/components/ui/button"
import {
  ApiError,
  changeAccountPassword,
  logoutEverywhere,
  updateDisplayName,
} from "@/features/auth/auth-api"
import {
  authInputClassName,
  authLabelClassName,
  FormAlert,
} from "@/features/auth/auth-shell"
import { useCurrentUser } from "@/features/auth/auth-session"

function getErrorMessage(error: unknown) {
  if (error instanceof ApiError && error.status === 429) {
    return "Too many attempts. Please wait before trying again."
  }
  return error instanceof Error
    ? error.message
    : "The request could not be completed."
}

function passwordLength(value: string) {
  return [...value.normalize("NFC")].length
}

export function SettingsPage() {
  const { data: user } = useCurrentUser()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [displayName, setDisplayName] = useState(user?.display_name ?? "")
  const [profileBusy, setProfileBusy] = useState(false)
  const [profileMessage, setProfileMessage] = useState<string | null>(null)
  const [profileError, setProfileError] = useState<string | null>(null)
  const [currentPassword, setCurrentPassword] = useState("")
  const [newPassword, setNewPassword] = useState("")
  const [confirmPassword, setConfirmPassword] = useState("")
  const [passwordBusy, setPasswordBusy] = useState(false)
  const [passwordError, setPasswordError] = useState<string | null>(null)
  const [sessionsBusy, setSessionsBusy] = useState(false)
  const [sessionsError, setSessionsError] = useState<string | null>(null)

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setProfileError(null)
    setProfileMessage(null)
    const normalizedName = displayName.trim()
    const length = [...normalizedName].length
    if (length < 4 || length > 50) {
      setProfileError("Display name must contain 4 to 50 characters.")
      return
    }

    setProfileBusy(true)
    try {
      const updated = await updateDisplayName(normalizedName)
      queryClient.setQueryData(["auth", "current-user"], updated)
      setDisplayName(updated.display_name)
      setProfileMessage("Your display name has been updated.")
    } catch (error) {
      setProfileError(getErrorMessage(error))
    } finally {
      setProfileBusy(false)
    }
  }

  async function savePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPasswordError(null)
    const length = passwordLength(newPassword)
    if (length < 15 || length > 128) {
      setPasswordError("New password must contain 15 to 128 characters.")
      return
    }
    if (newPassword !== confirmPassword) {
      setPasswordError("The new passwords do not match.")
      return
    }

    setPasswordBusy(true)
    try {
      await changeAccountPassword({
        current_password: currentPassword,
        new_password: newPassword,
      })
      queryClient.clear()
      navigate("/login?passwordChanged=1", { replace: true })
    } catch (error) {
      setPasswordError(getErrorMessage(error))
    } finally {
      setPasswordBusy(false)
    }
  }

  async function signOutEverywhere() {
    setSessionsError(null)
    setSessionsBusy(true)
    try {
      await logoutEverywhere()
      queryClient.clear()
      navigate("/login", { replace: true })
    } catch (error) {
      setSessionsError(getErrorMessage(error))
    } finally {
      setSessionsBusy(false)
    }
  }

  if (!user) return null

  return (
    <div className="space-y-7">
      <section className="space-y-2">
        <p className="text-sm font-medium text-primary">Account</p>
        <h2 className="text-3xl font-semibold tracking-tight">Settings</h2>
        <p className="text-sm text-muted-foreground">
          Manage your profile and account security.
        </p>
      </section>

      <section className="grid gap-5 xl:grid-cols-[1fr_1fr]">
        <div className="rounded-xl border bg-card/75 p-5 shadow-sm">
          <div className="mb-5 flex items-center gap-3">
            <div className="grid size-9 place-items-center rounded-lg bg-muted text-muted-foreground">
              <UserRound className="size-4" aria-hidden="true" />
            </div>
            <div>
              <h3 className="font-semibold">Profile</h3>
              <p className="text-xs text-muted-foreground">
                Your account details
              </p>
            </div>
          </div>

          <form className="space-y-4" onSubmit={saveProfile}>
            <div>
              <label
                className={authLabelClassName}
                htmlFor="settings-display-name"
              >
                Display name
              </label>
              <input
                id="settings-display-name"
                className={authInputClassName}
                value={displayName}
                onChange={(event) => setDisplayName(event.target.value)}
                maxLength={50}
                autoComplete="name"
              />
            </div>
            <div>
              <label className={authLabelClassName} htmlFor="settings-email">
                Email address
              </label>
              <input
                id="settings-email"
                className={`${authInputClassName} bg-muted/60 text-muted-foreground`}
                value={user.email}
                readOnly
                aria-readonly="true"
              />
              <p className="mt-1 text-xs text-muted-foreground">
                Email changes are not available yet.
              </p>
            </div>
            {profileMessage && (
              <FormAlert tone="success">{profileMessage}</FormAlert>
            )}
            {profileError && <FormAlert>{profileError}</FormAlert>}
            <Button type="submit" disabled={profileBusy}>
              {profileBusy && <LoaderCircle className="size-4 animate-spin" />}
              Save profile
            </Button>
          </form>
        </div>

        <div className="rounded-xl border bg-card/75 p-5 shadow-sm">
          <div className="mb-5 flex items-center gap-3">
            <div className="grid size-9 place-items-center rounded-lg bg-muted text-muted-foreground">
              <ShieldCheck className="size-4" aria-hidden="true" />
            </div>
            <div>
              <h3 className="font-semibold">Change password</h3>
              <p className="text-xs text-muted-foreground">
                All active sessions will be signed out.
              </p>
            </div>
          </div>

          <form className="space-y-4" onSubmit={savePassword}>
            <div>
              <label className={authLabelClassName} htmlFor="current-password">
                Current password
              </label>
              <input
                id="current-password"
                className={authInputClassName}
                type="password"
                autoComplete="current-password"
                value={currentPassword}
                onChange={(event) => setCurrentPassword(event.target.value)}
                required
              />
            </div>
            <div>
              <label className={authLabelClassName} htmlFor="new-password">
                New password
              </label>
              <input
                id="new-password"
                className={authInputClassName}
                type="password"
                autoComplete="new-password"
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
                required
              />
              <p className="mt-1 text-xs text-muted-foreground">
                15–128 characters after Unicode normalization.
              </p>
            </div>
            <div>
              <label
                className={authLabelClassName}
                htmlFor="confirm-new-password"
              >
                Confirm new password
              </label>
              <input
                id="confirm-new-password"
                className={authInputClassName}
                type="password"
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
                required
              />
            </div>
            {passwordError && <FormAlert>{passwordError}</FormAlert>}
            <Button type="submit" disabled={passwordBusy}>
              {passwordBusy && <LoaderCircle className="size-4 animate-spin" />}
              Change password
            </Button>
          </form>
        </div>
      </section>

      <section className="rounded-xl border border-destructive/20 bg-card/75 p-5 shadow-sm">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="max-w-xl">
            <h3 className="font-semibold">Sign out everywhere</h3>
            <p className="mt-1 text-sm leading-6 text-muted-foreground">
              Revoke every active session for this account, including this
              browser. You will need to sign in again.
            </p>
            {sessionsError && (
              <div className="mt-3">
                <FormAlert>{sessionsError}</FormAlert>
              </div>
            )}
          </div>
          <Button
            variant="destructive"
            onClick={signOutEverywhere}
            disabled={sessionsBusy}
          >
            {sessionsBusy && <LoaderCircle className="size-4 animate-spin" />}
            Sign out everywhere
          </Button>
        </div>
      </section>
    </div>
  )
}
