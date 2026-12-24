import { expect, test } from "@playwright/test";

// The Copy button once covered the end of the install command on a phone.
for (const [width, path] of [[320, "#install"], [390, "#install"], [390, "ar/#install"], [390, "docs/install/"], [390, "docs/guides/docker/"], [1280, "#install"], [1280, "docs/guides/docker/"]] as const) {
  test(`the Copy button never covers a command, at ${width} px on ${path}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(path);
    const blocks = page.locator(".code-block:visible");
    await expect(blocks.first().getByRole("button")).toBeVisible();
    const found = await blocks.evaluateAll((all) =>
      all.map((block) => {
        const code = block.querySelector("pre")!.getBoundingClientRect();
        const button = block.querySelector("button")!.getBoundingClientRect();
        const text = block.querySelector("code")!.textContent!;
        const pre = block.querySelector("pre")!;
        return {
          text: text.slice(0, 40),
          covered: button.left < code.right - 1 && button.right > code.left + 1 && button.top < code.bottom - 1 && button.bottom > code.top + 1,
          // A command of one line is always shown whole.
          cut: !text.includes("\n") && pre.scrollWidth > pre.clientWidth + 1,
          outside: button.right > block.getBoundingClientRect().right,
        };
      }),
    );
    expect(found.length).toBeGreaterThan(0);
    expect(found.filter((b) => b.covered || b.cut || b.outside)).toEqual([]);
  });
}
