import * as Menu from "@radix-ui/react-dropdown-menu";
import { useState } from "react";

import { EXPORT_FORMATS, fetchExport, saveFile, type ExportFormat } from "../../lib/export";
import { describeError } from "../../lib/problem";
import { Button } from "../ui/button";
import { useToast } from "../ui/use-toast";

/** Export the session as a file: Markdown for reading, UIR JSON for keeping everything. */
export function ExportMenu({
  sessionKey,
  source = "session",
}: {
  sessionKey: string;
  /** A package that was opened but not added to an agent is exported from the inbox. */
  source?: "session" | "package";
}) {
  return <FormatMenu fetchFile={(format) => fetchExport(sessionKey, format, source)} />;
}

/** The two formats as a menu; the chosen one is fetched and handed to the browser. */
export function FormatMenu({
  fetchFile,
  size = "viewer",
}: {
  fetchFile: (format: ExportFormat) => Promise<{ blob: Blob; name: string }>;
  size?: "viewer" | "sm";
}) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  async function save(format: ExportFormat) {
    setBusy(true);
    try {
      const { blob, name } = await fetchFile(format);
      saveFile(blob, name);
      toast.show(`Exported ${name}`);
    } catch (error) {
      toast.show(`Export failed. ${describeError(error)}`, "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Menu.Root>
      <Menu.Trigger asChild>
        <Button variant="secondary" size={size} busy={busy}>
          Export
        </Button>
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Content align="end" sideOffset={4} className="z-10 w-72 rounded-panel border border-line bg-surface p-1">
          {EXPORT_FORMATS.map(({ format, label, hint }) => (
            <Menu.Item
              key={format}
              onSelect={() => {
                void save(format);
              }}
              className="flex cursor-pointer flex-col rounded-control px-2 py-1.5 text-body outline-none data-[highlighted]:bg-hover"
            >
              <span className="font-medium">{label}</span>
              <span className="text-label text-quiet">{hint}</span>
            </Menu.Item>
          ))}
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  );
}
