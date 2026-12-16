import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "@tanstack/react-router";
import { useState } from "react";

import { browserName, endAllSignIns, endSignIn, signInsQuery, type SignIn } from "../../lib/admin";
import { formatMoment, relativeTime } from "../../lib/format";
import { describeError } from "../../lib/problem";
import { Badge } from "../ui/badge";
import { Button } from "../ui/button";
import { Dialog } from "../ui/dialog";
import { Spinner } from "../ui/spinner";
import { Table, Td, Th } from "../ui/table";
import { useToast } from "../ui/use-toast";

/** Leave the app: what was loaded belongs to the sign-in that just ended, so none of it stays in memory. */
function useLeave() {
  const queryClient = useQueryClient();
  const router = useRouter();
  return async () => {
    queryClient.clear();
    await router.navigate({ to: "/login" });
  };
}

function SignInRow({ signIn }: { signIn: SignIn }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const leave = useLeave();
  const where = signIn.client_addr ?? "an unknown address";
  const end = useMutation({
    mutationFn: () => endSignIn(signIn.id),
    onSuccess: async () => {
      // Ending this browser's own sign-in signs it out.
      if (signIn.current) await leave();
      else await queryClient.invalidateQueries({ queryKey: ["auth", "sessions"] });
    },
    onError: (error) => {
      toast.show(describeError(error), "error");
    },
  });
  return (
    <tr>
      <Td>
        <span title={signIn.user_agent ?? undefined}>{browserName(signIn.user_agent)}</span>{" "}
        {signIn.current && <Badge tone="success">This browser</Badge>}
        <div className="text-label text-quiet">{where}</div>
      </Td>
      <Td title={formatMoment(signIn.created_at)}>{relativeTime(signIn.created_at)}</Td>
      <Td title={formatMoment(signIn.last_seen_at)}>{relativeTime(signIn.last_seen_at)}</Td>
      <Td>{formatMoment(signIn.expires_at)}</Td>
      <Td>
        <Button
          variant={signIn.current ? "secondary" : "quiet"}
          busy={end.isPending}
          aria-label={signIn.current ? "Sign out of this browser" : `End the sign-in from ${where}`}
          onClick={() => {
            end.mutate();
          }}
        >
          {signIn.current ? "Sign out" : "End"}
        </Button>
      </Td>
    </tr>
  );
}

/** Every live sign-in with a button to end it, and one to end them all. */
export function SignIns() {
  const signIns = useQuery(signInsQuery);
  const toast = useToast();
  const leave = useLeave();
  const [asking, setAsking] = useState(false);
  const everywhere = useMutation({
    mutationFn: endAllSignIns,
    onSuccess: async () => {
      setAsking(false);
      await leave();
    },
    onError: (error) => {
      setAsking(false);
      toast.show(describeError(error), "error");
    },
  });

  return (
    <section aria-labelledby="sign-ins-heading" className="flex flex-col gap-3">
      <h2 id="sign-ins-heading" className="text-base font-semibold">
        Active sign-ins
      </h2>
      <p className="text-meta text-quiet">Each browser or tool that is signed in to this Tether.ai right now.</p>
      {signIns.isPending && <Spinner label="Reading the sign-ins" />}
      {signIns.isError && (
        <p role="alert" className="text-danger">
          {describeError(signIns.error)}
        </p>
      )}
      {signIns.isSuccess && (
        <div className="overflow-x-auto">
          <Table aria-label="Active sign-ins">
            <thead>
              <tr>
                <Th>Client</Th>
                <Th>Started</Th>
                <Th>Last active</Th>
                <Th>Expires</Th>
                <Th>
                  <span className="sr-only">Action</span>
                </Th>
              </tr>
            </thead>
            <tbody>
              {signIns.data.map((signIn) => (
                <SignInRow key={signIn.id} signIn={signIn} />
              ))}
            </tbody>
          </Table>
        </div>
      )}
      <Button
        variant="danger"
        className="self-start"
        onClick={() => {
          setAsking(true);
        }}
      >
        Sign out everywhere
      </Button>
      <Dialog
        open={asking}
        onOpenChange={setAsking}
        title="Sign out everywhere?"
        description="Every sign-in ends, this browser's included. You will need your password to come back."
      >
        <div className="flex justify-end gap-2">
          <Button
            onClick={() => {
              setAsking(false);
            }}
          >
            Cancel
          </Button>
          <Button
            variant="danger"
            busy={everywhere.isPending}
            onClick={() => {
              everywhere.mutate();
            }}
          >
            Sign out everywhere
          </Button>
        </div>
      </Dialog>
    </section>
  );
}
