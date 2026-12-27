import { useMutation, useQueryClient } from "@tanstack/react-query";

import { describeError } from "../lib/problem";
import { rebuildIndex } from "../lib/search-index";
import { Button, type ButtonProps } from "./ui/button";
import { useToast } from "./ui/use-toast";

/** One click, no question: only Tether.ai's own copy of the sessions is made again, and nothing can be lost. */
export function RebuildIndexButton({ size }: Pick<ButtonProps, "size">) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const rebuild = useMutation({
    mutationFn: rebuildIndex,
    onSuccess: async () => {
      toast.show("Reading your sessions again. The lists fill up as it goes.");
      await queryClient.invalidateQueries({ queryKey: ["system"] });
    },
    onError: (error) => {
      toast.show(describeError(error), "error");
    },
  });
  return (
    <Button
      {...(size === undefined ? {} : { size })}
      busy={rebuild.isPending}
      onClick={() => {
        rebuild.mutate();
      }}
    >
      Rebuild the index
    </Button>
  );
}
