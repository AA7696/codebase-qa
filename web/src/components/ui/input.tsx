import { cn } from "@/lib/cn";

export function Input({ className, ...props }: React.ComponentProps<"input">) {
  return (
    <input
      className={cn(
        "h-10 w-full rounded-md border border-edge bg-transparent px-3 text-ink",
        "focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-link",
        "disabled:opacity-50",
        className,
      )}
      {...props}
    />
  );
}
