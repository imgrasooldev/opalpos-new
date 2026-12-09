import type { Metadata } from "next";

export const metadata: Metadata = { title: "Item library" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
