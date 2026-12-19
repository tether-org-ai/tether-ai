import { useNavigate } from "@tanstack/react-router";
import { useRef, useState, type ReactNode } from "react";

import { describeError } from "../../lib/problem";
import { uploadPackage } from "../../lib/sharing";
import { Button } from "../ui/button";
import { useToast } from "../ui/use-toast";

/** Open a `.tether` file someone sent: it is checked and unpacked, then shown to read before it is added anywhere. */
export function useOpenPackage() {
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
  return { open, busy };
}

/** The Import button: choose a file. Dropping one on the Sessions screen does the same (`PackageDropZone`). */
export function OpenPackageButton() {
  const input = useRef<HTMLInputElement>(null);
  const { open, busy } = useOpenPackage();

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

/** A file dropped anywhere on the screen is opened as a package; anything that is not a file is left to the browser. */
export function PackageDropZone({ children }: { children: ReactNode }) {
  const { open } = useOpenPackage();
  return (
    <div
      className="contents"
      onDragOver={(event) => {
        if (event.dataTransfer.types.includes("Files")) event.preventDefault();
      }}
      onDrop={(event) => {
        const file = event.dataTransfer.files[0];
        if (file === undefined) return;
        event.preventDefault();
        void open(file);
      }}
    >
      {children}
    </div>
  );
}
