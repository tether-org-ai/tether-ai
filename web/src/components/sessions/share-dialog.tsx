import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { describeError } from "../../lib/problem";
import { saveFile } from "../../lib/export";
import { formatCount } from "../../lib/format";
import { buildPackage, findTexts, shareCheckQuery, type ShareCheck, type TextCount } from "../../lib/sharing";
import { Button } from "../ui/button";
import { Dialog } from "../ui/dialog";
import { AreaField, Field } from "../ui/field";
import { Spinner } from "../ui/spinner";
import { useToast } from "../ui/use-toast";

const SHORTEST = 3;
const MOST = 200;

/** One text on each line, as it was typed but for the spaces around it; an empty line or a repeated one is skipped. */
function textsOf(typed: string): string[] {
  return [...new Set(typed.split("\n").map((line) => line.trim()))].filter((line) => line !== "");
}

function problemOf(texts: string[]): string | undefined {
  const short = texts.find((text) => text.length < SHORTEST);
  if (short !== undefined) return `“${short}” is too short. Use at least ${String(SHORTEST)} characters.`;
  if (texts.length > MOST) return `Use at most ${String(MOST)} lines.`;
  return undefined;
}

/**
 * Share a session as a `.tether` file (FR-SHR-01, FR-SHR-02, FR-SHR-07). The person sees who it is shared as and the
 * repository it records, and types the text that must not be in the file. Tether.ai says how often it found each one,
 * and writes the file after "Proceed". Nothing is guessed, and nothing is sent anywhere: the file is saved on this
 * computer.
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
  const [typed, setTyped] = useState("");
  const [found, setFound] = useState<TextCount[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const data = check.data;
  const sharedAs = name ?? data?.shared_by ?? "";
  const texts = textsOf(typed);
  const problem = problemOf(texts);

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (reason) {
      setError(describeError(reason));
    } finally {
      setBusy(false);
    }
  }

  const find = () =>
    run(async () => {
      setFound(await findTexts(sessionKey, texts));
    });
  const save = () =>
    run(async () => {
      const { blob, name: file } = await buildPackage(sessionKey, { shared_by: sharedAs, note, hide: texts });
      saveFile(blob, file);
      toast.show(`Saved ${file}`);
      onClose();
    });

  let footer: ReactNode;
  if (found === null) {
    footer = (
      <>
        <Button variant="quiet" onClick={onClose}>
          Cancel
        </Button>
        <Button
          variant="primary"
          busy={busy}
          disabled={data === undefined || sharedAs.trim() === "" || problem !== undefined}
          onClick={() => void (texts.length > 0 ? find() : save())}
        >
          {texts.length > 0 ? "Find this text" : "Save the file"}
        </Button>
      </>
    );
  } else {
    footer = (
      <>
        <Button
          key="back"
          variant="quiet"
          onClick={() => {
            setFound(null);
            setError(null);
          }}
        >
          Back
        </Button>
        <Button key="proceed" variant="primary" busy={busy} onClick={() => void save()}>
          Proceed
        </Button>
      </>
    );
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
      footer={footer}
    >
      {check.isPending && <Spinner label="Reading the session" />}
      {check.isError && (
        <p role="alert" className="text-danger">
          {describeError(check.error)}
        </p>
      )}
      {data !== undefined && found === null && (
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
          <AreaField
            label="Text to hide (optional)"
            value={typed}
            rows={4}
            placeholder={"A password\nA customer's name"}
            // A browser may send what it checks the spelling of to a server.
            spellCheck={false}
            autoComplete="off"
            className="font-mono text-code"
            hint="One on each line, exactly as it is in the session. Every copy of it in the file becomes “[hidden by sharer]”. Tether.ai hides nothing else, so read the session before you share it."
            error={problem}
            onChange={(event) => {
              setTyped(event.target.value);
            }}
          />
          <Repository repo={data.repo} />
          {data.media.length > 0 && (
            <p className="text-quiet">
              {data.media.length === 1 ? "1 picture is" : `${String(data.media.length)} pictures are`} put in the file.
              Text inside a picture is not searched.
            </p>
          )}
        </div>
      )}
      {found !== null && <Found texts={texts} found={found} sharedAs={sharedAs} />}
      {error !== null && (
        <p role="alert" className="mt-3 text-danger">
          {error}
        </p>
      )}
    </Dialog>
  );
}

function Repository({ repo }: { repo: ShareCheck["repo"] }) {
  return (
    <section aria-label="Repository">
      <h3 className="text-meta font-medium">Repository</h3>
      {repo === null ? (
        <p className="text-quiet">The folder this session ran in is not a git repository, so the package names none.</p>
      ) : (
        <p>
          <span className="font-mono text-code">{repo.remote_key}</span> on {repo.branch ?? "no branch"} at{" "}
          <span className="font-mono text-code">{repo.commit.slice(0, 10)}</span>
          {repo.dirty ? ". It had changes that were not committed." : "."}
        </p>
      )}
    </section>
  );
}

function times(n: number): string {
  return n === 1 ? "1 time" : `${formatCount(n)} times`;
}

function placesOf({ conversation, records }: TextCount): string {
  if (records === 0) return `Found ${times(conversation)}, in the conversation.`;
  if (conversation === 0) return `Found ${times(records)}, in the data behind the conversation.`;
  const all = times(conversation + records);
  return `Found ${all}: ${formatCount(conversation)} in the conversation, ${formatCount(records)} in the data behind it.`;
}

/** A ref that is the same at every render, so the focus moves only when the element appears. */
function focusOnce(node: HTMLElement | null) {
  node?.focus();
}

/** What was found of each text, before the person says "Proceed". */
function Found({ texts, found, sharedAs }: { texts: string[]; found: TextCount[]; sharedAs: string }) {
  const inName = texts.some((text) => sharedAs.includes(text));
  return (
    <section aria-labelledby="found-title">
      <h3
        id="found-title"
        // The button that was pressed is gone, so the result is where a keyboard or a screen reader goes on from.
        ref={focusOnce}
        tabIndex={-1}
        className="text-meta font-medium outline-none"
      >
        Text to hide
      </h3>
      <p className="text-quiet">
        Proceed replaces every one that was found with “[hidden by sharer]” and saves the file.
      </p>
      <ul className="mt-3 flex max-h-72 flex-col gap-3 overflow-auto">
        {texts.map((text, index) => {
          const count = found[index];
          if (count === undefined) return null;
          const missing = count.conversation + count.records === 0;
          return (
            <li key={text}>
              <p className="font-mono text-code break-all">{text}</p>
              <p className={missing ? "text-caution-fg" : "text-quiet"}>
                {missing ? "Not found, so nothing is hidden for it. Check capitals and spaces." : placesOf(count)}
                {count.left > 0 &&
                  ` It stays in ${formatCount(count.left)} ids, names, numbers or pictures, because the session would break without them.`}
              </p>
            </li>
          );
        })}
      </ul>
      {inName && (
        <p className="mt-3 text-caution-fg">
          The name you share it as, “{sharedAs}”, has this text too. It stays as you typed it.
        </p>
      )}
    </section>
  );
}
