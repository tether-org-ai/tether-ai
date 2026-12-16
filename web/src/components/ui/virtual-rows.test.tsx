import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { VirtualRows } from "./virtual-rows";

const renderRows = (props: Partial<Parameters<typeof VirtualRows>[0]> = {}) =>
  render(
    <div role="table" aria-label="Rows">
      <VirtualRows count={10_000} rowHeight={40} renderRow={(index) => <div role="row">Row {index}</div>} {...props} />
    </div>,
  );

describe("VirtualRows", () => {
  it("renders a window of a 10,000-row list, not all of it", () => {
    renderRows();
    const rows = screen.getAllByRole("row");
    expect(rows.length).toBeGreaterThan(10);
    expect(rows.length).toBeLessThan(40);
    expect(screen.getByText("Row 0")).toBeInTheDocument();
    expect(screen.queryByText("Row 5000")).not.toBeInTheDocument();
  });

  it("is as tall as every row together, so the scroll bar is true", () => {
    const { container } = renderRows();
    const inner = container.querySelector<HTMLElement>('[role="rowgroup"] > div');
    expect(inner?.style.height).toBe("400000px");
  });

  it("asks for more only when the end is near", () => {
    const onNearEnd = vi.fn();
    const { unmount } = renderRows({ onNearEnd });
    expect(onNearEnd).not.toHaveBeenCalled();
    unmount();
    renderRows({ count: 30, onNearEnd });
    expect(onNearEnd).toHaveBeenCalled();
  });

  it("renders nothing, and does not ask for more, with no rows", () => {
    const onNearEnd = vi.fn();
    renderRows({ count: 0, onNearEnd });
    expect(screen.queryAllByRole("row")).toHaveLength(0);
    expect(onNearEnd).not.toHaveBeenCalled();
  });
});
