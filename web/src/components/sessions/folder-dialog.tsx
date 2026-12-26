import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ArrowUp, ChevronRight, Folder } from "lucide-react";
import { useState } from "react";

import { describeError } from "../../lib/problem";
import { foldersQuery } from "../../lib/sharing";
import { Button } from "../ui/button";
import { Dialog } from "../ui/dialog";
import { Spinner } from "../ui/spinner";

/**
 * Browse the folders of this computer and choose one (FR-SHR-05). The browser's own file picker never tells a page where
 * a folder is, so the server lists them. Mount it when it opens: it starts at `start`, or in the home folder.
 */
export function FolderDialog({
  start,
  onChoose,
  onClose,
}: {
  start: string | null;
  onChoose: (path: string) => void;
  onClose: () => void;
}) {
  const [path, setPath] = useState(start);
  // The last folder that opened stays on screen while the next one loads, and is the way back when one cannot open.
  const listing = useQuery({ ...foldersQuery(path), placeholderData: keepPreviousData });
  const [shown, setShown] = useState(listing.data);
  if (listing.data !== undefined && listing.data !== shown) setShown(listing.data);
  const ready = listing.isSuccess && !listing.isPlaceholderData;
  // In a folder that did not open, "up" goes back to the one it was opened from.
  const up = listing.isError ? (shown?.path ?? null) : (shown?.parent ?? null);

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
      title="Choose a folder"
      description="Open the folder the session should belong to, then choose it."
      footer={
        <>
          <Button variant="quiet" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            disabled={!ready}
            onClick={() => {
              if (listing.data !== undefined) onChoose(listing.data.path);
            }}
          >
            Choose this folder
          </Button>
        </>
      }
    >
      <div className="flex items-center gap-2">
        <Button
          variant="quiet"
          aria-label="Up one folder"
          title="Up one folder"
          disabled={up === null && !listing.isError}
          onClick={() => {
            setPath(up);
          }}
        >
          <ArrowUp size={16} aria-hidden />
        </Button>
        <p className="min-w-0 flex-1 font-mono text-code break-all" aria-live="polite">
          {listing.isError ? path : shown?.path}
        </p>
      </div>
      <div className="mt-3 h-72 overflow-y-auto rounded-button border border-line">
        {listing.isPending && <Spinner label="Opening the folder" />}
        {listing.isError && (
          <p role="alert" className="p-3 text-danger">
            {describeError(listing.error)}
          </p>
        )}
        {!listing.isError && shown?.folders.length === 0 && (
          <p className="p-3 text-quiet">There are no folders in here.</p>
        )}
        {!listing.isError && shown !== undefined && shown.folders.length > 0 && (
          <ul aria-label="Folders">
            {shown.folders.map((folder) => (
              <li key={folder.path}>
                <button
                  type="button"
                  className="flex w-full items-center gap-2 px-3 py-2 text-left hover:bg-hover"
                  onClick={() => {
                    setPath(folder.path);
                  }}
                >
                  <Folder size={16} aria-hidden className="shrink-0 text-quiet" />
                  <span className="min-w-0 flex-1 truncate">{folder.name}</span>
                  <ChevronRight size={16} aria-hidden className="shrink-0 text-quiet" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Dialog>
  );
}
