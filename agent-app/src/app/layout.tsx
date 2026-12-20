import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "智营 SmartOps",
  description: "电商智能运营平台，覆盖选品、谈判、数据分析和运营协作。",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN" suppressHydrationWarning>
      <body className="font-sans antialiased bg-background text-foreground">
        {children}
      </body>
    </html>
  );
}
