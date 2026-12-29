"use client";

import { Moon, Sun } from "lucide-react";

export function ThemeToggle({ className = "" }: { className?: string }) {
  function toggle() {
    const root = document.documentElement;
    const next = root.dataset.theme === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    localStorage.setItem("theme", next);
  }
  return (
    <button onClick={toggle} aria-label="Switch between light and dark" className={className}>
      <Moon size={19} className="[[data-theme=dark]_&]:hidden" aria-hidden />
      <Sun size={19} className="hidden [[data-theme=dark]_&]:block" aria-hidden />
    </button>
  );
}
