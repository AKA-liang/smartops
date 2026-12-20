import Link from "next/link";
import { cn } from "@/lib/utils";
import { type LucideIcon } from "lucide-react";

export interface FeatureItem {
  href: string;
  label: string;
  description: string;
  icon: LucideIcon;
  soon?: boolean;
}

export function FeatureCard({ item }: { item: FeatureItem }) {
  const Icon = item.icon;

  const card = (
    <div
      className={cn(
        "group relative rounded-xl p-6 h-full transition-all duration-200",
        "glass-card hover:shadow-md hover:-translate-y-0.5 cursor-pointer",
      )}
    >
      <div className="flex items-start gap-4">
        <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary/10 group-hover:bg-primary/15 transition-colors">
          <Icon className="size-5 text-primary" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <h3 className="text-sm font-semibold text-foreground">{item.label}</h3>
            {item.soon && (
              <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-muted text-muted-foreground font-medium">
                即将推出
              </span>
            )}
          </div>
          <p className="text-xs text-muted-foreground mt-1.5 leading-relaxed">{item.description}</p>
        </div>
        <div className="shrink-0 text-muted-foreground/30 group-hover:text-primary transition-colors">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
            <path d="M6 4L10 8L6 12" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </div>
      </div>
    </div>
  );

  return <Link href={item.href} className="block h-full">{card}</Link>;
}
