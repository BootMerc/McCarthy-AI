import { execFileSync } from "node:child_process"
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs"
import { dirname, resolve } from "node:path"
import { fileURLToPath } from "node:url"

import openapiTS, { astToString } from "openapi-typescript"

const frontendDirectory = resolve(dirname(fileURLToPath(import.meta.url)), "..")
const repositoryDirectory = resolve(frontendDirectory, "..")
const outputPath = resolve(frontendDirectory, "src/lib/api/schema.d.ts")
const checkOnly = process.argv.includes("--check")

const pythonSource = [
  "import json",
  "from mccarthy_api.app import create_app",
  "print(json.dumps(create_app().openapi(), separators=(',', ':'))) ",
].join("; ")

let openapiDocument
try {
  const output = execFileSync(
    "uv",
    ["run", "--project", repositoryDirectory, "python", "-c", pythonSource],
    {
      cwd: repositoryDirectory,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "inherit"],
    }
  )
  openapiDocument = JSON.parse(output)
} catch (error) {
  console.error(
    "Could not export the FastAPI OpenAPI schema. Check that uv and the backend environment are available."
  )
  if (error instanceof Error) console.error(error.message)
  process.exit(1)
}

const generatedAst = await openapiTS(openapiDocument)
const generatedTypes = `${astToString(generatedAst).trimEnd()}\n`

if (checkOnly) {
  if (!existsSync(outputPath)) {
    console.error("Generated API types are missing. Run npm run api:types.")
    process.exit(1)
  }

  const currentTypes = readFileSync(outputPath, "utf8")
  if (currentTypes !== generatedTypes) {
    console.error(
      "Generated API types are out of date. Run npm run api:types and review the diff."
    )
    process.exit(1)
  }

  console.log("Generated API types match the FastAPI OpenAPI schema.")
} else {
  mkdirSync(dirname(outputPath), { recursive: true })
  writeFileSync(outputPath, generatedTypes, "utf8")
  console.log("Generated API types at src/lib/api/schema.d.ts.")
}
