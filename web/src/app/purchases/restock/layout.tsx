import type { Metadata } from "next";

export const metadata: Metadata = { title: "What to order" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
