import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Badge } from "./badge";
import { Button } from "./button";
import { Dialog } from "./dialog";
import { Field } from "./field";
import { Spinner } from "./spinner";
import { Table, Td, Th } from "./table";
import { Tabs } from "./tabs";
import { ToastProvider } from "./toast";
import { useToast } from "./use-toast";

describe("Button", () => {
  it("is a plain button that does not submit a form by accident", () => {
    render(<Button>Save</Button>);
    expect(screen.getByRole("button", { name: "Save" })).toHaveAttribute("type", "button");
  });

  it("ignores clicks while busy and says so", async () => {
    const onClick = vi.fn();
    render(
      <Button busy onClick={onClick}>
        Save
      </Button>,
    );
    const button = screen.getByRole("button", { name: "Save" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
    await userEvent.click(button);
    expect(onClick).not.toHaveBeenCalled();
  });
});

describe("Field", () => {
  it("ties the label, hint and error to the input", () => {
    render(<Field label="Username" hint="Letters and digits" error="Too short" />);
    const input = screen.getByLabelText("Username");
    expect(input).toHaveAttribute("aria-invalid", "true");
    const described = (input.getAttribute("aria-describedby") ?? "").split(" ");
    expect(described).toHaveLength(2);
    expect(document.getElementById(described[0] ?? "")).toHaveTextContent("Letters and digits");
    expect(screen.getByRole("alert")).toHaveTextContent("Too short");
  });

  it("has no description or invalid mark when there is nothing to say", () => {
    render(<Field label="Name" />);
    const input = screen.getByLabelText("Name");
    expect(input).not.toHaveAttribute("aria-describedby");
    expect(input).not.toHaveAttribute("aria-invalid");
  });
});

function Opener() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button
        onClick={() => {
          setOpen(true);
        }}
      >
        Open it
      </Button>
      <Dialog open={open} onOpenChange={setOpen} title="Sure?" description="This changes nothing yet.">
        <Button>Inside</Button>
      </Dialog>
    </>
  );
}

describe("Dialog", () => {
  it("opens with a title, keeps focus inside, closes on Escape and gives focus back", async () => {
    render(<Opener />);
    const opener = screen.getByRole("button", { name: "Open it" });
    await userEvent.click(opener);
    const dialog = await screen.findByRole("dialog", { name: "Sure?" });
    expect(dialog).toHaveAccessibleDescription("This changes nothing yet.");
    await userEvent.tab();
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    await userEvent.tab();
    expect(dialog).toContainElement(document.activeElement as HTMLElement);
    await userEvent.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
    await waitFor(() => {
      expect(opener).toHaveFocus();
    });
  });
});

describe("Tabs", () => {
  it("shows one panel and moves with the arrow keys", async () => {
    render(
      <Tabs
        label="Views"
        items={[
          { value: "form", label: "Form", content: <p>the form</p> },
          { value: "json", label: "JSON", content: <p>the json</p> },
        ]}
      />,
    );
    expect(screen.getByRole("tablist", { name: "Views" })).toBeInTheDocument();
    expect(screen.getByText("the form")).toBeVisible();
    screen.getByRole("tab", { name: "Form" }).focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "JSON" })).toHaveFocus();
    await userEvent.keyboard("{Enter}");
    expect(await screen.findByText("the json")).toBeVisible();
  });
});

describe("Table", () => {
  it("has column headers with a scope", () => {
    render(
      <Table>
        <thead>
          <tr>
            <Th>Name</Th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <Td>claude</Td>
          </tr>
        </tbody>
      </Table>,
    );
    expect(screen.getByRole("columnheader", { name: "Name" })).toHaveAttribute("scope", "col");
    expect(screen.getByRole("cell", { name: "claude" })).toBeInTheDocument();
  });
});

describe("Badge and Spinner", () => {
  it("say what they mean in words", () => {
    render(
      <>
        <Badge tone="danger">Failed</Badge>
        <Spinner label="Loading sessions" />
      </>,
    );
    expect(screen.getByText("Failed")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Loading sessions…");
  });
});

function Shouter() {
  const toast = useToast();
  return (
    <>
      <Button
        onClick={() => {
          toast.show("Saved");
        }}
      >
        Say
      </Button>
      <Button
        onClick={() => {
          toast.show("Broken", "error");
        }}
      >
        Break
      </Button>
    </>
  );
}

describe("Toasts", () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("appear in a live region and fade after a few seconds", async () => {
    render(
      <ToastProvider>
        <Shouter />
      </ToastProvider>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Say" }));
    expect(screen.getByText("Saved")).toBeInTheDocument();
    expect(screen.getByText("Saved").parentElement).toHaveAttribute("aria-live", "polite");
    await userEvent.click(screen.getByRole("button", { name: "Break" }));
    expect(screen.getByText("Broken")).toBeInTheDocument();
    vi.advanceTimersByTime(7_000);
    await waitFor(() => {
      expect(screen.queryByText("Saved")).not.toBeInTheDocument();
    });
    expect(screen.queryByText("Broken")).not.toBeInTheDocument();
  });

  it("need their provider", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => undefined);
    expect(() => render(<Shouter />)).toThrow(/ToastProvider/);
    spy.mockRestore();
  });
});
