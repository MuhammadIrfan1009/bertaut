"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { id } from "@/lib/i18n/id";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/", label: id.nav.home },
  { href: "/analyze", label: id.nav.analyze },
  { href: "/jobs", label: id.nav.jobs },
  { href: "/studio", label: id.nav.studio },
  { href: "/applications", label: id.nav.applications },
  { href: "/workspace", label: id.nav.workspace },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  return (
    <div className="flex min-h-screen flex-col">
      <header className="border-b bg-background">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-4">
          <Link href="/" className="shrink-0 text-lg font-bold tracking-tight text-primary">
            {id.brand.name}.
          </Link>
          <nav className="flex items-center gap-1 overflow-x-auto">
            {NAV_ITEMS.map((item) => {
              const active =
                item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "whitespace-nowrap rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
                    active
                      ? "bg-accent text-accent-foreground"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">{children}</main>

      <footer className="border-t bg-muted/30">
        <div className="mx-auto max-w-6xl px-4 py-6 text-xs text-muted-foreground">
          <p className="font-medium text-foreground">{id.brand.name}.</p>
          <p className="mt-1">{id.brand.disclaimer}</p>
        </div>
      </footer>
    </div>
  );
}
