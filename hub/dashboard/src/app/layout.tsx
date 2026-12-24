import type { Metadata } from "next";
import "./globals.css";

const THEME_BOOT = `try{var t=localStorage.getItem("cc-theme");if(t!=="light"&&t!=="dark")t=matchMedia("(prefers-color-scheme: light)").matches?"light":"dark";document.documentElement.dataset.theme=t}catch(e){document.documentElement.dataset.theme="dark"}`;

export const metadata: Metadata = { title: "Changecubed Feedback", description: "Feedback and Ask questions from every Changecubed app" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        {/* Set the saved (or the system's) theme before the page paints, so it never flashes the wrong one. */}
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
