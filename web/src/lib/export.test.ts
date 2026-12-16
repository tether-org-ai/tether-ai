import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "./problem";
import { exportFileName, fetchExport, saveFile } from "./export";
import { stubApi } from "../test-utils";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("exportFileName", () => {
  it("takes the plain name the server chose", () => {
    expect(exportFileName('attachment; filename="fix-login.md"', "x.md")).toBe("fix-login.md");
  });

  it("refuses a name with a path, and falls back when there is none", () => {
    expect(exportFileName('attachment; filename="../etc/passwd"', "x.md")).toBe("x.md");
    expect(exportFileName('attachment; filename="a\\b.md"', "x.md")).toBe("x.md");
    expect(exportFileName("attachment", "x.md")).toBe("x.md");
    expect(exportFileName(null, "x.md")).toBe("x.md");
  });
});

describe("fetchExport", () => {
  it("asks for the format and returns the file with its name", async () => {
    const urls: string[] = [];
    stubApi({
      "/api/sessions/abc/export": (request) => {
        urls.push(request.url);
        return new Response("# Title", {
          headers: { "content-type": "text/markdown", "content-disposition": 'attachment; filename="title.md"' },
        });
      },
    });
    const { blob, name } = await fetchExport("abc", "md");
    expect(name).toBe("title.md");
    expect(await blob.text()).toBe("# Title");
    expect(new URL(urls[0] ?? "").searchParams.get("format")).toBe("md");
  });

  it("names a UIR export when the server gives no name", async () => {
    stubApi({
      "/api/sessions/abc/export": () => new Response("{}", { headers: { "content-type": "application/json" } }),
    });
    expect((await fetchExport("abc", "uir")).name).toBe("session.uir.json");
  });

  it("fails with the server's own words", async () => {
    stubApi({
      "/api/sessions/abc/export": () =>
        new Response(JSON.stringify({ code: "SESSION_UNREADABLE", detail: "The transcript could not be read." }), {
          status: 500,
          headers: { "content-type": "application/problem+json" },
        }),
    });
    await expect(fetchExport("abc", "md")).rejects.toThrow(ApiError);
    await expect(fetchExport("abc", "md")).rejects.toThrow("The transcript could not be read.");
  });
});

describe("saveFile", () => {
  it("clicks a hidden download link, then lets go of the object address", () => {
    vi.useFakeTimers();
    const create = vi.fn().mockReturnValue("blob:fake");
    const revoke = vi.fn();
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: create, revokeObjectURL: revoke }));
    const seen: { download: string; href: string | null }[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      seen.push({ download: this.download, href: this.getAttribute("href") });
    });
    saveFile(new Blob(["x"]), "a.md");
    expect(seen).toEqual([{ download: "a.md", href: "blob:fake" }]);
    expect(document.querySelector("a[download]")).toBeNull();
    expect(revoke).not.toHaveBeenCalled();
    vi.runAllTimers();
    expect(revoke).toHaveBeenCalledWith("blob:fake");
    vi.useRealTimers();
  });
});
