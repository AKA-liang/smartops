"use client";

import { Sidebar } from "./sidebar";
import { Header } from "./header";
import { GlobalBroadcast } from "./global-broadcast";

export function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar />
      <div className="flex-1 flex flex-col min-w-0">
        <Header />
        <GlobalBroadcast />
        <main className="flex-1 overflow-auto">{children}</main>
      </div>
    </div>
  );
}
