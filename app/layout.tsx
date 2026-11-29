import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Live Motif Discovery",
  description: "Tempered vs standard Gibbs sampling, streamed over a websocket",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
