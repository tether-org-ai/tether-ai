import { useState } from "react";

import { Button } from "../ui/button";
import { Dialog } from "../ui/dialog";
import { Field } from "../ui/field";

/**
 * Copy the session as a new one, under another name or in another project folder (FR-SES-09, FR-SES-13). `onPreview`
 * builds the plan and says what is wrong when it cannot; the dialog closes when there is a preview.
 */
export function ForkButton({
  title,
  cwd,
  disabledReason,
  onPreview,
}: {
  title: string | null;
  /** The session's working folder, which the fork keeps unless another one is typed. */
  cwd: string | null;
  /** Why the button is off, or undefined when it is on. */
  disabledReason: string | undefined;
  onPreview: (params: Record<string, string>) => Promise<string | null>;
}) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [folder, setFolder] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | undefined>(undefined);

  async function preview() {
    const params: Record<string, string> = {};
    if (name.trim() !== "") params.title = name.trim();
    if (folder.trim() !== "" && folder.trim() !== cwd) params.cwd = folder.trim();
    setBusy(true);
    setError(undefined);
    const problem = await onPreview(params);
    setBusy(false);
    if (problem === null) setOpen(false);
    else setError(problem);
  }

  return (
    <>
      <Button
        size="viewer"
        disabled={disabledReason !== undefined}
        title={disabledReason}
        onClick={() => {
          setName("");
          setFolder(cwd ?? "");
          setError(undefined);
          setOpen(true);
        }}
      >
        Fork
      </Button>
      <Dialog
        open={open}
        onOpenChange={setOpen}
        title="Fork this session"
        description="A new session with the same conversation. The original is not changed, and you see what is written first."
        footer={
          <>
            <Button
              variant="quiet"
              onClick={() => {
                setOpen(false);
              }}
            >
              Cancel
            </Button>
            <Button variant="primary" busy={busy} onClick={() => void preview()}>
              Preview
            </Button>
          </>
        }
      >
        <form
          className="flex flex-col gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            void preview();
          }}
        >
          <Field
            label="Name"
            value={name}
            placeholder={title === null ? "" : `${title} (fork)`}
            onChange={(event) => {
              setName(event.target.value);
            }}
          />
          {cwd !== null && (
            <Field
              label="Project folder"
              value={folder}
              error={error}
              hint="Type another folder if you moved or cloned the project. Paths in the fork will point there."
              onChange={(event) => {
                setFolder(event.target.value);
              }}
            />
          )}
          {cwd === null && error !== undefined && (
            <p role="alert" className="text-danger">
              {error}
            </p>
          )}
          <button type="submit" hidden />
        </form>
      </Dialog>
    </>
  );
}
