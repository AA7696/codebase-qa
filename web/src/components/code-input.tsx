"use client";

import { useState } from "react";

import { cn } from "@/lib/cn";

const LENGTH = 6;

/**
 * The 6-digit code as six boxes. It is one real input laid over the boxes, so pasting the
 * whole code, the phone's "from Messages/Mail" autofill and screen readers all work as for
 * any single field; the boxes only draw what is typed.
 */
export function CodeInput({
  id,
  value,
  onChange,
  describedBy,
}: {
  id: string;
  value: string;
  onChange: (digits: string) => void;
  describedBy?: string;
}) {
  const [focused, setFocused] = useState(false);
  const active = Math.min(value.length, LENGTH - 1);

  return (
    <div className="relative">
      <div aria-hidden className="grid grid-cols-6 gap-2">
        {Array.from({ length: LENGTH }, (_, i) => (
          <div
            key={i}
            className={cn(
              "flex h-14 items-center justify-center rounded-lg border font-mono text-2xl font-semibold",
              focused && i === active ? "border-link outline-2 outline-link" : "border-edge",
              value[i] && "bg-rule/30",
            )}
          >
            {value[i] ?? ""}
          </div>
        ))}
      </div>
      <input
        id={id}
        name="code"
        value={value}
        onChange={(event) => onChange(event.target.value.replace(/\D/g, "").slice(0, LENGTH))}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="\d{6}"
        title="The 6 digits from the email"
        required
        aria-describedby={describedBy}
        className="absolute inset-0 h-full w-full cursor-text text-base opacity-0"
      />
    </div>
  );
}
