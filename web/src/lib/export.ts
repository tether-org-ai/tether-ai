import { api } from "../api/client";
import { unwrap } from "./problem";

export type ExportFormat = "md" | "uir";

export const EXPORT_FORMATS: readonly { format: ExportFormat; label: string; hint: string }[] = [
  { format: "md", label: "Markdown", hint: "The readable conversation, active path only (.md)" },
  { format: "uir", label: "UIR JSON", hint: "The whole session in Tether.ai's own format (.uir.json)" },
];

/** The file name the server chose, from `Content-Disposition`. Only plain names are accepted; else a safe default. */
export function exportFileName(header: string | null, fallback: string): string {
  const match = header === null ? null : /filename="([^"/\\]+)"/.exec(header);
  return match?.[1] ?? fallback;
}

/** Ask for a session's export. It is a request, not a link, so a failure is told on the page, not shown as a file. */
export async function fetchExport(
  key: string,
  format: ExportFormat,
  source: "session" | "package" = "session",
): Promise<{ blob: Blob; name: string }> {
  const answer =
    source === "package"
      ? await api.GET("/api/packages/{package_id}/export", {
          params: { path: { package_id: key }, query: { format } },
          parseAs: "blob",
        })
      : await api.GET("/api/sessions/{key}/export", {
          params: { path: { key }, query: { format } },
          parseAs: "blob",
        });
  const blob = unwrap<Blob>(answer);
  return {
    blob,
    name: exportFileName(
      answer.response.headers.get("content-disposition"),
      `session.${format === "md" ? "md" : "uir.json"}`,
    ),
  };
}

/** Several sessions as a zip with a file for each. */
export async function fetchZip(keys: readonly string[], format: ExportFormat): Promise<{ blob: Blob; name: string }> {
  const answer = await api.POST("/api/sessions/export", { body: { sessions: [...keys], format }, parseAs: "blob" });
  const blob = unwrap<Blob>(answer);
  return { blob, name: exportFileName(answer.response.headers.get("content-disposition"), "sessions.zip") };
}

/** Hand a file to the browser's download. The object address is dropped right after the click. */
export function saveFile(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.hidden = true;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => {
    URL.revokeObjectURL(url);
  }, 0);
}
