import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ANIME STORYVERSE AI — 3D Anime Animation Studio",
  description: "Real 3D anime character skeletal animation powered by Blender Python API & FFmpeg",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col font-sans">{children}</body>
    </html>
  );
}
