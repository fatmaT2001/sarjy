import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Sarjy — a voice in your corner",
  description: "A thoughtful voice assistant that remembers what matters to you.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
