import type { Metadata } from "next";

export const metadata: Metadata = { title: "Support tickets" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
