import { expect, test } from "@playwright/test";

test("changing conversations discards a late poll and leaving the assistant stops polling", async ({ page }, info) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => { if (message.type() === "error") errors.push(message.text()); });
  const now = new Date().toISOString();
  const items = ["進行中", "先前報告"].map((title, index) => ({
    title, id: String(index), demo: false, created_at: now, updated_at: now,
  }));
  const counts = [0, 0];
  let release!: () => void;
  const delayed = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/api/assistant/conversations**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/conversations")) return route.fulfill({ json: { items } });
    const index = Number(path.split("/").pop());
    counts[index]++;
    const late = index === 0 && counts[index] > 1;
    if (late) await delayed;
    const message = {
      role: "assistant", created_at: now, response_kind: "analysis",
      followups: [], error: null, activity: [], board: null,
    };
    const messages = [{
      ...message, id: "task", status: late ? "completed" : "planning", response_kind: late ? "answer" : "pending",
      content: late ? "過期回覆" : index === 0 ? "正在查詢北池" : "正在查詢南池",
    }];
    const previous = {
      ...message, id: "report", status: "completed", content: "已完成上一份報告",
      board: {
        id: "legacy", title: "舊版分析", demo: false, query: { periods: [], ponds: [] },
        charts: [{ description: "舊版圖表摘要" }], warnings: [], sources: [], total_jobs: 1, total_tracks: 3,
      },
    };
    await route.fulfill({ json: { ...items[index], messages: index ? [previous, ...messages] : messages } });
  });

  if (info.project.name === "login") {
    await page.goto("/login?next=%2Fassistant");
    await page.getByLabel("使用者名稱").fill("observer");
    await page.getByLabel("密碼", { exact: true }).fill("fixture-password");
    await page.getByRole("button", { name: "登入", exact: true }).click();
    await expect(page).toHaveURL(/\/assistant$/);
  } else {
    await page.goto("/assistant");
  }
  const select = async (name: string) => {
    await page.getByLabel("對話記錄", { exact: true }).click();
    await page.getByRole("button", { name, exact: true }).click();
  };
  // The native details element is clickable before React has hydrated the page.
  await expect(page.getByRole("button", { name: "開啟新對話" })).toBeEnabled();
  await page.clock.install();
  try {
    await select(items[0].title);
    await expect(page.getByText("正在查詢北池")).toBeVisible();
    await page.clock.fastForward(2000);
    await expect.poll(() => counts[0]).toBe(2);
    await select(items[1].title);
    await expect(page.getByText("正在查詢南池")).toBeVisible();
  } finally {
    release();
  }
  await page.clock.fastForward(2000);
  await expect.poll(() => counts[1]).toBeGreaterThan(1);
  await expect(page.getByText("過期回覆")).toHaveCount(0);
  await expect(page.getByText("舊版圖表摘要")).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  const tabs = page.getByRole("group", { name: "分析頁面區域" });
  await tabs.getByRole("button", { name: /圖表/ }).click();
  await expect(page.getByText("舊版圖表摘要")).toBeVisible();
  await tabs.getByRole("button", { name: "對話" }).click();
  await expect(page.getByText("正在查詢南池")).toBeVisible();
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.getByRole("navigation").getByRole("link", { name: "影片記錄" }).click();
  await expect(page.locator(".ai-chat")).toHaveCount(0);
  const sent = counts.slice();
  await page.clock.fastForward(5000);
  await page.waitForLoadState("networkidle");
  expect(counts).toEqual(sent);
  expect(errors).toEqual([]);
});
