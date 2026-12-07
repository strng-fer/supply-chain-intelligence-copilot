"use client";

import clsx from "clsx";
import {
  ClipboardCheck,
  FileText,
  LayoutDashboard,
  MessageSquareText,
  Package,
  Settings,
  ShoppingCart,
  Truck,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth, type Role } from "@/lib/auth";
import { useFilters } from "@/lib/filters";

interface NavItem {
  href: string;
  label: string;
  icon: typeof LayoutDashboard;
  min: Role;
  hideBelow?: boolean;
}

interface NavGroup {
  heading: string;
  items: NavItem[];
}

const GROUPS: NavGroup[] = [
  {
    heading: "Operasional",
    items: [
      { href: "/", label: "Overview", icon: LayoutDashboard, min: "VIEWER" },
      { href: "/inventory", label: "Inventory", icon: Package, min: "VIEWER" },
      { href: "/logistics", label: "Logistics", icon: Truck, min: "VIEWER" },
      { href: "/procurement", label: "Procurement", icon: ShoppingCart, min: "VIEWER" },
    ],
  },
  {
    heading: "Analisis & Keputusan",
    items: [
      { href: "/copilot", label: "AI Copilot", icon: MessageSquareText, min: "ANALYST" },
      { href: "/reports", label: "Reports", icon: FileText, min: "ANALYST" },
      { href: "/approvals", label: "Approvals", icon: ClipboardCheck, min: "VIEWER" },
    ],
  },
  {
    heading: "Tata Kelola",
    items: [{ href: "/admin", label: "Admin & Audit", icon: Settings, min: "MANAGER", hideBelow: true }],
  },
];

export function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const { hasRole } = useAuth();
  const { withFilters } = useFilters();

  return (
    <nav aria-label="Navigasi utama" className="flex flex-col pb-4">
      {GROUPS.map((group) => {
        const visible = group.items.filter((i) => !i.hideBelow || hasRole(i.min));
        if (visible.length === 0) return null;
        return (
          <div key={group.heading} className="mt-2 first:mt-0">
            <p className="px-4 pb-1.5 pt-3 font-mono text-[10px] uppercase tracking-[0.08em] text-ink-subtle">
              {group.heading}
            </p>
            <div className="flex flex-col">
              {visible.map((item) => {
                const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
                const allowed = hasRole(item.min);
                const Icon = item.icon;
                const cls = clsx(
                  "flex min-h-[44px] items-center gap-2.5 rounded-none border-l-[3px] px-4 py-2.5 text-sm transition-colors",
                  active
                    ? "border-primary bg-navy-panel font-medium text-white"
                    : "border-transparent text-ink-pale hover:bg-navy-card hover:text-white",
                  !allowed && "cursor-not-allowed text-ink-subtle/80 hover:bg-transparent hover:text-ink-subtle/80",
                );
                if (!allowed) {
                  return (
                    <span key={item.href} className={cls} aria-disabled="true" title="Butuh role Analyst">
                      <Icon aria-hidden className="h-4 w-4 shrink-0" />
                      <span>{item.label}</span>
                      <span className="ml-auto border border-navy-panel px-1.5 py-0.5 font-mono text-[10px] uppercase text-ink-subtle">
                        Analyst
                      </span>
                      <span className="sr-only"> (butuh role Analyst)</span>
                    </span>
                  );
                }
                return (
                  <Link
                    key={item.href}
                    href={withFilters(item.href)}
                    className={cls}
                    aria-current={active ? "page" : undefined}
                    onClick={onNavigate}
                  >
                    <Icon aria-hidden className="h-4 w-4 shrink-0" />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </div>
          </div>
        );
      })}
    </nav>
  );
}
