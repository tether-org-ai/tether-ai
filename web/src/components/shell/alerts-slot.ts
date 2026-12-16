import { createContext, type ReactNode } from "react";

/**
 * Where a screen puts the shell's alerts. The design draws them inside the screen's own column, above its title, so
 * the shell cannot place them itself: it hands them to the screen through this slot, and `Page` renders them.
 */
export const AlertsSlot = createContext<ReactNode>(null);
