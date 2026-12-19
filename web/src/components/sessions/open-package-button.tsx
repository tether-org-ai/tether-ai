import { useNavigate } from "@tanstack/react-router";
import { useRef, useState } from "react";

import { describeError } from "../../lib/problem";
import { uploadPackage } from "../../lib/sharing";
import { Button } from "../ui/button";
import { useToast } from "../ui/use-toast";

/** Open a `.tether` file someone sent: it is checked and unpacked, then shown to read before it is added anywhere. */
export function OpenPackageButton() {
  const input = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  async function open(file: File) {
    setBusy(true);
    try {
      const opened = await uploadPackage(file);
      await navigate({ to: "/packages/$id", params: { id: opened.manifest.package_id } });
    } catch (problem) {
      toast.show(`Could not open ${file.name}. ${describeError(problem)}`, "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <input
        ref={input}
        type="file"
        accept=".tether,application/zip"
        aria-label="Choose a .tether file"
        hidden
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file !== undefined) void open(file);
        }}
      />
      <Button
        busy={busy}
        onClick={() => {
          input.current?.click();
        }}
      >
        Import
      </Button>
    </>
  );
}
