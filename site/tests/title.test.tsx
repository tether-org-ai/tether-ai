// @vitest-environment jsdom
import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ROTATE_MS, RotatingTitle } from "../app/components/RotatingTitle";

const media = (reduce: boolean) => {
  window.matchMedia = ((query: string) => ({ matches: reduce && query.includes("reduce"), media: query, addEventListener() {}, removeEventListener() {} })) as never;
};
const shown = (el: HTMLElement) => el.querySelector("[data-active]")!.getAttribute("data-word");

beforeEach(() => vi.useFakeTimers());
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("rotating title", () => {
  it("lists sessions, MCPs and Skills, each with an icon, in a single cell so the width never changes", () => {
    media(false);
    const { container } = render(<RotatingTitle />);
    const words = [...container.querySelectorAll("[data-word]")];
    expect(words.map((w) => w.getAttribute("data-word"))).toEqual(["sessions", "MCPs", "Skills"]);
    for (const word of words) expect(word.querySelector("svg")).not.toBeNull();
    expect(new Set(words.map((w) => w.className.match(/text-word-[abc]/)![0])).size).toBe(3);
    expect(container.querySelector("[data-rotating]")!.className).toContain("inline-grid");
  });

  it("changes the word every two seconds and comes back to the first", () => {
    media(false);
    const { container } = render(<RotatingTitle />);
    expect(shown(container)).toBe("sessions");
    act(() => void vi.advanceTimersByTime(ROTATE_MS));
    expect(shown(container)).toBe("MCPs");
    act(() => void vi.advanceTimersByTime(ROTATE_MS));
    expect(shown(container)).toBe("Skills");
    act(() => void vi.advanceTimersByTime(ROTATE_MS));
    expect(shown(container)).toBe("sessions");
    expect(ROTATE_MS).toBe(2000);
  });

  it("stops while the pointer is over it or focus is in the hero", () => {
    media(false);
    const { container, rerender } = render(<RotatingTitle />);
    fireEvent.pointerEnter(container.querySelector("h1")!);
    act(() => void vi.advanceTimersByTime(ROTATE_MS * 3));
    expect(shown(container)).toBe("sessions");
    fireEvent.pointerLeave(container.querySelector("h1")!);
    rerender(<RotatingTitle paused />);
    act(() => void vi.advanceTimersByTime(ROTATE_MS * 3));
    expect(shown(container)).toBe("sessions");
  });

  it("stays on the first word when the visitor asks for less motion", () => {
    media(true);
    const { container } = render(<RotatingTitle />);
    act(() => void vi.advanceTimersByTime(ROTATE_MS * 5));
    expect(shown(container)).toBe("sessions");
  });
});
