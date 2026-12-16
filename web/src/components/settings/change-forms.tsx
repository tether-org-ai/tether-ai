import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "@tanstack/react-router";
import { useState, type SubmitEvent } from "react";

import { changeAccount } from "../../lib/admin";
import { ApiError, describeError } from "../../lib/problem";
import { Button } from "../ui/button";
import { Field } from "../ui/field";
import { PasswordMeter } from "../ui/password-meter";
import { useToast } from "../ui/use-toast";

/** What the server said was wrong, by field: a wrong current password goes on its own box. */
function problemsOf(error: unknown): { fields: Record<string, string>; general: string | undefined } {
  if (error instanceof ApiError) {
    if (error.code === "WRONG_CURRENT_PASSWORD")
      return { fields: { current_password: error.message }, general: undefined };
    if (Object.keys(error.fieldErrors).length > 0) return { fields: { ...error.fieldErrors }, general: undefined };
  }
  return { fields: {}, general: describeError(error) };
}

/** Change the username. The current password is needed, as for every change to the account. */
export function UsernameForm({ username }: { username: string }) {
  const queryClient = useQueryClient();
  const router = useRouter();
  const toast = useToast();
  const [newName, setNewName] = useState("");
  const [current, setCurrent] = useState("");
  const [problems, setProblems] = useState<ReturnType<typeof problemsOf>>({ fields: {}, general: undefined });

  const change = useMutation({
    mutationFn: () => changeAccount({ currentPassword: current, newUsername: newName.trim() }),
    onSuccess: async (result) => {
      setNewName("");
      setCurrent("");
      setProblems({ fields: {}, general: undefined });
      // The name in the top bar comes from the sign-in status, which the router reads again.
      await queryClient.invalidateQueries({ queryKey: ["auth"] });
      await router.invalidate();
      toast.show(`The username is now ${result.username}.`);
    },
    onError: (error) => {
      setProblems(problemsOf(error));
    },
  });

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    change.mutate();
  }

  return (
    <form onSubmit={submit} className="flex max-w-sm flex-col gap-3" noValidate aria-labelledby="username-heading">
      <h2 id="username-heading" className="text-base font-semibold">
        Username
      </h2>
      <p className="text-meta text-quiet">
        You are signed in as <strong>{username}</strong>.
      </p>
      <Field
        label="New username"
        value={newName}
        onChange={(event) => {
          setNewName(event.target.value);
        }}
        error={problems.fields.new_username}
        autoComplete="username"
        required
      />
      <Field
        label="Current password"
        type="password"
        value={current}
        onChange={(event) => {
          setCurrent(event.target.value);
        }}
        error={problems.fields.current_password}
        autoComplete="current-password"
        required
      />
      {problems.general !== undefined && (
        <p role="alert" className="text-body text-danger">
          {problems.general}
        </p>
      )}
      <Button type="submit" variant="primary" busy={change.isPending} className="self-start">
        Change username
      </Button>
    </form>
  );
}

/** Change the password. A new password ends every other sign-in, and the page says how many it ended. */
export function PasswordForm({ username }: { username: string }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [problems, setProblems] = useState<ReturnType<typeof problemsOf>>({ fields: {}, general: undefined });

  const change = useMutation({
    mutationFn: () => changeAccount({ currentPassword: current, newPassword: password }),
    onSuccess: async (result) => {
      setCurrent("");
      setPassword("");
      setAgain("");
      setProblems({ fields: {}, general: undefined });
      await queryClient.invalidateQueries({ queryKey: ["auth"] });
      const ended = result.other_sessions_ended;
      toast.show(
        ended === 0
          ? "The password is changed."
          : `The password is changed. ${String(ended)} other ${ended === 1 ? "sign-in was" : "sign-ins were"} ended.`,
      );
    },
    onError: (error) => {
      setProblems(problemsOf(error));
    },
  });

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (password !== again) {
      setProblems({ fields: { again: "The two passwords are not the same." }, general: undefined });
      return;
    }
    change.mutate();
  }

  return (
    <form onSubmit={submit} className="flex max-w-sm flex-col gap-3" noValidate aria-labelledby="password-heading">
      <h2 id="password-heading" className="text-base font-semibold">
        Password
      </h2>
      <Field
        label="Current password"
        type="password"
        value={current}
        onChange={(event) => {
          setCurrent(event.target.value);
        }}
        error={problems.fields.current_password}
        autoComplete="current-password"
        required
      />
      <div className="flex flex-col gap-2">
        <Field
          label="New password"
          type="password"
          value={password}
          onChange={(event) => {
            setPassword(event.target.value);
          }}
          error={problems.fields.new_password}
          hint="At least 12 characters. A few unrelated words work well."
          autoComplete="new-password"
          required
        />
        <PasswordMeter password={password} username={username} />
      </div>
      <Field
        label="New password again"
        type="password"
        value={again}
        onChange={(event) => {
          setAgain(event.target.value);
        }}
        error={problems.fields.again}
        autoComplete="new-password"
        required
      />
      {problems.general !== undefined && (
        <p role="alert" className="text-body text-danger">
          {problems.general}
        </p>
      )}
      <Button type="submit" variant="primary" busy={change.isPending} className="self-start">
        Change password
      </Button>
    </form>
  );
}
