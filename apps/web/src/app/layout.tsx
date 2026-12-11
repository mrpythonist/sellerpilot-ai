import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "SellerPilot AI",
  description: "Agentic ecommerce operations for sellers on eBay, Amazon, Shopify and wholesale platforms.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="border-b bg-white">
          <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3">
            <a href="/" className="text-lg font-semibold">SellerPilot AI</a>
            <nav className="flex gap-4 text-sm">
              <a href="/dashboard">Dashboard</a>
              <a href="/pricing">Pricing</a>
              <a href="/demo">Demo</a>
              <a href="/help">Help</a>
              <a href="/login">Log in</a>
              <a href="/register">Register</a>
            </nav>
          </div>
        </header>
        <main className="mx-auto max-w-5xl px-4 py-8">{children}</main>
      </body>
    </html>
  );
}
