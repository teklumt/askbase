import type { Metadata } from "next";
import "@fontsource-variable/atkinson-hyperlegible-next/wght.css";
import "@fontsource-variable/literata/wght.css";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Askbase", template: "%s | Askbase" },
  description: "Answers from your company's documents, with the passage each one came from.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
