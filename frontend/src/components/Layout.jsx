import React, { useState } from "react";
import {
  LayoutDashboard,
  Users,
  Building2,
  CalendarCheck,
  CalendarRange,
  ClockAlert,
  UserX,
  LogOut,
  FileSpreadsheet,
  MessageSquare,
  Cpu,
  Settings,
  Menu,
  X,
  RefreshCw,
  ShieldCheck,
  Wifi,
  WifiOff,
  Activity,
} from "lucide-react";

export const NAV_ITEMS = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "teachers", label: "Teachers", icon: Users },
  { id: "departments", label: "Departments", icon: Building2 },
  { id: "daily", label: "Daily Attendance", icon: CalendarCheck },
  { id: "monthly", label: "Monthly Attendance", icon: CalendarRange },
  { id: "late", label: "Late Arrivals", icon: ClockAlert },
  { id: "absentees", label: "Absentees", icon: UserX },
  { id: "early", label: "Early Departures", icon: LogOut },
  { id: "reports", label: "Attendance Reports", icon: FileSpreadsheet },
  { id: "whatsapp", label: "WhatsApp Automation", icon: MessageSquare },
  { id: "devices", label: "Device Integration", icon: Cpu },
  { id: "sync_monitor", label: "Sync Monitor", icon: Activity },
  { id: "settings", label: "Settings", icon: Settings },
];

export default function Layout({
  activePage,
  onNavigate,
  user,
  syncStatus,
  syncing,
  isOnline = true,
  lastUpdatedAt,
  onRefreshData,
  onSyncNow,
  onLogout,
  children,
}) {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [pullStartY, setPullStartY] = useState(null);
  const [pullActive, setPullActive] = useState(false);

  const isReportOnly = user?.role === "REPORT_VIEWER";
  const visibleNavItems = isReportOnly ? NAV_ITEMS.filter((n) => n.id === "reports") : NAV_ITEMS;
  const isConnected = syncStatus?.connected;
  const modeLabel =
    syncStatus?.mode === "LIVE_DB"
      ? "LIVE DB"
      : syncStatus?.mode === "CLOUD_SYNC"
      ? "CLOUD SYNC"
      : "IMPORT MODE";
  const activeNav = visibleNavItems.find((n) => n.id === activePage) || visibleNavItems[0];

  return (
    <div className="h-screen overflow-hidden flex bg-slate-50 text-slate-900">
      {/* Mobile backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-slate-900/50 z-30 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Fixed Full-Height Dark Sidebar */}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-40 w-64 shrink-0 h-full bg-slate-900 text-slate-100 flex flex-col border-r border-slate-800 transition-transform duration-200 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        }`}
      >
        <div className="h-14 px-4 border-b border-slate-800 flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center font-bold text-white text-xs shrink-0">
              IES
            </div>
            <div className="min-w-0">
              <h1 className="text-sm font-bold text-white leading-tight truncate">
                Irshad English School
              </h1>
              <p className="text-[11px] text-slate-400 truncate">Melattur · Attendance</p>
            </div>
          </div>
          <button
            className="lg:hidden text-slate-400 hover:text-white p-1"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-3 space-y-0.5">
          {visibleNavItems.map((item) => {
            const Icon = item.icon;
            const active = activePage === item.id;
            return (
              <button
                key={item.id}
                onClick={() => {
                  onNavigate(item.id);
                  setSidebarOpen(false);
                }}
                className={`w-full flex items-center gap-3 px-3 py-2 rounded-lg text-[13px] font-medium transition-colors ${
                  active
                    ? "bg-blue-600 text-white shadow-sm"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-3.5 border-t border-slate-800 bg-slate-950/50 shrink-0">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <ShieldCheck className="w-4 h-4 text-blue-400 shrink-0" />
              <div className="min-w-0">
                <div className="text-xs font-semibold text-white truncate">{user?.username}</div>
                <div className="text-[10px] text-slate-400 uppercase tracking-wide">{user?.role}</div>
              </div>
            </div>
            <button
              onClick={onLogout}
              className="px-2.5 py-1 rounded-md bg-slate-800 hover:bg-slate-700 text-[11px] font-medium text-slate-200 transition-colors shrink-0"
            >
              Sign Out
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content Area with Fixed Single-Line Top Navbar */}
      <div className="flex-1 flex flex-col min-w-0 h-full overflow-hidden">
        <header className="h-14 shrink-0 bg-white border-b border-slate-200 px-3 sm:px-4 lg:px-6 flex items-center justify-between gap-2 z-20">
          <div className="flex items-center gap-2 sm:gap-3 min-w-0">
            <button
              className="lg:hidden p-1.5 rounded-md border border-slate-200 text-slate-700 shrink-0"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="w-5 h-5" />
            </button>
            <h2 className="text-sm sm:text-base font-semibold text-slate-900 truncate">
              {activeNav?.label || "Dashboard"}
            </h2>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2.5 shrink-0">
            {!isOnline && (
              <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold bg-red-100 text-red-800 border border-red-200 whitespace-nowrap">
                Offline
              </span>
            )}
            <span
              className={`inline-flex items-center gap-1 px-2 sm:px-2.5 py-1 rounded-full text-[11px] sm:text-xs font-semibold border whitespace-nowrap ${
                isConnected
                  ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                  : "bg-amber-50 text-amber-800 border-amber-200"
              }`}
            >
              {isConnected ? <Wifi className="w-3 h-3 sm:w-3.5 sm:h-3.5" /> : <WifiOff className="w-3 h-3 sm:w-3.5 sm:h-3.5" />}
              <span className="sm:hidden">{isConnected ? "Live" : "Off"}</span>
              <span className="hidden sm:inline">{isConnected ? "Connected" : "Disconnected"}</span>
              <span className="hidden md:inline text-slate-400">·</span>
              <span className="hidden md:inline">{modeLabel}</span>
            </span>

            {lastUpdatedAt && (
              <span className="hidden xl:inline text-xs text-slate-500 whitespace-nowrap">
                Updated:{" "}
                {new Date(lastUpdatedAt).toLocaleTimeString([], {
                  hour: "2-digit",
                  minute: "2-digit",
                  second: "2-digit",
                })}
              </span>
            )}

            {onRefreshData && (
              <button
                onClick={onRefreshData}
                title="Refresh view"
                className="inline-flex items-center gap-1 p-1.5 sm:px-2.5 sm:py-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-slate-700 text-xs font-semibold whitespace-nowrap"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span className="hidden md:inline">Refresh</span>
              </button>
            )}

            {user?.role === "ADMIN" && (
              <button
                onClick={onSyncNow}
                disabled={syncing}
                className="inline-flex items-center gap-1 px-2.5 sm:px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-[11px] sm:text-xs font-semibold shadow-sm transition-colors whitespace-nowrap"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${syncing ? "animate-spin" : ""}`} />
                <span className="sm:hidden">{syncing ? "..." : "Sync"}</span>
                <span className="hidden sm:inline">{syncing ? "Syncing..." : "Sync Now"}</span>
              </button>
            )}
          </div>
        </header>

        <main
          className="flex-1 overflow-y-auto p-3 sm:p-4 lg:p-6 pb-24 lg:pb-6"
          onTouchStart={(e) => {
            if (e.currentTarget.scrollTop === 0 && e.touches.length === 1) {
              setPullStartY(e.touches[0].clientY);
            }
          }}
          onTouchMove={(e) => {
            if (pullStartY !== null && e.touches[0].clientY - pullStartY > 65) {
              setPullActive(true);
            }
          }}
          onTouchEnd={() => {
            if (pullActive && onRefreshData) {
              onRefreshData();
            }
            setPullStartY(null);
            setPullActive(false);
          }}
        >
          {pullActive && (
            <div className="mb-2 text-center text-xs font-semibold text-blue-700 bg-blue-50 py-1 rounded-lg">
              Release to refresh live attendance...
            </div>
          )}
          <div className="max-w-[1600px] w-full mx-auto">{children}</div>
        </main>

        {/* Native-Style Mobile Bottom Navigation Bar */}
        <nav
          aria-label="Mobile Navigation"
          className="lg:hidden fixed bottom-0 inset-x-0 z-30 bg-white/95 backdrop-blur border-t border-slate-200 px-1 pt-1 pb-[calc(0.35rem+env(safe-area-inset-bottom))] flex items-center justify-around shadow-[0_-2px_10px_rgba(15,23,42,0.06)]"
        >
          {isReportOnly ? (
            <>
              <button
                onClick={() => {
                  onNavigate("reports");
                  setSidebarOpen(false);
                }}
                className="flex-1 flex flex-col items-center justify-center py-1 rounded-lg text-blue-600"
              >
                <FileSpreadsheet className="w-5 h-5 stroke-[2.25]" />
                <span className="text-[10px] mt-0.5 leading-tight font-bold">Reports</span>
              </button>
              <button
                onClick={onLogout}
                className="flex-1 flex flex-col items-center justify-center py-1 rounded-lg text-slate-600 hover:text-red-600"
              >
                <LogOut className="w-5 h-5" />
                <span className="text-[10px] mt-0.5 leading-tight font-medium">Sign Out</span>
              </button>
            </>
          ) : (
            <>
              {[
                { id: "dashboard", label: "Home", icon: LayoutDashboard },
                { id: "daily", label: "Daily", icon: CalendarCheck },
                { id: "teachers", label: "Teachers", icon: Users },
                { id: "reports", label: "Reports", icon: FileSpreadsheet },
              ].map((tab) => {
                const Icon = tab.icon;
                const active = activePage === tab.id;
                return (
                  <button
                    key={tab.id}
                    onClick={() => {
                      onNavigate(tab.id);
                      setSidebarOpen(false);
                    }}
                    className={`flex-1 flex flex-col items-center justify-center py-1 rounded-lg transition-colors ${
                      active ? "text-blue-600" : "text-slate-500 hover:text-slate-800"
                    }`}
                  >
                    <Icon className={`w-5 h-5 ${active ? "stroke-[2.25]" : ""}`} />
                    <span className={`text-[10px] mt-0.5 leading-tight ${active ? "font-bold" : "font-medium"}`}>
                      {tab.label}
                    </span>
                  </button>
                );
              })}
              <button
                onClick={() => setSidebarOpen((prev) => !prev)}
                className={`flex-1 flex flex-col items-center justify-center py-1 rounded-lg transition-colors ${
                  !["dashboard", "daily", "teachers", "reports"].includes(activePage) || sidebarOpen
                    ? "text-blue-600"
                    : "text-slate-500 hover:text-slate-800"
                }`}
              >
                <Menu className="w-5 h-5" />
                <span className="text-[10px] mt-0.5 font-medium leading-tight">More</span>
              </button>
            </>
          )}
        </nav>
      </div>
    </div>
  );
}
