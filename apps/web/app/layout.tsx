import type { Metadata, Viewport } from "next";
import "@fontsource-variable/mona-sans/wdth.css";
import "@fontsource-variable/literata/wght.css";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Askbase", template: "%s | Askbase" },
  description: "Answers from your company's documents, with the passage each one came from.",
};
export const viewport: Viewport = { themeColor: "#0d3a2e" };

// Runs before the first paint, so a dark page never flashes white.
const THEME = `try{var t=localStorage.getItem("theme")||(matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light");document.documentElement.dataset.theme=t}catch(e){}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
