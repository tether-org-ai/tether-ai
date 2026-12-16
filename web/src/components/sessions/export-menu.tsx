import * as Menu from "@radix-ui/react-dropdown-menu";
import { ChevronDown, Download } from "lucide-react";
import { useState } from "react";

import { EXPORT_FORMATS, fetchExport, saveFile, type ExportFormat } from "../../lib/export";
import { describeError } from "../../lib/problem";
import { Button } from "../ui/button";
import { useToast } from "../ui/use-toast";

/** Export the session as a file: Markdown for reading, UIR JSON for keeping everything. */
export function ExportMenu({ sessionKey }: { sessionKey: string }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  async function save(format: ExportFormat) {
    setBusy(true);
    try {
      const { blob, name } = await fetchExport(sessionKey, format);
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
        <Button variant="secondary" busy={busy}>
          <Download aria-hidden="true" className="size-4" />
          Export
          <ChevronDown aria-hidden="true" className="size-4" />
        </Button>
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Content
          align="end"
          sideOffset={4}
          className="w-72 rounded-md border border-border bg-surface p-1 shadow-lg"
        >
          {EXPORT_FORMATS.map(({ format, label, hint }) => (
            <Menu.Item
              key={format}
              onSelect={() => {
                void save(format);
              }}
              className="flex cursor-pointer flex-col rounded px-2 py-1.5 text-sm outline-none data-[highlighted]:bg-surface-2"
            >
              <span className="font-medium">{label}</span>
              <span className="text-xs text-muted">{hint}</span>
            </Menu.Item>
          ))}
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  );
}
