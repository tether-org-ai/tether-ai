import { useQueryClient } from "@tanstack/react-query";
import { Link, useRouter } from "@tanstack/react-router";
import { useState, type SubmitEvent } from "react";

import { AuthCard } from "../components/auth-card";
import { Button } from "../components/ui/button";
import { Field } from "../components/ui/field";
import { createAdmin } from "../lib/auth";
import { ApiError, describeError } from "../lib/problem";
import { codeFromHash } from "../lib/setup-link";
import { passwordStrength } from "../lib/strength";

const METER_TONE = ["bg-danger", "bg-danger", "bg-warn", "bg-ok", "bg-ok"] as const;

export function Setup() {
  const router = useRouter();
  const queryClient = useQueryClient();
  // Read once. The fragment is then removed from the address, so the code is not left in the history or on screen.
  const [code, setCode] = useState(() => {
    const found = codeFromHash(router.state.location.hash);
    if (found !== "") router.history.replace(router.state.location.pathname);
    return found;
  });
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [failure, setFailure] = useState<string | undefined>();
  const [alreadySetUp, setAlreadySetUp] = useState(false);
  const [busy, setBusy] = useState(false);
  const strength = passwordStrength(password, username);

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setFailure(undefined);
    if (password !== again) {
      setErrors({ again: "The two passwords are not the same." });
      return;
    }
    setErrors({});
    setBusy(true);
    try {
      await createAdmin(code.trim(), username.trim(), password);
      queryClient.clear();
      await router.navigate({ to: "/" });
    } catch (error) {
      if (error instanceof ApiError && error.code === "SETUP_CODE_INVALID") {
        setErrors({ code: error.message });
      } else if (error instanceof ApiError && error.code === "ALREADY_SET_UP") {
        setAlreadySetUp(true);
      } else if (error instanceof ApiError && Object.keys(error.fieldErrors).length > 0) {
        setErrors(error.fieldErrors);
      } else {
        setFailure(describeError(error));
      }
    } finally {
      setBusy(false);
    }
  }

  if (alreadySetUp) {
    return (
      <AuthCard title="Already set up">
        <p className="text-sm">
          An admin account already exists.{" "}
          <Link to="/login" className="text-accent underline">
            Sign in
          </Link>{" "}
          instead.
        </p>
      </AuthCard>
    );
  }

  return (
    <AuthCard
      title="Create the admin account"
      intro="Tether.ai has one admin account. Use the setup code printed in the terminal where you started it."
    >
      <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-4" noValidate>
        <Field
          label="Setup code"
          value={code}
          onChange={(event) => {
            setCode(event.target.value);
          }}
          error={errors.code}
          autoComplete="off"
          spellCheck={false}
          required
        />
        <Field
          label="Username"
          value={username}
          onChange={(event) => {
            setUsername(event.target.value);
          }}
          error={errors.username}
          autoComplete="username"
          required
        />
        <div className="flex flex-col gap-2">
          <Field
            label="Password"
            type="password"
            value={password}
            onChange={(event) => {
              setPassword(event.target.value);
            }}
            error={errors.password}
            hint="At least 12 characters. A few unrelated words work well."
            autoComplete="new-password"
            required
          />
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
                className={`block h-full ${METER_TONE[strength.score]}`}
                style={{ width: `${String((strength.score + 1) * 20)}%` }}
              />
            </span>
            <span>{strength.label}</span>
          </div>
        </div>
        <Field
          label="Password again"
          type="password"
          value={again}
          onChange={(event) => {
            setAgain(event.target.value);
          }}
          error={errors.again}
          autoComplete="new-password"
          required
        />
        {failure !== undefined && (
          <p role="alert" className="text-sm text-danger">
            {failure}
          </p>
        )}
        <Button type="submit" variant="primary" busy={busy}>
          Create account
        </Button>
      </form>
    </AuthCard>
  );
}
