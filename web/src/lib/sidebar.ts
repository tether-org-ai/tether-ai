import { useState } from "react";

const KEY = "tether.sidebar";

function storedHidden(): boolean {
  try {
    return localStorage.getItem(KEY) === "hidden";
  } catch {
    return false; // The browser refuses storage: the sidebar just starts open.
  }
}

/** Whether the sidebar is hidden, and how to change it. The choice is kept in this browser. */
export function useSidebarHidden(): [hidden: boolean, toggle: () => void] {
  const [hidden, setHidden] = useState(storedHidden);
  function toggle() {
    setHidden(!hidden);
    try {
      localStorage.setItem(KEY, hidden ? "shown" : "hidden");
    } catch {
      // It still changes on this page, it is only not remembered.
    }
  }
  return [hidden, toggle];
}
