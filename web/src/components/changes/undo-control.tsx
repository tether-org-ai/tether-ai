import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { finishJob, startUndo, type Operation } from "../../lib/changes";
import { ApiError, describeError } from "../../lib/problem";
import { Banner } from "../ui/banner";
import { Button } from "../ui/button";
import { Dialog } from "../ui/dialog";
import { useToast } from "../ui/use-toast";

/**
 * The Undo button of a history row and its question. Files that changed since the change was made are named, and the
 * person can undo anyway: they are put back as they were when the change was made (FR-SAFE-06).
 */
export function UndoControl({ operation, restore = false }: { operation: Operation; restore?: boolean }) {
  const verb = restore ? "Restore" : "Undo";
  const queryClient = useQueryClient();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const conflict = error instanceof ApiError && error.code === "HASH_CONFLICT" ? error : null;

  async function run(force: boolean) {
    setBusy(true);
    setError(null);
    try {
      await finishJob(await startUndo(operation.id, force));
      await queryClient.invalidateQueries({ queryKey: ["operations"] });
      toast.show(restore ? `Restored: ${operation.title}` : `Undone: ${operation.title}`);
      setOpen(false);
    } catch (caught) {
      setError(caught);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button
        size="xs"
        onClick={() => {
          setError(null);
          setOpen(true);
        }}
      >
        {verb}
      </Button>
      <Dialog
        open={open}
        onOpenChange={(next) => {
          if (!busy) setOpen(next);
        }}
        title={restore ? "Restore this session?" : "Undo this change?"}
        description={operation.title}
        footer={
          <>
            <Button
              variant="quiet"
              disabled={busy}
              onClick={() => {
                setOpen(false);
              }}
            >
              Cancel
            </Button>
            {conflict === null ? (
              <Button variant="primary" busy={busy} onClick={() => void run(false)}>
                {verb}
              </Button>
            ) : (
              <Button variant="danger" busy={busy} onClick={() => void run(true)}>
                {verb} anyway
              </Button>
            )}
          </>
        }
      >
        <p className="text-body">These files are put back as they were:</p>
        <ul className="mt-2 list-disc pl-5 font-mono text-meta break-all">
          {operation.paths.map((path) => (
            <li key={path}>{path}</li>
          ))}
        </ul>
        {error === null ? null : (
          <Banner tone="danger" className="mt-3">
            <span role="alert">
              {conflict === null
                ? describeError(error)
                : "These files changed after the change was made. Undoing now would replace them:"}
            </span>
            {conflict === null ? null : (
              <ul className="mt-1 list-disc pl-5 font-mono text-meta">
                {conflict.files.map((file) => (
                  <li key={file}>{file}</li>
                ))}
              </ul>
            )}
          </Banner>
        )}
      </Dialog>
    </>
  );
}
