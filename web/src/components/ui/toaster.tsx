"use client";

import { useTheme } from "next-themes";
import { Toaster as Sonner } from "sonner";

/** Toasts follow the app's theme. Use `toast("Repository added")` from "sonner" to show one. */
export function Toaster() {
  const { resolvedTheme } = useTheme();
  return (
    <Sonner
      theme={resolvedTheme === "dark" ? "dark" : "light"}
      position="bottom-right"
      toastOptions={{ style: { fontFamily: "var(--font-sans)" } }}
    />
  );
}
