import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = { title: "Changecubed Feedback", description: "Feedback and Ask questions from every Changecubed app" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
