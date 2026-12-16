import { passwordStrength } from "../../lib/strength";

const TONE = ["bg-danger", "bg-danger", "bg-caution-fg", "bg-success-fg", "bg-success-fg"] as const;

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
      className="flex items-center gap-2 text-label text-quiet"
    >
      <span className="h-1.5 flex-1 overflow-hidden rounded bg-rule">
        <span
          className={`block h-full ${TONE[strength.score]}`}
          style={{ width: password === "" ? "0%" : `${String((strength.score + 1) * 20)}%` }}
        />
      </span>
      <span>{strength.label}</span>
    </div>
  );
}
