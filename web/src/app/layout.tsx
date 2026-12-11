import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Stjarna — Gaia DR4 Orbital Discovery Catalog",
  description:
    "Verified Gaia DR4 astrometric and joint radial-velocity orbital discoveries screened, verified, and packaged for academic publication.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen antialiased selection:bg-sky-500/30 selection:text-sky-100">
        {children}
      </body>
    </html>
  );
}
