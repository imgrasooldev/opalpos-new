import type { Metadata } from "next";

export const metadata: Metadata = { title: "Print labels" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
