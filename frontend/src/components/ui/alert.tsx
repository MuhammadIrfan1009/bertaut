import * as React from "react";
import { cn } from "@/lib/utils";

export function Alert({
  className,
  variant = "default",
  ...props
}: React.HTMLAttributes<HTMLDivElement> & { variant?: "default" | "destructive" | "warning" }) {
  const styles =
    variant === "destructive"
      ? "border-destructive/40 bg-destructive/10 text-destructive"
      : variant === "warning"
        ? "border-amber-300 bg-amber-50 text-amber-900"
        : "border-border bg-muted/50 text-foreground";
  return <div role="alert" className={cn("rounded-lg border p-4 text-sm", styles, className)} {...props} />;
}

export function Progress({ value = 0, className }: { value?: number; className?: string }) {
  const clamped = Math.max(0, Math.min(100, value));
  return (
    <div className={cn("h-2 w-full overflow-hidden rounded-full bg-secondary", className)}>
      <div
        className="h-full bg-primary transition-all duration-300"
        style={{ width: `${clamped}%` }}
      />
    </div>
  );
}
