"use client";

import {
  ChartColumn,
  FileText,
  LogOut,
  MessageSquareText,
  Plus,
  Settings2,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { signOut } from "next-auth/react";
import { useConversations } from "@/lib/conversations";
import { Logo } from "./logo";
import { ThemeToggle } from "./theme-toggle";

type Props = {
  organization: string;
  name: string;
  isOwner: boolean;
  children: React.ReactNode;
};

const LINKS: [string, string, LucideIcon][] = [
  ["/chat", "Ask", MessageSquareText],
  ["/documents", "Documents", FileText],
  ["/usage", "Usage", ChartColumn],
];

/** A sage sidebar on a wide screen. On a phone, a top bar and tabs at the bottom. */
export function Shell({ organization, name, isOwner, children }: Props) {
  const path = usePathname();
  const open = useSearchParams().get("c");
  const conversations = useConversations();
  const links = isOwner ? [...LINKS, ["/admin", "Admin", Settings2] as const] : LINKS;
  const leave = () => void signOut({ callbackUrl: "/login" });
  const lampButton =
    "inline-flex size-11 items-center justify-center rounded-full text-lamp-muted transition-colors hover:bg-lamp-raised hover:text-lamp-ink";

  return (
    <div className="flex h-dvh flex-col lg:grid lg:bg-lamp lg:grid-cols-[16.5rem_minmax(0,1fr)]">
      <header className="on-lamp flex items-center bg-lamp py-1.5 pl-4 pr-2 text-lamp-ink lg:hidden">
        <Logo className="mr-auto text-lg" />
        <Link href="/chat" aria-label="New question" className={lampButton}>
          <Plus size={21} aria-hidden />
        </Link>
        <ThemeToggle className={lampButton} />
        <button aria-label="Sign out" onClick={leave} className={lampButton}>
          <LogOut size={18} aria-hidden />
        </button>
      </header>

      <div className="on-lamp hidden min-h-0 flex-col bg-lamp p-4 text-lamp-ink lg:flex">
        <Logo className="px-2 pt-2" />
        <Link
          href="/chat"
          className="mt-7 flex min-h-11 items-center gap-2.5 rounded-full bg-action px-4 font-semibold text-on-action transition-colors hover:bg-action-strong"
        >
          <Plus size={18} aria-hidden />
          New question
        </Link>
        <nav aria-label="Main" className="mt-4 space-y-1">
          {links.map(([href, label, Icon]) => (
            <Link
              key={href}
              href={href}
              aria-current={path.startsWith(href) ? "page" : undefined}
              className="flex min-h-11 items-center gap-3 rounded-full px-4 font-semibold text-lamp-muted transition-colors hover:text-lamp-ink aria-[current=page]:bg-lamp-raised aria-[current=page]:text-lamp-ink"
            >
              <Icon size={18} aria-hidden />
              {label}
            </Link>
          ))}
        </nav>
        <div className="-mx-1 mt-7 min-h-0 flex-1 overflow-y-auto px-1">
          {conversations.length > 0 && (
            <>
              <h2 className="px-4 pb-1.5 font-sans text-sm font-semibold text-lamp-muted">Earlier</h2>
              <ul>
                {conversations.map((item) => (
                  <li key={item.id}>
                    <Link
                      href={`/chat?c=${item.id}`}
                      aria-current={item.id === open ? "true" : undefined}
                      className="block truncate rounded-full px-4 py-2 text-[0.95rem] text-lamp-muted transition-colors hover:text-lamp-ink aria-[current]:bg-lamp-raised aria-[current]:text-lamp-ink"
                    >
                      {item.title}
                    </Link>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
        <div className="mt-3 flex items-center border-t border-lamp-raised pt-3">
          <p className="min-w-0 flex-1 px-2 leading-tight">
            <span className="block truncate font-semibold">{organization}</span>
            <span className="block truncate text-sm text-lamp-muted">{name}</span>
          </p>
          <ThemeToggle className={lampButton} />
          <button aria-label="Sign out" onClick={leave} className={lampButton}>
            <LogOut size={18} aria-hidden />
          </button>
        </div>
      </div>

      <div id="content" className="min-h-0 flex-1 overflow-y-auto bg-ground lg:my-3 lg:mr-3 lg:rounded-[2rem]">
        {children}
      </div>

      <nav
        aria-label="Main"
        className="flex border-t border-line bg-paper pb-[env(safe-area-inset-bottom)] lg:hidden"
      >
        {links.map(([href, label, Icon]) => (
          <Link
            key={href}
            href={href}
            aria-current={path.startsWith(href) ? "page" : undefined}
            className="flex flex-1 flex-col items-center group gap-0.5 py-2 text-sm font-semibold text-muted aria-[current=page]:text-action"
          >
            <span className="rounded-full px-4 py-0.5 transition-colors group-aria-[current=page]:bg-soft">
              <Icon size={20} aria-hidden />
            </span>
            {label}
          </Link>
        ))}
      </nav>
    </div>
  );
}
