import { expect, test } from "@playwright/test"

test("workspace shell and primary navigation load", async ({ page }) => {
  await page.goto("/")

  await expect(
    page.getByRole("heading", { name: "Build something intelligent." })
  ).toBeVisible()
  await expect(
    page.getByRole("navigation", { name: "Main navigation" })
  ).toBeVisible()

  await page.getByRole("link", { name: "Datasets" }).click()
  await expect(
    page
      .getByRole("main")
      .getByRole("heading", { name: "Datasets", exact: true })
  ).toBeVisible()
  await expect(page.getByText("This area is not implemented yet")).toBeVisible()
})
