import type { ReactNode } from "react";

import { destinationText, type Account } from "../../lib/accounts";

export type Amount = "conversation" | "brief";

const AMOUNTS: readonly [Amount, string, string][] = [
  ["conversation", "Whole conversation", "Everything that was said, and what the tools did."],
  ["brief", "Short brief", "The goal, the last requests, the files and commands. A fresh start for a long session."],
];

/** The whole conversation, or a short brief. */
export function AmountChoice({ value, onChange }: { value: Amount; onChange: (value: Amount) => void }) {
  return (
    <fieldset className="mb-3">
      <legend className="mb-1 text-meta font-medium">What to send</legend>
      <div className="grid gap-2 sm:grid-cols-2">
        {AMOUNTS.map(([amount, name, about]) => (
          <label
            key={amount}
            className="flex cursor-pointer gap-2 rounded-button border border-control-edge p-3 has-checked:border-ink has-checked:bg-hover"
          >
            <input
              type="radio"
              name="amount"
              value={amount}
              checked={value === amount}
              aria-describedby={`amount-${amount}`}
              onChange={() => {
                onChange(amount);
              }}
            />
            <span>
              <span className="text-meta font-medium">{name}</span>
              <span id={`amount-${amount}`} aria-hidden="true" className="block text-label text-quiet">
                {about}
              </span>
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** A labelled list of accounts. */
export function AccountChoice({
  label,
  value,
  accounts,
  onChange,
  children,
}: {
  label: string;
  value: string;
  accounts: readonly Account[];
  onChange: (value: string) => void;
  children?: ReactNode;
}) {
  return (
    <label className="flex flex-col gap-1 text-meta font-medium">
      {label}
      <select
        value={value}
        onChange={(event) => {
          onChange(event.target.value);
        }}
        className="rounded-button border border-control-edge bg-surface p-2 font-normal"
      >
        {accounts.map((account) => (
          <option key={account.id} value={account.id}>
            {destinationText(account)}
          </option>
        ))}
        {children}
      </select>
    </label>
  );
}
