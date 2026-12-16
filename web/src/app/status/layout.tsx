import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "System status",
  description:
    "Is OpalPOS working? The point of sale app, server, background jobs and email, now and over 90 days.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
