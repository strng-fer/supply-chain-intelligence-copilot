"use client";

import clsx from "clsx";
import { Bot, ClipboardCheck, FileText, LayoutDashboard, Package, Settings, ShoppingCart, Truck } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth, type Role } from "@/lib/auth";
import { useFilters } from "@/lib/filters";

const ITEMS: { href: string; label: string; icon: typeof Bot; min: Role; hideBelow?: boolean }[] = [
  { href: "/", label: "Overview", icon: LayoutDashboard, min: "VIEWER" },
  { href: "/inventory", label: "Inventory", icon: Package, min: "VIEWER" },
  { href: "/logistics", label: "Logistics", icon: Truck, min: "VIEWER" },
  { href: "/procurement", label: "Procurement", icon: ShoppingCart, min: "VIEWER" },
  { href: "/copilot", label: "AI Copilot", icon: Bot, min: "ANALYST" },
  { href: "/reports", label: "Reports", icon: FileText, min: "ANALYST" },
  { href: "/approvals", label: "Approvals", icon: ClipboardCheck, min: "VIEWER" },
  { href: "/admin", label: "Admin & Audit", icon: Settings, min: "MANAGER", hideBelow: true },
];

export function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const { hasRole } = useAuth();
  const { withFilters } = useFilters();

  return (
    <nav aria-label="Navigasi utama" className="flex flex-col gap-1 p-3">
      {ITEMS.filter((i) => !i.hideBelow || hasRole(i.min)).map((item) => {
        const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
        const allowed = hasRole(item.min);
        const Icon = item.icon;
        const cls = clsx(
          "flex items-center gap-2 rounded-md px-3 py-2 text-sm",
          active ? "bg-accent/10 font-medium text-accent" : "text-ink hover:bg-bg",
          !allowed && "cursor-not-allowed opacity-50 hover:bg-transparent",
        );
        if (!allowed) {
          return (
            <span key={item.href} className={cls} aria-disabled="true" title="Butuh role Analyst">
              <Icon aria-hidden className="h-4 w-4" /> {item.label}
              <span className="sr-only"> (butuh role Analyst)</span>
            </span>
          );
        }
        return (
          <Link key={item.href} href={withFilters(item.href)} className={cls} aria-current={active ? "page" : undefined} onClick={onNavigate}>
            <Icon aria-hidden className="h-4 w-4" /> {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
