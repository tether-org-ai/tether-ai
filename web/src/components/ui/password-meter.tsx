import { passwordStrength } from "../../lib/strength";

const TONE = ["bg-danger", "bg-danger", "bg-warn", "bg-ok", "bg-ok"] as const;

/** How strong a password looks, as a bar and in words. Advice only: the server's rules decide. */
export function PasswordMeter({ password, username = "" }: { password: string; username?: string }) {
  const strength = passwordStrength(password, username);
  return (
    <div
      role="meter"
      aria-label="Password strength"
      aria-valuemin={0}
      aria-valuemax={4}
      aria-valuenow={strength.score}
      aria-valuetext={strength.label}
      className="flex items-center gap-2 text-xs text-muted"
    >
      <span className="h-1.5 flex-1 overflow-hidden rounded bg-surface-2">
        <span
          className={`block h-full ${TONE[strength.score]}`}
          style={{ width: `${String((strength.score + 1) * 20)}%` }}
        />
      </span>
      <span>{strength.label}</span>
    </div>
  );
}
