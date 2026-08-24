import {
  CandlestickChart,
  Gem,
  LayoutDashboard,
  ListFilter,
  Radar,
  ScrollText,
  Settings2,
  SquareActivity,
  type LucideIcon,
} from "lucide-react";

export type AppRoute = {
  path: string;
  page: "landing" | "dashboard" | "settings" | "trading_chart" | "events" | "trade_log" | "signal_preview" | "signal_logs";
  label: string;
  title: string;
  icon: LucideIcon;
};

export const APP_ROUTES: AppRoute[] = [
  {
    path: "/",
    page: "landing",
    label: "Home",
    title: "TradeNest",
    icon: Gem,
  },
  {
    path: "/dashboard",
    page: "dashboard",
    label: "Dashboard",
    title: "Dashboard",
    icon: LayoutDashboard,
  },
  {
    path: "/settings",
    page: "settings",
    label: "Settings",
    title: "Instrument settings",
    icon: Settings2,
  },
  {
    path: "/trading-chart",
    page: "trading_chart",
    label: "Trading chart",
    title: "Trading chart",
    icon: CandlestickChart,
  },
  {
    path: "/trade-log",
    page: "trade_log",
    label: "Trade log",
    title: "Trade & exit log",
    icon: ScrollText,
  },
     {
    path: "/signal-checklist",
    page: "signal_preview",
    label: "Signal checklist",
    title: "Signal checklist (preview)",
    icon: Radar,
  },
  {
    path: "/events",
    page: "events",
    label: "Events",
    title: "Live System Events",
    icon: ListFilter,
  },
  {
    path: "/signal-logs",
    page: "signal_logs",
    label: "Signal logs",
    title: "Signal evaluation logs",
    icon: SquareActivity,
  },
];

export function routeTitle(pathname: string): string {
  return APP_ROUTES.find((r) => r.path === pathname)?.title ?? "Trading Bot";
}
