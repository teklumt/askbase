export type Range = { start: number; end: number };

const REPLACE: Record<string, string> = {
  "’": "'",
  "‘": "'",
  "“": '"',
  "”": '"',
  "–": "-",
  "—": "-",
};

/**
 * Lowercases, collapses spacing and drops Markdown marks, the same way the API compares quotes
 * (`normalize` in agent/verify.py). It also remembers where each kept character came from.
 */
function normalize(text: string): { text: string; positions: number[] } {
  let out = "";
  const positions: number[] = [];
  for (let i = 0; i < text.length; i++) {
    const char = REPLACE[text[i]!] ?? text[i]!;
    if (/[\s*_`|]/.test(char)) {
      if (out && !out.endsWith(" ")) {
        out += " ";
        positions.push(i);
      }
      continue;
    }
    const lower = char.toLowerCase();
    for (let part = 0; part < lower.length; part++) positions.push(i);
    out += lower;
  }
  return { text: out, positions };
}

/** Finds a quote in a passage. Returns null when it isn't there, and then nothing is marked. */
export function findQuote(passage: string, quote: string): Range | null {
  const source = normalize(passage);
  const wanted = normalize(quote).text.trim();
  const at = wanted ? source.text.indexOf(wanted) : -1;
  if (at < 0) return null;
  return {
    start: source.positions[at]!,
    end: source.positions[at + wanted.length - 1]! + 1,
  };
}
