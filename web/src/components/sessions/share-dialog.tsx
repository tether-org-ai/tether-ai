import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { describeError } from "../../lib/problem";
import { saveFile } from "../../lib/export";
import { buildPackage, shareCheckQuery } from "../../lib/sharing";
import { Button } from "../ui/button";
import { Dialog } from "../ui/dialog";
import { Field } from "../ui/field";
import { Spinner } from "../ui/spinner";
import { useToast } from "../ui/use-toast";

/**
 * Share a session as a `.tether` file (FR-SHR-01, FR-SHR-02, FR-SHR-07). Before the file is written the person sees who
 * it is shared as, the repository it records, and every value that looks like a secret; those are hidden unless they
 * untick them. The check suggests and never blocks. Nothing is sent anywhere: the file is saved on this computer.
 */
export function ShareButton({ sessionKey }: { sessionKey: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button
        size="viewer"
        onClick={() => {
          setOpen(true);
        }}
      >
        Share
      </Button>
      {open && (
        <ShareDialog
          sessionKey={sessionKey}
          onClose={() => {
            setOpen(false);
          }}
        />
      )}
    </>
  );
}

function ShareDialog({ sessionKey, onClose }: { sessionKey: string; onClose: () => void }) {
  const toast = useToast();
  const check = useQuery(shareCheckQuery(sessionKey));
  const [name, setName] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [kept, setKept] = useState<ReadonlySet<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const data = check.data;
  const sharedAs = name ?? data?.shared_by ?? "";

  async function save() {
    if (data === undefined) return;
    setBusy(true);
    setError(null);
    try {
      const hide = data.hits.map((hit) => hit.id).filter((id) => !kept.has(id));
      const { blob, name: file } = await buildPackage(sessionKey, { shared_by: sharedAs, note, hide });
      saveFile(blob, file);
      toast.show(`Saved ${file}`);
      onClose();
    } catch (problem) {
      setError(describeError(problem));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open
      onOpenChange={(next) => {
        if (!next) onClose();
      }}
      title="Share this session"
      description="This saves a .tether file on this computer. Nothing is sent anywhere; you hand the file over yourself."
      className="w-[min(40rem,92vw)]"
      footer={
        <>
          <Button variant="quiet" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            busy={busy}
            disabled={data === undefined || sharedAs.trim() === ""}
            onClick={() => {
              void save();
            }}
          >
            Save the file
          </Button>
        </>
      }
    >
      {check.isPending && <Spinner label="Checking the session" />}
      {check.isError && (
        <p role="alert" className="text-danger">
          {describeError(check.error)}
        </p>
      )}
      {data !== undefined && (
        <div className="flex flex-col gap-4">
          <Field
            label="Shared as"
            value={sharedAs}
            hint="The name the other person sees. It is not an e-mail address unless you type one."
            onChange={(event) => {
              setName(event.target.value);
            }}
          />
          <Field
            label="Note (optional)"
            value={note}
            onChange={(event) => {
              setNote(event.target.value);
            }}
          />
          <section aria-label="Repository">
            <h3 className="text-meta font-medium">Repository</h3>
            {data.repo === null ? (
              <p className="text-quiet">
                The folder this session ran in is not a git repository, so the package names none.
              </p>
            ) : (
              <p>
                <span className="font-mono text-code">{data.repo.remote_key}</span> on {data.repo.branch ?? "no branch"}{" "}
                at <span className="font-mono text-code">{data.repo.commit.slice(0, 10)}</span>
                {data.repo.dirty ? ". It had changes that were not committed." : "."}
              </p>
            )}
          </section>
          <section aria-label="Values that look like secrets">
            <h3 className="text-meta font-medium">Values that look like secrets</h3>
            {data.hits.length === 0 ? (
              <p className="text-quiet">None were found. Read the session before you share it all the same.</p>
            ) : (
              <>
                <p className="text-quiet">
                  These are replaced with “[hidden by sharer]” in the file. Untick one to keep it.
                </p>
                <ul className="mt-2 flex max-h-56 flex-col gap-1 overflow-auto">
                  {data.hits.map((hit) => (
                    <li key={hit.id}>
                      <label className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={!kept.has(hit.id)}
                          onChange={(event) => {
                            const next = new Set(kept);
                            if (event.target.checked) next.delete(hit.id);
                            else next.add(hit.id);
                            setKept(next);
                          }}
                        />
                        <span className="font-mono text-code">{hit.shown}</span>
                        <span className="text-quiet">
                          in {hit.where}
                          {hit.occurrences > 1 ? `, ${String(hit.occurrences)} times` : ""}
                        </span>
                      </label>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </section>
          {data.media.length > 0 && (
            <p className="text-quiet">
              {data.media.length === 1 ? "1 picture is" : `${String(data.media.length)} pictures are`} put in the file.
            </p>
          )}
        </div>
      )}
      {error !== null && (
        <p role="alert" className="mt-3 text-danger">
          {error}
        </p>
      )}
    </Dialog>
  );
}
