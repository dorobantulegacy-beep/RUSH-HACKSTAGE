import type { Metadata } from "next";
import {
  Bebas_Neue,
  Bricolage_Grotesque,
  Inter,
  Montserrat,
  Space_Grotesk,
  Syne,
} from "next/font/google";
import "./globals.css";
import { RushCollage } from "@/features/theme-preview/RushBackdrop";

const bricolage = Bricolage_Grotesque({
  variable: "--font-bricolage",
  subsets: ["latin", "latin-ext"],
  weight: ["400", "500", "600", "700", "800"],
  display: "swap",
});

/* Festival brand fonts — used by Brand DNA previews and rendered covers */
const spaceGrotesk = Space_Grotesk({ variable: "--font-space", subsets: ["latin", "latin-ext"], display: "swap" });
const montserrat = Montserrat({ variable: "--font-montserrat", subsets: ["latin", "latin-ext"], display: "swap" });
const syne = Syne({ variable: "--font-syne", subsets: ["latin", "latin-ext"], display: "swap" });
const inter = Inter({ variable: "--font-inter", subsets: ["latin", "latin-ext"], display: "swap" });
const bebas = Bebas_Neue({ variable: "--font-bebas", weight: "400", subsets: ["latin", "latin-ext"], display: "swap" });

export const metadata: Metadata = {
  title: "rush — Stage to Social in Seconds",
  description:
    "Drop raw festival media straight from the stage. Get on-brand Reels, Carousels, and copy ready to publish in seconds.",
  icons: {
    icon: [
      { url: "/brand/rush-icon.png", type: "image/png" },
      { url: "/favicon.ico" },
    ],
    apple: "/brand/rush-icon.png",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${bricolage.variable} ${spaceGrotesk.variable} ${montserrat.variable} ${syne.variable} ${inter.variable} ${bebas.variable} h-full antialiased`}>
      <body className="min-h-full text-ink selection:bg-accent selection:text-on-accent">
        <RushCollage />
        {children}
      </body>
    </html>
  );
}
