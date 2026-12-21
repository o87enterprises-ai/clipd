import type { Metadata } from "next";
import "./globals.css";

const SITE = "https://clipd-8lo.pages.dev";
const TITLE = "Clip'd: turn long videos into Shorts, credit every creator";
const DESC = "Find the most replayed moments, brand them, add music and credit the creator, then post to YouTube Shorts. Open source.";

export const metadata: Metadata = {
  metadataBase: new URL(SITE),
  title: TITLE,
  description: DESC,
  icons: { icon: "/favicon.png", apple: "/apple-touch-icon.png" },
  openGraph: { title: TITLE, description: DESC, url: SITE, siteName: "Clip'd", type: "website",
    images: [{ url: "/og.png", width: 1200, height: 630, alt: "Clip'd logo" }] },
  twitter: { card: "summary_large_image", title: TITLE, description: DESC, images: ["/og.png"] },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <script src="https://o87-portfolio.pages.dev/o87-tour-agent.js" defer />
      </head>
      <body>{children}</body>
    </html>
  );
}
