import { expect, test, type Page } from "@playwright/test";

const OWNER = "owner@trailhead.example";
const PASSWORD = process.env.DEMO_OWNER_PASSWORD ?? "trailhead-owner";

async function openDemo(page: Page) {
  await page.goto("/login");
  await page.getByRole("button", { name: "Open the demo" }).click();
  await expect(page).toHaveURL(/\/chat/);
}

async function signInAsOwner(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(OWNER);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/chat/);
}

async function ask(page: Page, question: string) {
  await page.getByLabel("Your question").fill(question);
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText("How this was answered").last()).toBeVisible();
}

test("an answer shows its source with the quoted words marked", async ({ page, isMobile }) => {
  await openDemo(page);
  await ask(page, "Who pays for return shipping if I live in Hawaii?");
  const article = page.getByRole("article");
  await expect(article).toContainText("$9.50");

  const source = page.getByRole("complementary", { name: "Source" });
  if (isMobile) await expect(source).toBeHidden();
  await article.getByRole("button", { name: /Returns Policy/ }).click();
  await expect(source.locator("mark")).toContainText("flat fee of $9.50");

  await source.getByRole("link", { name: "Read the whole document" }).click();
  await expect(page.getByRole("heading", { name: "Returns Policy", level: 1 })).toBeVisible();
  await expect(page.locator("mark")).toBeInViewport();
});

test("the trace lists the agent's steps", async ({ page }) => {
  await openDemo(page);
  // A new wording each run, so the answer doesn't come from the cache.
  await ask(page, `Do gift cards run out after a while? ${Date.now()}`);
  const trace = page.getByTestId("trace");
  await expect(trace.getByText("Search the documents")).toBeHidden();
  await trace.getByText("How this was answered").click();
  await expect(trace.getByText("Search the documents")).toBeVisible();
  await expect(trace.getByText("Tool: search_docs")).toBeVisible();
});

test("an unknown answer leads to a ticket, but only after a yes", async ({ page }) => {
  await openDemo(page);
  await ask(page, "Do zebras enjoy marmalade?");
  await expect(page.getByRole("article")).toContainText("I don't know");
  await page.getByRole("button", { name: "Open a ticket for the team" }).click();
  const ticket = page.getByRole("region", { name: "Support ticket" });
  await expect(ticket).toContainText("Create this ticket?");
  await ticket.getByRole("button", { name: "Create ticket" }).click();
  await expect(ticket).toContainText(/Ticket \d+ created/);
  await expect(ticket.getByRole("button")).toHaveCount(0);
});

test("an owner adds a document and can ask about it", async ({ page }) => {
  // A word of its own, so tests that run at the same time don't touch each other's document.
  const word = `zanzibar${Math.random().toString(36).replace(/[^a-z]/g, "")}`;
  await signInAsOwner(page);
  await page.getByRole("link", { name: "Documents" }).click();
  const title = `Kayak notes ${word}`;
  const text = `# ${title}\n\n## Paddles\nOur ${word} paddle weighs 31 ounces.\n`;
  await page.getByLabel(/Upload a PDF/).setInputFiles({
    name: `kayak-${word}.md`,
    mimeType: "text/markdown",
    buffer: Buffer.from(text),
  });
  const row = page.getByRole("listitem").filter({ hasText: title });
  await expect(row).toContainText("Ready", { timeout: 15_000 });

  await page.getByRole("link", { name: "Ask", exact: true }).click();
  await ask(page, `How much does the ${word} paddle weigh?`);
  await expect(page.getByRole("article")).toContainText("31 ounces");

  await page.getByRole("link", { name: "Documents" }).click();
  await row.getByRole("button", { name: `Delete ${title}` }).click();
  await row.getByRole("button", { name: "Confirm delete" }).click();
  await expect(row).toHaveCount(0);
});

test("a member can't open admin, and every page fits the screen", async ({ page }) => {
  await openDemo(page);
  await expect(page.getByRole("link", { name: "Admin" })).toHaveCount(0);
  await page.goto("/admin");
  await expect(page).toHaveURL(/\/chat/);
  expect((await page.request.get("/api/backend/members")).status()).toBe(403);
  for (const path of ["/chat", "/documents", "/usage"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const extra = await page.evaluate(() => {
      const content = document.getElementById("content")!;
      return content.scrollWidth - content.clientWidth;
    });
    expect(extra, `${path} scrolls sideways`).toBeLessThanOrEqual(0);
  }
});

test("pages need a sign-in", async ({ page }) => {
  await page.goto("/usage");
  await expect(page).toHaveURL(/\/login/);
  expect((await page.request.get("/api/backend/documents")).status()).toBe(401);
});
