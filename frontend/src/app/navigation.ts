import {
  BarChart3,
  Brain,
  Boxes,
  Database,
  Gauge,
  GitBranch,
  Lightbulb,
  Settings,
  ShoppingCart,
  Users,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  path: string;
  label: string;
  icon: LucideIcon;
  /** Development phase that delivers this module (see docs/development/roadmap). */
  phase: number;
}

/** Main navigation - shared by sidebar and route table. */
export const NAV_ITEMS: NavItem[] = [
  { path: "/", label: "Overview", icon: Gauge, phase: 0 },
  { path: "/business-intelligence", label: "Business Intelligence", icon: BarChart3, phase: 4 },
  { path: "/customer-intelligence", label: "Customer Intelligence", icon: Users, phase: 5 },
  { path: "/product-intelligence", label: "Product Intelligence", icon: Boxes, phase: 6 },
  { path: "/market-intelligence", label: "Market Intelligence", icon: ShoppingCart, phase: 7 },
  { path: "/predictive-intelligence", label: "Predictive Intelligence", icon: Brain, phase: 8 },
  { path: "/product-management", label: "Product Management", icon: GitBranch, phase: 9 },
  { path: "/decision-intelligence", label: "Decision Intelligence", icon: Lightbulb, phase: 10 },
  { path: "/data-studio", label: "Data Studio", icon: Database, phase: 2 },
  { path: "/settings", label: "Settings", icon: Settings, phase: 11 },
];
