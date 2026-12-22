import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Page } from "../shell/page";
import { Badge } from "./badge";
import { Banner } from "./banner";
import { Button } from "./button";
import { Chip } from "./chip";
import { Dialog } from "./dialog";
import { Field } from "./field";
import { Panel } from "./panel";
import { PasswordMeter } from "./password-meter";
import { Spinner } from "./spinner";
import { StateDot } from "./state-dot";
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

  it("with a button stay for 5 seconds and run it, once, when it is pressed", async () => {
    const undo = vi.fn();
    function Offer() {
      const toast = useToast();
      return (
        <Button
          onClick={() => {
            toast.show("Renamed", "info", { label: "Undo", onClick: undo });
          }}
        >
          Offer
        </Button>
      );
    }
    render(
      <ToastProvider>
        <Offer />
      </ToastProvider>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Offer" }));
    vi.advanceTimersByTime(4_000);
    expect(screen.getByText("Renamed")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(undo).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("Renamed")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Offer" }));
    vi.advanceTimersByTime(5_100);
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "Undo" })).not.toBeInTheDocument();
    });
    expect(undo).toHaveBeenCalledTimes(1);
  });

  it("need their provider", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => undefined);
    expect(() => render(<Shouter />)).toThrow(/ToastProvider/);
    spy.mockRestore();
  });
});

describe("the design's controls", () => {
  it("a release-2 button is shown, disabled, and says when it comes", () => {
    const onClick = vi.fn();
    render(
      <Button releaseTwo onClick={onClick}>
        Import
      </Button>,
    );
    const button = screen.getByRole("button", { name: "Import" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("title", "Comes in release 2");
  });

  it("has the five variants and four sizes of the design", () => {
    render(
      <>
        <Button variant="primary">A</Button>
        <Button variant="quiet" size="xs">
          B
        </Button>
        <Button variant="on-dark" size="sm">
          C
        </Button>
        <Button variant="danger" size="viewer">
          D
        </Button>
      </>,
    );
    expect(screen.getByRole("button", { name: "A" })).toHaveClass("h-10", "bg-ink", "text-white");
    expect(screen.getByRole("button", { name: "B" })).toHaveClass("h-[30px]");
    expect(screen.getByRole("button", { name: "C" })).toHaveClass("h-9", "bg-surface", "font-semibold");
    expect(screen.getByRole("button", { name: "D" })).toHaveClass("h-[38px]", "text-danger");
  });

  it("a chip is a 34 px pill that says whether it is on, and a menu chip says it opens a menu", () => {
    render(
      <>
        <Chip selected>All agents</Chip>
        <Chip menu>Any account</Chip>
      </>,
    );
    const on = screen.getByRole("button", { name: "All agents" });
    expect(on).toHaveAttribute("aria-pressed", "true");
    expect(on).toHaveClass("h-[34px]", "rounded-full", "bg-ink");
    const menu = screen.getByRole("button", { name: "Any account" });
    expect(menu).toHaveAttribute("aria-haspopup", "menu");
    expect(menu).not.toHaveAttribute("aria-pressed");
  });

  it("a state dot always says its state in words", () => {
    render(
      <>
        <StateDot state="same" />
        <StateDot state="differs" />
        <StateDot state="absent" />
      </>,
    );
    expect(screen.getByText("Same")).toBeInTheDocument();
    expect(screen.getByText("Differs")).toBeInTheDocument();
    expect(screen.getByText("Not installed")).toBeInTheDocument();
  });

  it("a banner is a status with an icon, its text and an action", () => {
    render(
      <Banner tone="caution" action={<a href="/x">What this means</a>}>
        The Codex adapter is off.
      </Banner>,
    );
    const banner = screen.getByRole("status");
    expect(banner).toHaveTextContent("The Codex adapter is off.");
    expect(banner).toHaveClass("bg-caution-bg");
    expect(banner.querySelector("svg")).not.toBeNull();
    expect(screen.getByRole("link", { name: "What this means" })).toBeInTheDocument();
  });

  it("a badge has a tag form for Desktop and CLI, and a pill form for what the state is", () => {
    render(
      <>
        <Badge tag>CLI</Badge>
        <Badge tone="success">Signed in</Badge>
      </>,
    );
    expect(screen.getByText("CLI")).toHaveClass("rounded-[4px]", "text-[11.5px]");
    expect(screen.getByText("Signed in")).toHaveClass("bg-success-bg", "text-success-fg");
  });

  it("a panel is a white box with a line and 10 px corners", () => {
    render(<Panel data-testid="p">x</Panel>);
    expect(screen.getByTestId("p")).toHaveClass("bg-surface", "border-line", "rounded-panel");
  });

  it("a page has the 34 px title, its subtitle and its buttons, at the width the design gives", () => {
    render(
      <Page title="Sessions" subtitle="1,284 conversations" width={1240} actions={<Button>Export</Button>}>
        <p>content</p>
      </Page>,
    );
    const title = screen.getByRole("heading", { level: 1, name: "Sessions" });
    expect(title).toHaveClass("text-page-title", "font-display");
    expect(screen.getByText("1,284 conversations")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Export" })).toBeInTheDocument();
    expect(title.closest("[data-page]")).toHaveStyle({ maxWidth: "1240px" });
  });

  it("a dialog has a title, a footer for its buttons, and keeps the 14 px corners", async () => {
    render(
      <Dialog open onOpenChange={() => undefined} title="Delete session" footer={<Button>Delete</Button>}>
        <p>Sure?</p>
      </Dialog>,
    );
    const dialog = await screen.findByRole("dialog", { name: "Delete session" });
    expect(dialog).toHaveClass("rounded-dialog");
    expect(screen.getByRole("button", { name: "Delete" }).closest("[data-dialog-footer]")).not.toBeNull();
  });

  it("a long dialog scrolls its body, so the title and the buttons stay inside the window", async () => {
    render(
      <Dialog open onOpenChange={() => undefined} title="Send to Codex" footer={<Button>Apply</Button>}>
        <p>A long list of warnings</p>
      </Dialog>,
    );
    const dialog = await screen.findByRole("dialog", { name: "Send to Codex" });
    expect(dialog.className).toContain("max-h-[calc(100dvh-2rem)]");
    expect(dialog).toHaveClass("flex", "flex-col");
    const body = screen.getByText("A long list of warnings").parentElement;
    expect(body).toHaveClass("overflow-y-auto", "min-h-0");
    expect(body?.contains(screen.getByRole("button", { name: "Apply" }))).toBe(false);
  });
});

describe("PasswordMeter", () => {
  it("shows an empty bar for no password, and a filled one once there is something to rate", () => {
    const { container, rerender } = render(<PasswordMeter password="" />);
    const fill = () => container.querySelector<HTMLElement>("span > span");
    expect(fill()?.style.width).toBe("0%");
    rerender(<PasswordMeter password="correct horse battery staple" />);
    expect(fill()?.style.width).not.toBe("0%");
  });
});
