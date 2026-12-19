let csrfToken: string | null = null

export function getCsrfToken() {
  return csrfToken
}

export function setCsrfToken(value: string) {
  csrfToken = value
}

export function clearCsrfToken() {
  csrfToken = null
}
