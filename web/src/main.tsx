import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import "./styles.css";
import { Providers } from "./providers";
import { createApp } from "./router";

const root = document.getElementById("root");
if (!root) throw new Error("missing #root element");

const { queryClient, router } = createApp();

createRoot(root).render(
  <StrictMode>
    <Providers queryClient={queryClient}>
      <RouterProvider router={router} />
    </Providers>
  </StrictMode>,
);
