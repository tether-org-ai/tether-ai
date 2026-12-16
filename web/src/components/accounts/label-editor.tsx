import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Pencil } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent, type SubmitEvent } from "react";

import { accountTitle, setLabel, type Account } from "../../lib/accounts";
import { describeError } from "../../lib/problem";
import { Button } from "../ui/button";
import { Field } from "../ui/field";

/**
 * A profile's label, editable in place: the label (or a hint that there is none) and a button that turns it into a
 * box. Enter or Save keeps it, Escape or Cancel leaves it, and an empty box removes the label. Focus goes back to the
 * button afterwards, so a keyboard user is not lost.
 */
export function LabelEditor({ account }: { account: Account }) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState("");
  const opener = useRef<HTMLButtonElement>(null);
  const refocus = useRef(false);
  const title = accountTitle(account);

  const save = useMutation({
    mutationFn: (label: string | null) => setLabel(account.id, label),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["accounts"] });
      // The label is part of what sessions show for their account.
      void queryClient.invalidateQueries({ queryKey: ["sessions"] });
      close();
    },
  });

  // The button is gone while editing and back after: give it the focus once it is back.
  useEffect(() => {
    if (!editing && refocus.current) {
      refocus.current = false;
      opener.current?.focus();
    }
  }, [editing]);

  function close() {
    refocus.current = true;
    setEditing(false);
    save.reset();
  }

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const label = text.trim();
    save.mutate(label === "" ? null : label);
  }

  function onKeyDown(event: KeyboardEvent<HTMLFormElement>) {
    if (event.key === "Escape") {
      event.stopPropagation();
      close();
    }
  }

  if (!editing) {
    return (
      <div className="flex items-center gap-2">
        <span className={account.label === null ? "text-quiet" : "font-semibold"}>{account.label ?? "No label"}</span>
        <button
          ref={opener}
          type="button"
          aria-label={`Rename ${title}`}
          onClick={() => {
            setText(account.label ?? "");
            setEditing(true);
          }}
          className="grid size-7 place-items-center rounded-control text-quiet hover:bg-hover hover:text-ink"
        >
          <Pencil aria-hidden="true" className="size-[14px]" />
        </button>
      </div>
    );
  }

  return (
    <form onSubmit={submit} onKeyDown={onKeyDown} className="flex flex-col gap-2" noValidate>
      <Field
        label="Label"
        value={text}
        onChange={(event) => {
          setText(event.target.value);
        }}
        maxLength={80}
        autoFocus
        hint="A name for this profile, such as “work”. Leave it empty to remove the label."
        error={save.isError ? describeError(save.error) : undefined}
      />
      <div className="flex gap-2">
        <Button type="submit" variant="primary" busy={save.isPending}>
          Save
        </Button>
        <Button onClick={close}>Cancel</Button>
      </div>
    </form>
  );
}
