import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "@tanstack/react-router";
import { useEffect, useState, type SubmitEvent } from "react";

import { AuthCard } from "../components/auth-card";
import { Button } from "../components/ui/button";
import { Field } from "../components/ui/field";
import { signIn } from "../lib/auth";
import { ApiError, describeError } from "../lib/problem";

/** A wait the person must sit out: `left` counts down once a second after `start(seconds)`. */
function useCountdown(): { left: number; start: (seconds: number) => void } {
  const [clock, setClock] = useState<{ deadline: number; now: number } | null>(null);
  const running = clock !== null;
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => {
      setClock((current) => (current === null ? null : { ...current, now: Date.now() }));
    }, 1_000);
    return () => {
      clearInterval(timer);
    };
  }, [running]);
  return {
    left: clock === null ? 0 : Math.max(0, Math.ceil((clock.deadline - clock.now) / 1_000)),
    start: (seconds) => {
      const now = Date.now();
      setClock({ deadline: now + seconds * 1_000, now });
    },
  };
}

export function Login() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [failure, setFailure] = useState<string | undefined>();
  const [busy, setBusy] = useState(false);
  const { left, start } = useCountdown();

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (left > 0) return;
    setFailure(undefined);
    setBusy(true);
    try {
      await signIn(username.trim(), password);
      queryClient.clear();
      await router.navigate({ to: "/" });
    } catch (error) {
      setPassword("");
      if (error instanceof ApiError && error.code === "TOO_MANY_ATTEMPTS") {
        start(error.retryAfter ?? 30);
      } else {
        setFailure(describeError(error));
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Sign in">
      <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-4">
        <Field
          label="Username"
          value={username}
          onChange={(event) => {
            setUsername(event.target.value);
          }}
          autoComplete="username"
          required
        />
        <Field
          label="Password"
          type="password"
          value={password}
          onChange={(event) => {
            setPassword(event.target.value);
          }}
          autoComplete="current-password"
          required
        />
        <div role="alert" className="min-h-5 text-body text-danger">
          {left > 0
            ? `Too many failed attempts. Try again in ${String(left)} ${left === 1 ? "second" : "seconds"}.`
            : failure}
        </div>
        <Button type="submit" variant="primary" busy={busy} disabled={left > 0}>
          Sign in
        </Button>
      </form>
    </AuthCard>
  );
}
