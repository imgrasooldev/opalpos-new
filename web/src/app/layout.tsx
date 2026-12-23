import type { Metadata } from "next";
import { Plus_Jakarta_Sans } from "next/font/google";
import { FeedbackProvider } from "@/components/feedback";
import { FormValidation, UiHelpers } from "@/components/form-validation";
import { THEME_SCRIPT } from "@/lib/theme";
import "./globals.css";

// Downloaded at build time and served from our own domain (no Google request in the browser).
const jakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700", "800"],
  variable: "--font-jakarta",
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: "OpalPOS", template: "%s · OpalPOS" },
  description: "Point of sale and back office for smoke and vape shops.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${jakarta.variable} h-full antialiased`}
      suppressHydrationWarning
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="min-h-full flex flex-col">
        <FeedbackProvider>{children}</FeedbackProvider>
        <FormValidation />
        <UiHelpers />
      </body>
    </html>
  );
}
