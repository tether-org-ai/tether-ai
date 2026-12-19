import * as Dialog from "@radix-ui/react-dialog";
import { useMessages } from "../../i18n";

type Props = { src: string; alt: string; width: number; height: number; caption?: string };

/** A screenshot of the app. Choosing it opens the full-size image, because the page column is narrower than the screen. */
export function Screen({ src, alt, width, height, caption }: Props) {
  const m = useMessages().docs;
  return (
    <figure className="my-7">
      <Dialog.Root>
        <Dialog.Trigger
          className="block w-full cursor-zoom-in rounded-xl border-0 bg-transparent p-0"
          aria-haspopup="dialog"
        >
          <img src={src} alt={alt} width={width} height={height} loading="lazy" className="h-auto w-full rounded-xl border border-line" />
          <span className="sr-only">{m.openFull}</span>
        </Dialog.Trigger>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-40 bg-ink/60" />
          <Dialog.Content
            aria-describedby={undefined}
            className="fixed top-1/2 left-1/2 z-50 flex max-h-[94vh] max-w-[96vw] -translate-x-1/2 -translate-y-1/2 flex-col gap-3 rounded-2xl border border-line bg-surface p-3"
          >
            <div className="flex items-start justify-between gap-4 px-1">
              <Dialog.Title className="m-0 text-base font-semibold">{caption ?? m.screenshot}</Dialog.Title>
              <Dialog.Close className="shrink-0 rounded-lg border border-track bg-surface px-3 py-1.5 text-sm font-medium text-ink">
                {m.close}
              </Dialog.Close>
            </div>
            <div className="overflow-auto rounded-xl">
              <img src={src} alt={alt} width={width} height={height} className="block h-auto max-w-none" />
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
      {caption && <figcaption className="mt-2 text-sm text-quiet">{caption}</figcaption>}
    </figure>
  );
}
