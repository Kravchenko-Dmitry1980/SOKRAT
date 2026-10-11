import { randomUUID } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { expect, test } from "@playwright/test";

const editionId = "00000000-0000-4000-8000-000000000851";
const lessonId = "00000000-0000-4000-8000-000000000852";
const exerciseId = "00000000-0000-4000-8000-000000000853";
const mediaId = "00000000-0000-4000-8000-000000000856";

function syntheticPdf(): Buffer {
  const content = "BT /F1 18 Tf 72 700 Td (Synthetic visual reader) Tj ET";
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    `<< /Length ${Buffer.byteLength(content, "ascii")} >>\nstream\n${content}\nendstream`,
  ];
  let output = "%PDF-1.4\n";
  const offsets = [0];
  objects.forEach((object, index) => {
    offsets.push(Buffer.byteLength(output, "ascii"));
    output += `${index + 1} 0 obj\n${object}\nendobj\n`;
  });
  const xrefOffset = Buffer.byteLength(output, "ascii");
  output += `xref\n0 ${offsets.length}\n0000000000 65535 f \n`;
  for (const offset of offsets.slice(1)) {
    output += `${String(offset).padStart(10, "0")} 00000 n \n`;
  }
  return Buffer.from(
    `${output}trailer\n<< /Size ${offsets.length} /Root 1 0 R >>\nstartxref\n${xrefOffset}\n%%EOF\n`,
    "ascii",
  );
}

function syntheticWav(): Buffer {
  const data = Buffer.alloc(8000 * 2);
  const header = Buffer.alloc(44);
  header.write("RIFF", 0, "ascii");
  header.writeUInt32LE(36 + data.length, 4);
  header.write("WAVE", 8, "ascii");
  header.write("fmt ", 12, "ascii");
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20);
  header.writeUInt16LE(1, 22);
  header.writeUInt32LE(8000, 24);
  header.writeUInt32LE(16000, 28);
  header.writeUInt16LE(2, 32);
  header.writeUInt16LE(16, 34);
  header.write("data", 36, "ascii");
  header.writeUInt32LE(data.length, 40);
  return Buffer.concat([header, data]);
}

test("synthetic interface routes stay inside phone, tablet, and desktop viewports", async ({
  page,
}) => {
  const screenshotDirectory = resolve(
    process.cwd(),
    `../../.private/ui-review/t14-${randomUUID()}`,
  );
  await mkdir(screenshotDirectory, { recursive: true });

  await page.route("**/api/v1/**", async (route) => {
    const pathname = new URL(route.request().url()).pathname;
    if (pathname === "/api/v1/books/ai-dentistry") {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          slug: "ai-dentistry",
          title: "Synthetic visual book",
          description: "Synthetic technical layout fixture.",
          author_display_name: "Synthetic author",
          access_state: "invite_required",
          edition_id: null,
        }),
      });
      return;
    }
    if (pathname === `/api/v1/editions/${editionId}/manifest`) {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          edition_id: editionId,
          book_id: "00000000-0000-4000-8000-000000000854",
          version: 1,
          title: "Synthetic visual reader",
          page_count: 3,
          chapters: [],
          can_download: false,
          dialogue_coverage: [],
          last_locator: null,
        }),
      });
      return;
    }
    if (pathname === `/api/v1/editions/${editionId}/file`) {
      await route.fulfill({ status: 200, contentType: "application/pdf", body: syntheticPdf() });
      return;
    }
    if (pathname === `/api/v1/lessons/${lessonId}`) {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: lessonId,
          course_id: "00000000-0000-4000-8000-000000000855",
          edition_id: editionId,
          revision: 1,
          title: "Synthetic visual lesson",
          text: "Technical fixture only.",
          media_refs: [mediaId],
          media_assets: [
            { id: mediaId, media_type: "audio/wav", duration_ms: 2000, synthetic: true },
          ],
          transcript_refs: [mediaId],
          exercise_ids: [],
          synthetic: true,
        }),
      });
      return;
    }
    if (pathname === `/api/v1/media/${mediaId}/transcript`) {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          media_id: mediaId,
          segments: [{ start_ms: 0, end_ms: 1500, text: "Synthetic visual caption fixture." }],
        }),
      });
      return;
    }
    if (pathname === `/api/v1/media/${mediaId}/captions`) {
      await route.fulfill({
        status: 200,
        contentType: "text/vtt",
        body: "WEBVTT\n\n00:00:00.000 --> 00:00:01.500\nSynthetic visual caption fixture.\n",
      });
      return;
    }
    if (pathname === `/api/v1/media/${mediaId}/file`) {
      await route.fulfill({ status: 200, contentType: "audio/wav", body: syntheticWav() });
      return;
    }
    if (pathname === `/api/v1/exercises/${exerciseId}`) {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: exerciseId,
          revision: 1,
          kind: "self_check",
          prompt: "Synthetic visual exercise prompt.",
          options: [
            { id: "a", text: "Synthetic option A" },
            { id: "b", text: "Synthetic option B" },
          ],
          sample: null,
          synthetic: true,
        }),
      });
      return;
    }
    if (pathname === "/api/v1/me/learning") {
      await route.fulfill({ status: 200, contentType: "application/json", body: '{"courses":[]}' });
      return;
    }
    if (pathname === "/api/v1/me/notes") {
      await route.fulfill({ status: 200, contentType: "application/json", body: '{"items":[]}' });
      return;
    }
    if (pathname === `/api/v1/exercises/${exerciseId}/attempts/latest`) {
      await route.fulfill({ status: 200, contentType: "application/json", body: "null" });
      return;
    }
    await route.fulfill({
      status: 401,
      contentType: "application/json",
      body: JSON.stringify({ error: { code: "AUTH_REQUIRED" } }),
    });
  });

  const routes = [
    ["home", "/"],
    ["login", "/login"],
    ["book", "/books/ai-dentistry"],
    ["reader", `/read/${editionId}`],
    ["dashboard", "/learn"],
    ["notes", "/notes"],
    ["lesson", `/lessons/${lessonId}`],
    ["exercise", `/exercises/${exerciseId}`],
    ["author", "/author"],
    ["admin", "/admin"],
  ] as const;

  for (const [name, path] of routes) {
    await page.goto(path);
    for (const width of [360, 768, 1440]) {
      await page.setViewportSize({ width, height: 900 });
      await expect
        .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
        .toBeLessThanOrEqual(width);
      await page.screenshot({
        path: resolve(screenshotDirectory, `${name}-${width}.png`),
        fullPage: true,
        animations: "disabled",
      });
    }
  }

  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await page.keyboard.press("Tab");
  await expect(page.locator(".skip-link")).toBeFocused();
  const accessibilityStyles = await page.evaluate(() => {
    const foreground = getComputedStyle(document.body).color;
    const background = getComputedStyle(document.body).backgroundColor;
    const focusColor = getComputedStyle(document.documentElement)
      .getPropertyValue("--color-focus")
      .trim();
    const channels = (color: string) =>
      color
        .match(/[\d.]+/g)
        ?.slice(0, 3)
        .map(Number) ?? [];
    const luminance = (color: string) => {
      const [red, green, blue] = channels(color).map((channel) => {
        const value = channel / 255;
        return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
    };
    const light = Math.max(luminance(foreground), luminance(background));
    const dark = Math.min(luminance(foreground), luminance(background));
    return {
      scrollBehavior: getComputedStyle(document.documentElement).scrollBehavior,
      focusWidth: Number.parseFloat(
        getComputedStyle(document.querySelector(".skip-link") as HTMLElement).outlineWidth,
      ),
      contrastRatio: (light + 0.05) / (dark + 0.05),
      focusColor,
    };
  });
  expect(accessibilityStyles.scrollBehavior).toBe("auto");
  expect(accessibilityStyles.focusWidth).toBeCloseTo(3, 0);
  expect(accessibilityStyles.focusColor).not.toBe("");
  expect(accessibilityStyles.contrastRatio).toBeGreaterThanOrEqual(4.5);

  await page.goto(`/lessons/${lessonId}`);
  await expect(page.getByText("Synthetic visual caption fixture.")).toBeVisible();
  await expect(page.locator("audio track[kind='captions']")).toHaveAttribute(
    "src",
    `/api/v1/media/${mediaId}/captions`,
  );
  await expect(page.locator("audio track[kind='captions']")).toHaveAttribute("default", "");
});
