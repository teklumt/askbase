"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { signOut } from "next-auth/react";

export function Nav({ organization, isOwner }: { organization: string; isOwner: boolean }) {
  const path = usePathname();
  const links = [
    ["/chat", "Ask"],
    ["/documents", "Documents"],
    ["/usage", "Usage"],
    ...(isOwner ? [["/admin", "Admin"]] : []),
  ] as [string, string][];
  return (
    <header className="border-b border-line bg-paper">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 px-4 sm:px-6">
        <p className="mr-auto flex items-baseline gap-2.5 py-3">
          <span className="text-lg font-bold">Askbase</span>
          <span className="text-muted">{organization}</span>
        </p>
        <nav className="order-last -mx-2 flex w-full sm:order-none sm:w-auto">
          {links.map(([href, label]) => (
            <Link
              key={href}
              href={href}
              aria-current={path.startsWith(href) ? "page" : undefined}
              className="border-b-3 border-transparent px-2.5 py-3 font-semibold text-muted hover:text-ink aria-[current=page]:border-pen aria-[current=page]:text-ink"
            >
              {label}
            </Link>
          ))}
        </nav>
        <button
          className="py-3 text-muted hover:text-ink"
          onClick={() => void signOut({ callbackUrl: "/login" })}
        >
          Sign out
        </button>
      </div>
    </header>
  );
}
