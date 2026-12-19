import * as Dialog from "@radix-ui/react-dialog";
import { useState } from "react";
import { useMessages } from "../../i18n";
import { Sidebar } from "./Sidebar";

/** The sidebar on narrow screens. */
export function DocsMenu() {
  const [open, setOpen] = useState(false);
  const m = useMessages().docs;
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger className="rounded-[10px] border border-track bg-surface px-4 py-2.5 font-medium">
        {m.menu}
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-ink/40" />
        <Dialog.Content
          aria-describedby={undefined}
          className="fixed inset-y-0 start-0 z-50 flex w-[min(320px,85vw)] flex-col gap-4 overflow-y-auto bg-surface p-5"
        >
          <div className="flex items-center justify-between">
            <Dialog.Title className="m-0 text-xl">{m.menu}</Dialog.Title>
            <Dialog.Close className="rounded-lg border border-track px-3 py-1.5 text-sm">{m.close}</Dialog.Close>
          </div>
          <Sidebar onNavigate={() => setOpen(false)} />
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
