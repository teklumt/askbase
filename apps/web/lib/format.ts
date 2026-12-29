const whole = new Intl.NumberFormat("en-US");
const short = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });

export const count = (value: number) => whole.format(value);
export const tokens = (value: number) => short.format(value);
export const ms = (value: number) =>
  value < 1000 ? `${Math.round(value)} ms` : `${(value / 1000).toFixed(1)} s`;
export const usd = (value: number) =>
  value === 0 ? "$0" : `$${value.toFixed(value < 0.1 ? 4 : 2)}`;
export const day = (value: string) =>
  new Date(value).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
