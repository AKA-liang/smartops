"use client";

import { cn } from "@/lib/utils";

type TabsProps = { tabs: { key: string; label: string }[]; active: string; onChange: (key: string) => void; className?: string };

export function Tabs({ tabs, active, onChange, className }: TabsProps) {
  return (
    <div className={cn("flex border-b border-border", className)}>
      {tabs.map((tab) => (
        <button
          key={tab.key}
          onClick={() => onChange(tab.key)}
          className={cn(
            "px-4 py-2.5 text-sm font-medium transition-colors relative",
            active === tab.key
              ? "text-foreground"
              : "text-muted-foreground hover:text-foreground",
          )}
        >
          {tab.label}
          {active === tab.key && (
            <div className="absolute bottom-0 left-4 right-4 h-0.5 bg-primary rounded-full" />
          )}
        </button>
      ))}
    </div>
  );
}
