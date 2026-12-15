# McCarthy AI frontend

The frontend is a React single-page application built with Vite. It uses the FastAPI backend as
the source of truth for API contracts.

## Requirements

- Node.js 24 LTS (Node 22.22 or newer is the minimum supported by the selected router)
- npm
- The repository's Python environment managed by `uv` for OpenAPI type generation

## Development

From this directory:

```powershell
npm ci
npm run dev
```

Vite listens on `http://127.0.0.1:5173`. Requests under `/api` are proxied to the local FastAPI
service at `http://127.0.0.1:8000`.

## API types

Generate TypeScript definitions from the FastAPI app factory:

```powershell
npm run api:types
npm run api:types:check
```

The check exports the current OpenAPI document from the backend source and compares the generated
types with `src/lib/api/schema.d.ts`. It does not require the Docker API service to be running.

## Verification

```powershell
npm run lint
npm run typecheck
npm test
npm run api:types:check
npm run build
```

Run the browser smoke test after installing the Playwright Chromium browser:

```powershell
npx playwright install chromium
npm run test:e2e
```
