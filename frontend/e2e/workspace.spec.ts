import { expect, test } from "@playwright/test"

test("workspace shell and primary navigation load", async ({ page }) => {
  await page.goto("/")

  await expect(
    page.getByRole("heading", { name: "Build something intelligent." })
  ).toBeVisible()
  await expect(
    page.getByRole("navigation", { name: "Main navigation" })
  ).toBeVisible()
  await expect(page.getByRole("link", { name: "Datasets" })).toHaveAttribute(
    "title",
    "Datasets — Upload, inspect and manage data used in your experiments."
  )

  await page.getByRole("button", { name: "Collapse sidebar" }).click()
  await expect(
    page.getByRole("button", { name: "Expand sidebar" })
  ).toBeVisible()
  await expect(
    page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("link", { name: "Datasets" })
  ).toBeVisible()

  await page.reload()
  await expect(
    page.getByRole("button", { name: "Expand sidebar" })
  ).toBeVisible()

  await page.locator('summary[aria-label="System status"]').click()
  await expect(
    page.getByText("Live connection to the McCarthy AI backend.")
  ).toBeVisible()

  await page.getByRole("link", { name: "Datasets" }).click()
  const datasetsHeading = page
    .getByRole("main")
    .getByRole("heading", { name: "Datasets", exact: true })
  await expect(datasetsHeading).toBeVisible()
  await expect(datasetsHeading).toHaveAttribute(
    "title",
    "Upload, inspect, and manage the datasets used in your experiments."
  )
  await expect(page.getByText("This area is not implemented yet")).toBeVisible()
})
