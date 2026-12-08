import type { Metadata } from "next";

export const metadata: Metadata = { title: "Shop health" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
