import React, { useState } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import {
  ChevronLeft,
  ChevronRight,
  Database,
  GitBranch,
  Globe2,
  LayoutDashboard,
  Menu,
  Moon,
  Sun,
  Waves,
  X,
} from "lucide-react";
import { useAppContext } from "@/context/AppContext";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/map", label: "River Map", icon: Globe2 },
  { to: "/network", label: "Flow & Weather", icon: GitBranch },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const { settings, toggleTheme, health, healthError } = useAppContext();
  const location = useLocation();
  const navigate = useNavigate();

  const currentPage =
    NAV_ITEMS.find((item) =>
      item.to === "/" ? location.pathname === "/" : location.pathname.startsWith(item.to)
    )?.label || "HydroVision";

  const sidebarContent = (isMobile = false) => (
    <div className="flex h-full flex-col bg-card border-r border-border/80">
      {/* Brand Header */}
      <div className="flex h-15 items-center justify-between px-4 py-3.5 border-b border-border/70">
        <button
          onClick={() => {
            navigate("/");
            setMobileOpen(false);
          }}
          className="flex items-center gap-2.5 text-left focus:outline-none"
        >
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-sky-500/15 border border-sky-500/35 text-sky-400">
            <Waves className="h-4 w-4" />
          </div>
          {(!collapsed || isMobile) && (
            <div className="min-w-0">
              <div className="text-sm font-bold tracking-tight text-foreground leading-none">
                Hydro<span className="text-sky-400">Vision</span>
              </div>
              <div className="mt-1 text-[10px] font-medium uppercase tracking-wider text-muted-foreground truncate">
                Indus Basin Platform
              </div>
            </div>
          )}
        </button>

        {isMobile ? (
          <Button variant="ghost" size="icon" onClick={() => setMobileOpen(false)} aria-label="Close navigation">
            <X className="h-4 w-4" />
          </Button>
        ) : (
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7 text-muted-foreground"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </Button>
        )}
      </div>

      {/* Focused 3-Item Navigation */}
      <nav className="flex-1 overflow-y-auto px-2.5 py-4 space-y-1">
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            onClick={() => setMobileOpen(false)}
            title={collapsed && !isMobile ? label : undefined}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                isActive
                  ? "bg-sky-500/15 text-sky-400 border border-sky-500/30"
                  : "text-muted-foreground hover:bg-secondary/70 hover:text-foreground border border-transparent"
              )
            }
          >
            <Icon className="h-4 w-4 shrink-0" />
            {(!collapsed || isMobile) && <span className="truncate">{label}</span>}
          </NavLink>
        ))}
      </nav>

      {/* Clean Data Status Footer */}
      <div className="border-t border-border/70 p-3">
        <div
          className={cn(
            "rounded-lg border p-2.5 text-xs",
            health?.status === "healthy"
              ? "border-emerald-500/30 bg-emerald-500/10"
              : "border-red-500/30 bg-red-500/10"
          )}
        >
          <div className="flex items-center gap-2">
            <span
              className={cn(
                "h-2 w-2 shrink-0 rounded-full",
                health?.status === "healthy" ? "bg-emerald-400" : "bg-red-400"
              )}
            />
            {(!collapsed || isMobile) && (
              <span className="font-semibold text-foreground truncate">
                {health
                  ? `${health.total_stations} Basin Stations Live`
                  : healthError
                  ? "API Offline"
                  : "Connecting..."}
              </span>
            )}
          </div>
          {(!collapsed || isMobile) && health && (
            <div className="mt-1 text-[11px] text-muted-foreground font-mono truncate">
              {health.pakistan_points} FFC · {health.india_points} CWC · {health.weather_points} Weather
            </div>
          )}
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex h-screen w-full overflow-hidden bg-background text-foreground">
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "hidden lg:block shrink-0 transition-all duration-200",
          collapsed ? "w-[68px]" : "w-56"
        )}
      >
        {sidebarContent(false)}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/60 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
          />
          <div className="relative z-10 w-60 max-w-[80vw] h-full">{sidebarContent(true)}</div>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex flex-1 flex-col min-w-0 overflow-hidden">
        {/* Clean Minimal Top Bar */}
        <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-border/80 bg-card/80 backdrop-blur px-4 lg:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <Button
              variant="ghost"
              size="icon"
              className="lg:hidden"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </Button>
            <div className="min-w-0 flex items-center gap-3">
              <h1 className="text-base font-semibold tracking-tight truncate">{currentPage}</h1>
              {health && (
                <span className="hidden md:inline-flex items-center gap-1.5 rounded-full border border-border bg-secondary/50 px-2.5 py-0.5 text-[11px] font-mono text-muted-foreground">
                  <Database className="h-3 w-3 text-sky-400" />
                  {health.total_hydro_rows.toLocaleString()} hydro · {health.total_weather_rows.toLocaleString()} weather rows
                </span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="icon"
              className="h-8 w-8"
              onClick={toggleTheme}
              title={`Switch to ${settings.theme === "dark" ? "light" : "dark"} mode`}
              aria-label="Toggle theme"
            >
              {settings.theme === "dark" ? (
                <Sun className="h-4 w-4 text-amber-400" />
              ) : (
                <Moon className="h-4 w-4 text-slate-700" />
              )}
            </Button>
          </div>
        </header>

        {/* Scrollable Page Viewport */}
        <main className="flex-1 overflow-y-auto p-4 lg:p-6">
          <div className="mx-auto max-w-[1520px]">{children}</div>
        </main>
      </div>
    </div>
  );
}
