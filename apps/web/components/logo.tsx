/** Three lines of text, one of them highlighted. */
export function Logo({ className = "" }: { className?: string }) {
  return (
    <span className={`wide flex items-center gap-2.5 text-xl ${className}`}>
      <svg viewBox="0 0 24 22" className="h-6 w-6.5" aria-hidden>
        <path
          d="M2 3h20M2 19h12"
          stroke="currentColor"
          strokeWidth="3.4"
          strokeLinecap="round"
        />
        <path d="M0 11h24" stroke="var(--marker)" strokeWidth="7" />
      </svg>
      Askbase
    </span>
  );
}
