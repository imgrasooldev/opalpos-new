import type { Metadata } from "next";

export const metadata: Metadata = { title: "Join", robots: { index: false } };

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
