"use client";

import { useEffect, useRef } from "react";

/**
 * A highlighter line from one element to another, such as from a citation to the words it
 * quotes. It follows both when the page scrolls. Give it a new `key` to draw it again.
 */
export function Connector({ from, to, within }: { from: string; to: string; within: string }) {
  const path = useRef<SVGPathElement>(null);

  useEffect(() => {
    const draw = () => {
      const line = path.current;
      const start = document.querySelector(from)?.getBoundingClientRect();
      // The line of the quote that starts furthest left, so the curve stays in the margin.
      const lines = [...(document.querySelector(to)?.getClientRects() ?? [])];
      const end = lines.sort((a, b) => a.left - b.left)[0];
      const box = document.querySelector(within)?.getBoundingClientRect();
      if (!line) return;
      if (!start || !end || !box || end.left < start.right) {
        line.setAttribute("d", "");
        return;
      }
      const x1 = start.right + 4;
      const y1 = start.top + start.height / 2;
      const x2 = end.left;
      // When the quote is scrolled out of view, the line stops at the edge of the sheet.
      const y2 = Math.min(Math.max(end.top + end.height / 2, box.top + 8), box.bottom - 8);
      const bend = (x2 - x1) * 0.6;
      line.setAttribute("d", `M${x1} ${y1} C${x1 + bend} ${y1} ${x2 - bend} ${y2} ${x2} ${y2}`);
    };

    // The sheet may still be scrolling to the quote or loading, so keep up for a moment.
    let frame = 0;
    const until = performance.now() + 2000;
    const follow = () => {
      draw();
      if (performance.now() < until) frame = requestAnimationFrame(follow);
    };
    follow();
    window.addEventListener("scroll", draw, true);
    window.addEventListener("resize", draw);
    const changes = new ResizeObserver(draw);
    changes.observe(document.body);
    const box = document.querySelector(within);
    if (box) changes.observe(box);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", draw, true);
      window.removeEventListener("resize", draw);
      changes.disconnect();
    };
  }, [from, to, within]);

  return (
    <svg
      aria-hidden
      className="connector pointer-events-none fixed inset-0 z-20 hidden h-full w-full lg:block"
    >
      <path
        ref={path}
        pathLength={1}
        fill="none"
        stroke="var(--marker)"
        strokeWidth={5}
        strokeLinecap="round"
      />
    </svg>
  );
}
