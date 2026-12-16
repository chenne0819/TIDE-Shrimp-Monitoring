import { expect, test } from "@playwright/test";
import { execFile } from "node:child_process";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { promisify } from "node:util";

const demoRoutes = [
  ["/", /用影片，\s*記錄蝦隻成長。/],
  ["/dashboard?demo=1", "分析總覽"],
  ["/recordings?demo=1", "影像記錄"],
  ["/upload?demo=1", "新增分析"],
  ["/assistant?demo=1", "AI 分析"],
] as const;

for (const [route, heading] of demoRoutes) {
  test(`visitor can open ${route}`, async ({ page }) => {
    const failures: string[] = [];
    page.on("pageerror", (error) => failures.push(error.message));
    page.on("console", (message) => { if (message.type() === "error") failures.push(message.text()); });
    page.on("requestfailed", (request) => failures.push(`${request.url()} ${request.failure()?.errorText}`));
    page.on("response", (response) => {
      if (response.status() >= 400) failures.push(`${response.status()} ${response.url()}`);
    });
    await page.goto(route);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    if (route === "/dashboard?demo=1") {
      const legend = page.locator(".sex-panel .chart-legend > div");
      await expect(legend.filter({ hasText: "公蝦" }).locator(".legend-key")).toHaveCSS("background-color", "rgb(37, 99, 235)");
      await expect(legend.filter({ hasText: "母蝦" }).locator(".legend-key")).toHaveCSS("background-color", "rgb(22, 163, 74)");
    }
    if (route === "/assistant?demo=1") {
      const ready = process.env.TIDE_E2E_MODE === "login"
        ? page.getByRole("link", { name: "登入工作台" }) : page.locator(".ai-canvas");
      await expect(ready).toBeVisible();
    }
    await page.waitForLoadState("networkidle");
    expect(failures).toEqual([]);
  });
}

test("recordings, filters, track labels, metadata, retries and upload validation", async ({ page }, info) => {
  const authenticated = info.project.name === "login";
  await page.goto("/recordings");
  if (authenticated) {
    await expect(page).toHaveURL(/\/login\?next=%2Frecordings$/);
    await page.getByLabel("使用者名稱").fill("observer");
    await page.getByLabel("密碼", { exact: true }).fill("wrong");
    await page.getByRole("button", { name: "登入", exact: true }).click();
    await expect(page.locator("form").getByRole("alert")).toHaveText("使用者名稱或密碼錯誤。");
    await page.getByLabel("密碼", { exact: true }).fill("fixture-password");
    await page.getByRole("button", { name: "登入", exact: true }).click();
    await expect(page).toHaveURL(/\/recordings$/);
    await expect(page.getByText(/登入身分.*observer/)).toBeVisible();
  }

  await expect(page.locator(".job-table tbody tr")).toHaveCount(3);
  await page.getByLabel("篩選池別").selectOption("北池");
  await expect(page.locator(".job-table tbody tr")).toHaveCount(1);
  await expect(page.getByText("completed.mp4", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "清除篩選" }).click();
  await expect(page.locator(".job-table tbody tr")).toHaveCount(3);
  await page.getByLabel("開始日期", { exact: true }).fill("2000-01-01");
  await page.getByLabel("結束日期", { exact: true }).fill("2000-01-02");
  await expect(page.getByRole("heading", { name: "這個範圍還沒有記錄" })).toBeVisible();
  await page.getByRole("button", { name: "清除篩選" }).click();
  await page.getByText("completed.mp4", { exact: true }).click();
  const tracks = page.locator(".track-table");
  for (const label of ["公蝦", "母蝦", "未判定"]) await expect(tracks.getByText(label, { exact: true })).toBeVisible();
  const downloading = page.waitForEvent("download");
  await page.getByRole("link", { name: "匯出 CSV" }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toMatch(/-tracks\.csv$/);
  expect(await readFile(await download.path(), "utf8")).toBe("track_id,sex\n1,Male\n2,Female\n3,Unknown\n");
  await page.getByText("分析來源與完整輸出", { exact: true }).click();
  await expect(page.locator(".metadata-details pre")).toContainText('"analysis_settings"');
  await expect(page.locator(".metadata-details pre")).toContainText('"max_frames": 24');

  await test.step("upload a clip, process the queue and download the worker output", async () => {
    await page.goto("/upload");
    await page.locator("input[type=file]").setInputFiles(path.join(process.env.TIDE_E2E_DATA!, "sample.mp4"));
    await page.getByRole("button", { name: "開始分析" }).click();
    await expect(page).toHaveURL(/\/recordings\/[0-9a-f-]+$/);
    await expect(page.getByText("影片已收到，等待背景分析")).toBeVisible();
    await promisify(execFile)(process.env.TIDE_BACKEND_PYTHON!, ["-B", "e2e/serve.py", "--worker"], {
      cwd: path.resolve(__dirname, ".."), timeout: 60_000,
    });
    await expect(page.locator(".track-table tbody tr")).toHaveCount(2);
    await expect(page.getByRole("button", { name: "標記結果" })).toBeEnabled();
    const exported = page.waitForEvent("download");
    await page.getByRole("link", { name: "匯出 CSV" }).click();
    expect(await readFile(await (await exported).path(), "utf8")).toContain("1,male,4,80,12,4");
  });

  await page.getByRole("link", { name: "返回影像記錄" }).click();
  await page.getByText("failed.mp4", { exact: true }).click();
  const retry = page.waitForResponse((r) => r.url().endsWith("/retry") && r.request().method() === "POST");
  await page.getByRole("button", { name: "重新分析" }).click();
  expect((await retry).status()).toBe(202);
  await expect(page.getByText("影片已收到，等待背景分析")).toBeVisible();

  await page.getByRole("link", { name: "返回影像記錄" }).click();
  await page.getByText("retired.mp4", { exact: true }).click();
  const retired = page.waitForResponse((r) => r.url().endsWith("/retry") && r.request().method() === "POST");
  await page.getByRole("button", { name: "重新分析" }).click();
  expect((await retired).status()).toBe(409);
  await expect(page.getByText("此分析模式已停用，請重新上傳影片。")).toBeVisible();

  await page.getByRole("navigation").getByRole("link", { name: "新增分析" }).click();
  await page.locator("input[type=file]").setInputFiles({ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("example") });
  await expect(page.getByText("請選擇 MP4、MOV、AVI、MKV、M4V 或 WebM 影片。")).toBeVisible();
  if (authenticated) {
    await page.getByRole("button", { name: "登出" }).click();
    await expect(page.getByRole("heading", { name: "登入分析工作台" })).toBeVisible();
    await page.goto("/upload");
    await expect(page).toHaveURL(/\/login\?next=%2Fupload$/);
  }
});
