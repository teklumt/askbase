import { Fragment, type ReactNode } from "react";
import { findQuote, type Range } from "@/lib/highlight";

type Line = { text: string; start: number };

function toLines(text: string): Line[] {
  const lines: Line[] = [];
  let start = 0;
  for (const line of text.split("\n")) {
    lines.push({ text: line, start });
    start += line.length + 1;
  }
  return lines;
}

/** Bold marks are dropped or applied, and the part inside `range` is highlighted. */
function inline(line: Line, range: Range | null): ReactNode {
  const parts: ReactNode[] = [];
  let bold = false;
  let position = line.start;
  for (const piece of line.text.split(/(\*\*)/)) {
    const start = position;
    position += piece.length;
    if (piece === "**") {
      bold = !bold;
      continue;
    }
    if (!piece) continue;
    const from = range ? Math.min(Math.max(range.start - start, 0), piece.length) : 0;
    const to = range ? Math.min(Math.max(range.end - start, 0), piece.length) : 0;
    const content =
      from < to ? (
        <>
          {piece.slice(0, from)}
          <mark>{piece.slice(from, to)}</mark>
          {piece.slice(to)}
        </>
      ) : (
        piece
      );
    parts.push(
      bold ? <strong key={start}>{content}</strong> : <Fragment key={start}>{content}</Fragment>,
    );
  }
  return parts;
}

function cells(line: Line): Line[] {
  const found: Line[] = [];
  let start = line.start;
  for (const text of line.text.split("|")) {
    found.push({ text, start });
    start += text.length + 1;
  }
  // "| a | b |" has an empty piece at each end.
  return found.slice(1, -1);
}

const isTable = (line: Line) => /^\s*\|.*\|\s*$/.test(line.text);
const isRule = (line: Line) => /^[\s|:-]+$/.test(line.text);
const BULLET = /^\s*(?:[-*]|\d+\.)\s+/;

/**
 * Renders the small part of Markdown the documents and answers use: paragraphs, bold, lists
 * and tables. Everything goes through React as text, so markup in a document stays text.
 */
export function Passage({ text, quote }: { text: string; quote?: string }) {
  const range = quote ? findQuote(text, quote) : null;
  const lines = toLines(text);
  const blocks: ReactNode[] = [];
  for (let i = 0; i < lines.length; ) {
    const line = lines[i]!;
    const group: Line[] = [];
    const take = (test: (line: Line) => boolean) => {
      while (i < lines.length && test(lines[i]!)) group.push(lines[i++]!);
    };
    if (!line.text.trim()) {
      i++;
    } else if (isTable(line)) {
      take(isTable);
      const [head, ...rows] = group.filter((row) => !isRule(row));
      blocks.push(
        <div key={line.start} className="overflow-x-auto">
          <table className="table w-full text-[0.95em]">
            <thead>
              <tr>
                {cells(head!).map((cell) => (
                  <th key={cell.start}>{inline(cell, range)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.start}>
                  {cells(row).map((cell) => (
                    <td key={cell.start}>{inline(cell, range)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
    } else if (BULLET.test(line.text)) {
      take((next) => BULLET.test(next.text));
      const List = /^\s*\d/.test(line.text) ? "ol" : "ul";
      blocks.push(
        <List
          key={line.start}
          className={`space-y-1 pl-5 ${List === "ol" ? "list-decimal" : "list-disc"}`}
        >
          {group.map((item) => {
            const marker = BULLET.exec(item.text)![0].length;
            const rest = { text: item.text.slice(marker), start: item.start + marker };
            return <li key={item.start}>{inline(rest, range)}</li>;
          })}
        </List>,
      );
    } else {
      take((next) => !!next.text.trim() && !isTable(next) && !BULLET.test(next.text));
      blocks.push(
        <p key={line.start}>
          {group.map((part, index) => (
            <Fragment key={part.start}>
              {index > 0 && " "}
              {inline(part, range)}
            </Fragment>
          ))}
        </p>,
      );
    }
  }
  return <div className="space-y-3">{blocks}</div>;
}
