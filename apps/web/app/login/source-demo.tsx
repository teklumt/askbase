"use client";

import { useEffect, useRef, useState } from "react";
import { Connector } from "@/components/connector";
import { Passage } from "@/components/passage";

// Real passages from the demo documents (data/seed/docs/returns-policy.md).
const SECTIONS = [
  {
    heading: "Return window",
    text: "You can return most items within 45 days of delivery. The 45 days start on the day the carrier marks the parcel as delivered, not the day you placed the order. Items must be unused, with tags attached and in the original packaging.",
  },
  {
    heading: "Cost of returning an item",
    text: "Returns inside the contiguous United States are free with the prepaid label we email you. Returns from Alaska, Hawaii and Canada have a flat fee of $9.50, taken from the refund. If we sent the wrong item or it arrived faulty, there is no fee from any location.",
  },
];

const QUESTIONS = [
  {
    ask: "When do my 45 days start?",
    quote:
      "The 45 days start on the day the carrier marks the parcel as delivered, not the day you placed the order.",
  },
  {
    ask: "I live in Hawaii. What does a return cost?",
    quote:
      "Returns from Alaska, Hawaii and Canada have a flat fee of $9.50, taken from the refund.",
  },
  {
    ask: "You sent the wrong item. Do I pay?",
    quote:
      "If we sent the wrong item or it arrived faulty, there is no fee from any location.",
  },
];

/** Shows what the product does before anyone signs in: pick a question, see the line. */
export function SourceDemo() {
  const [picked, setPicked] = useState(0);
  const sheet = useRef<HTMLElement>(null);
  const touched = useRef(false);

  // On a short screen the marked line can be below the edge, so bring it into view.
  useEffect(() => {
    if (!touched.current) return;
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    sheet.current
      ?.querySelector("mark")
      ?.scrollIntoView({ block: "nearest", behavior: calm ? "auto" : "smooth" });
  }, [picked]);

  return (
    <section
      aria-label="Try it on a real document"
      className="on-lamp grid content-start gap-7 bg-lamp px-5 pb-12 text-lamp-ink sm:px-10 lg:px-14 lg:pt-12 xl:grid-cols-[16.5rem_minmax(0,36rem)] xl:gap-16"
    >
      <ul className="space-y-2.5 xl:pt-6">
        {QUESTIONS.map((question, index) => (
          <li key={question.ask}>
            <button
              aria-pressed={picked === index}
              data-picked={picked === index || undefined}
              onClick={() => {
                touched.current = true;
                setPicked(index);
              }}
              className="w-full rounded-3xl bg-lamp-raised px-5 py-3.5 text-left font-semibold leading-snug text-lamp-ink transition-colors hover:bg-white/50 aria-pressed:bg-action aria-pressed:text-on-action"
            >
              {question.ask}
            </button>
          </li>
        ))}
      </ul>
      <article ref={sheet} id="demo-sheet" className="sheet px-6 py-7 text-ink sm:px-9 sm:py-8">
        <h2>Returns Policy</h2>
        {SECTIONS.map((section) => (
          <section key={section.heading} className="mt-5 font-source leading-relaxed">
            <h3 className="mb-1 font-sans font-semibold">{section.heading}</h3>
            <Passage key={picked} text={section.text} quote={QUESTIONS[picked]!.quote} />
          </section>
        ))}
      </article>
      <Connector key={picked} from="[data-picked]" to="#demo-sheet mark" within="#demo-sheet" />
    </section>
  );
}
