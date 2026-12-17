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
  ShoppingBag,
  Receipt,
  GraduationCap,
  Package,
  Tags,
  BookOpen,
  PackagePlus,
  Boxes,
  History,
  Wallet,
  RotateCcw,
  Truck,
  BarChart3,
  Download,
} from "lucide-react";

export const ATTENDANCE_NAV_ITEMS = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard, portal: "attendance", path: "/" },
  { id: "teachers", label: "Teachers", icon: Users, portal: "attendance", path: "/teachers" },
  { id: "departments", label: "Departments", icon: Building2, portal: "attendance", path: "/departments" },
  { id: "daily", label: "Daily Attendance", icon: CalendarCheck, portal: "attendance", path: "/daily" },
  { id: "monthly", label: "Monthly Attendance", icon: CalendarRange, portal: "attendance", path: "/monthly" },
  { id: "late", label: "Late Arrivals", icon: ClockAlert, portal: "attendance", path: "/late" },
  { id: "absentees", label: "Absentees", icon: UserX, portal: "attendance", path: "/absentees" },
  { id: "early", label: "Early Departures", icon: LogOut, portal: "attendance", path: "/early" },
  { id: "reports", label: "Attendance Reports", icon: FileSpreadsheet, portal: "attendance", path: "/reports" },
  { id: "whatsapp", label: "WhatsApp Automation", icon: MessageSquare, portal: "attendance", path: "/whatsapp" },
  { id: "devices", label: "Device Integration", icon: Cpu, portal: "attendance", path: "/devices" },
  { id: "sync_monitor", label: "Sync Monitor", icon: Activity, portal: "attendance", path: "/sync-monitor" },
  { id: "settings", label: "Settings", icon: Settings, portal: "attendance", path: "/settings" },
];

export const STUDENTS_NAV_ITEMS = [
  { id: "students_directory", label: "Student Directory", icon: GraduationCap, portal: "students", path: "/students" },
  { id: "student_attendance", label: "Student Attendance", icon: CalendarCheck, portal: "students", path: "/student-attendance" },
];

export const STORE_NAV_ITEMS = [
  { id: "store_dashboard", label: "Dashboard", icon: LayoutDashboard, portal: "store", path: "/store" },
  { id: "store_billing", label: "New Bill", icon: Receipt, portal: "store", path: "/store/billing" },
  { id: "store_students", label: "Students", icon: GraduationCap, portal: "store", path: "/store/students" },
  { id: "store_products", label: "Products", icon: Package, portal: "store", path: "/store/products" },
  { id: "store_categories", label: "Categories", icon: Tags, portal: "store", path: "/store/categories" },
  { id: "store_packages", label: "Book Packages", icon: BookOpen, portal: "store", path: "/store/packages" },
  { id: "store_stock_entry", label: "Stock Entry", icon: PackagePlus, portal: "store", path: "/store/stock-entry" },
  { id: "store_inventory", label: "Stock Management", icon: Boxes, portal: "store", path: "/store/inventory" },
  { id: "store_sales", label: "Sales History", icon: History, portal: "store", path: "/store/sales" },
  { id: "store_payments", label: "Pending Payments", icon: Wallet, portal: "store", path: "/store/payments" },
  { id: "store_returns", label: "Sales Returns", icon: RotateCcw, portal: "store", path: "/store/returns" },
  { id: "store_suppliers", label: "Suppliers", icon: Truck, portal: "store", path: "/store/suppliers" },
  { id: "store_reports", label: "Reports", icon: BarChart3, portal: "store", path: "/store/reports" },
  { id: "store_settings", label: "Settings", icon: Settings, portal: "store", path: "/store/settings" },
];

export const ALL_NAV_ITEMS = [
  ...ATTENDANCE_NAV_ITEMS,
  ...STUDENTS_NAV_ITEMS,
  ...STORE_NAV_ITEMS,
];

export function getAllowedNavItems(role) {
  if (role === "REPORT_VIEWER") {
    return ATTENDANCE_NAV_ITEMS.filter((n) => n.id === "reports");
  }
  if (role === "OFFICIAL") {
    return ATTENDANCE_NAV_ITEMS.filter((n) =>
      ["daily", "late", "absentees", "early", "reports"].includes(n.id)
    );
  }
  if (role === "STOREKEEPER") {
    return STORE_NAV_ITEMS.filter((n) =>
      [
        "store_dashboard",
        "store_billing",
        "store_students",
        "store_products",
        "store_categories",
        "store_packages",
        "store_inventory",
        "store_sales",
        "store_payments",
      ].includes(n.id)
    );
  }
  if (role === "ACCOUNTANT") {
    return STORE_NAV_ITEMS.filter((n) =>
      ["store_dashboard", "store_sales", "store_payments", "store_reports"].includes(n.id)
    );
  }
  if (role === "TEACHER") {
    return STUDENTS_NAV_ITEMS.filter((n) => n.id === "student_attendance");
  }
  if (role === "PRINCIPAL") {
    return [
      ...ATTENDANCE_NAV_ITEMS,
      ...STUDENTS_NAV_ITEMS,
      ...STORE_NAV_ITEMS.filter((n) =>
        [
          "store_dashboard",
          "store_students",
          "store_inventory",
          "store_sales",
          "store_payments",
          "store_reports",
        ].includes(n.id)
      ),
    ];
  }
  return ALL_NAV_ITEMS;
}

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
  const [installPrompt, setInstallPrompt] = useState(null);

  React.useEffect(() => {
    const handler = (e) => {
      e.preventDefault();
      setInstallPrompt(e);
    };
    window.addEventListener("beforeinstallprompt", handler);
    return () => window.removeEventListener("beforeinstallprompt", handler);
  }, []);

  const handleInstallPwa = async () => {
    if (!installPrompt) return;
    installPrompt.prompt();
    try {
      await installPrompt.userChoice;
    } catch {
      // ignore
    }
    setInstallPrompt(null);
  };

  const role = user?.role || "VIEWER";
  const isReportOnly = role === "REPORT_VIEWER";
  const isTeacherOnly = role === "TEACHER";
  const isSingleView = isReportOnly || isTeacherOnly;
  const allowedItems = getAllowedNavItems(role);

  const activeNav = allowedItems.find((n) => n.id === activePage) || allowedItems[0];
  const activePortal = activeNav?.portal || "attendance";

  const availablePortals = [
    { id: "store", label: "Store", icon: ShoppingBag },
    { id: "students", label: "Students", icon: GraduationCap },
    { id: "attendance", label: "Staff", icon: CalendarCheck },
  ].filter((p) => allowedItems.some((item) => item.portal === p.id));

  const visibleNavItems = allowedItems.filter((item) => item.portal === activePortal);
  const isConnected = syncStatus?.connected;
  const modeLabel =
    syncStatus?.mode === "LIVE_DB"
      ? "LIVE DB"
      : syncStatus?.mode === "CLOUD_SYNC"
      ? "CLOUD SYNC"
      : "IMPORT MODE";

  const switchPortal = (portalId) => {
    const first = allowedItems.find((n) => n.portal === portalId);
    if (first) {
      if (portalId === "store") {
        const billing = allowedItems.find((n) => n.id === "store_billing");
        onNavigate((billing || first).id);
      } else {
        onNavigate(first.id);
      }
      setSidebarOpen(false);
    }
  };

  return (
    <div className="h-screen overflow-hidden flex bg-slate-50 text-slate-900">
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-slate-900/50 z-30 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Dark Navy ERP Sidebar */}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-40 w-60 shrink-0 h-full bg-[#0f172a] text-slate-100 flex flex-col border-r border-slate-800 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        }`}
      >
        <div className="h-13 px-3.5 py-2.5 border-b border-slate-800 flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2 min-w-0">
            <div className="w-7 h-7 rounded-sm bg-blue-700 flex items-center justify-center font-bold text-white text-xs shrink-0">
              IES
            </div>
            <div className="min-w-0">
              <h1 className="text-xs font-bold text-white leading-tight truncate">
                Irshad English School
              </h1>
              <p className="text-[10px] text-slate-400 truncate">
                {activePortal === "store"
                  ? "School Store & Billing"
                  : activePortal === "students"
                  ? "Central Student Portal"
                  : "Melattur · Attendance"}
              </p>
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

        {/* Portal Switcher */}
        {availablePortals.length > 1 && (
          <div className="px-2.5 py-2 border-b border-slate-800 grid grid-cols-3 gap-1 shrink-0">
            {availablePortals.map((p) => {
              const PIcon = p.icon;
              const isAct = activePortal === p.id;
              return (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => switchPortal(p.id)}
                  className={`flex items-center justify-center gap-1 py-1.5 px-1.5 rounded-sm text-[11px] font-semibold border ${
                    isAct
                      ? "bg-blue-700 border-blue-600 text-white"
                      : "bg-slate-900 border-slate-700 text-slate-300 hover:bg-slate-800"
                  }`}
                >
                  <PIcon className="w-3 h-3 shrink-0" />
                  <span>{p.label}</span>
                </button>
              );
            })}
          </div>
        )}

        <nav className="flex-1 overflow-y-auto px-2.5 py-2 space-y-0.5">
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
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-sm text-[13.5px] font-medium ${
                  active
                    ? "bg-blue-700 text-white"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-3 border-t border-slate-800 bg-slate-950/60 shrink-0">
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
              className="px-2 py-1 rounded-sm bg-slate-800 hover:bg-slate-700 text-[11px] font-medium text-slate-200 shrink-0"
            >
              Sign Out
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 h-full overflow-hidden">
        <header className="h-12 shrink-0 bg-white border-b border-slate-200 px-3 sm:px-4 flex items-center justify-between gap-2 z-20">
          <div className="flex items-center gap-2 min-w-0">
            {!isSingleView && (
              <button
                className="lg:hidden p-1.5 rounded-sm border border-slate-200 text-slate-700 shrink-0"
                onClick={() => setSidebarOpen(true)}
                aria-label="Open navigation"
              >
                <Menu className="w-4 h-4" />
              </button>
            )}
            {isTeacherOnly && (
              <img
                src="/icons/icon-192.png"
                alt="IES Logo"
                className="w-7 h-7 rounded-sm object-contain border border-slate-200 bg-white shrink-0"
              />
            )}
            <h2 className="text-base font-bold text-slate-900 truncate">
              {isTeacherOnly
                ? "Class Attendance"
                : activePortal === "store"
                ? `School Store · ${activeNav?.label}`
                : activeNav?.label || "Dashboard"}
            </h2>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {!isOnline && (
              <span className="inline-flex items-center px-2 py-0.5 rounded-sm text-[11px] font-semibold bg-red-100 text-red-800 border border-red-200">
                Offline
              </span>
            )}
            {!isTeacherOnly && (
              <span
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-sm text-[11px] font-semibold border ${
                  isConnected
                    ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                    : "bg-amber-50 text-amber-800 border-amber-200"
                }`}
              >
                {isConnected ? <Wifi className="w-3 h-3" /> : <WifiOff className="w-3 h-3" />}
                <span className="hidden sm:inline">{isConnected ? "Connected" : "Disconnected"}</span>
                <span className="hidden md:inline text-slate-400">·</span>
                <span className="hidden md:inline">{modeLabel}</span>
              </span>
            )}

            {lastUpdatedAt && (
              <span className="hidden xl:inline text-[11px] text-slate-500">
                {new Date(lastUpdatedAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
              </span>
            )}

            {installPrompt && (
              <button
                type="button"
                onClick={handleInstallPwa}
                className="inline-flex items-center gap-1 px-2 py-1 rounded-sm bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold"
              >
                <Download className="w-3 h-3" />
                <span>Install App</span>
              </button>
            )}

            {onRefreshData && (
              <button
                onClick={onRefreshData}
                title="Refresh view"
                className="inline-flex items-center gap-1 px-2 py-1 rounded-sm border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-semibold"
              >
                <RefreshCw className="w-3 h-3" />
                <span className="hidden md:inline">Refresh</span>
              </button>
            )}

            {role === "ADMIN" && activePortal === "attendance" && (
              <button
                onClick={onSyncNow}
                disabled={syncing}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-sm bg-blue-700 hover:bg-blue-800 disabled:opacity-60 text-white text-xs font-semibold"
              >
                <RefreshCw className={`w-3 h-3 ${syncing ? "animate-spin" : ""}`} />
                <span className="hidden sm:inline">{syncing ? "Syncing..." : "Sync Now"}</span>
              </button>
            )}

            {isSingleView && (
              <button
                type="button"
                onClick={onLogout}
                title="Sign Out"
                className="lg:hidden inline-flex items-center gap-1 px-2 py-1 rounded-sm border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-semibold"
              >
                <LogOut className="w-3 h-3" />
                <span>Sign Out</span>
              </button>
            )}
          </div>
        </header>

        <main className={`flex-1 overflow-y-auto p-3 sm:p-4 ${isSingleView ? "pb-20" : "pb-16 lg:pb-4"}`}>
          <div className="max-w-[1600px] w-full mx-auto">{children}</div>
        </main>

        {/* Compact Mobile Bottom Nav */}
        {!isSingleView && (
          <nav
            aria-label="Mobile Navigation"
            className="lg:hidden fixed bottom-0 inset-x-0 z-30 bg-white border-t border-slate-200 px-1 py-1 flex items-center justify-around"
          >
            {visibleNavItems.slice(0, 4).map((tab) => {
              const Icon = tab.icon;
              const active = activePage === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => {
                    onNavigate(tab.id);
                    setSidebarOpen(false);
                  }}
                  className={`flex-1 flex flex-col items-center justify-center py-0.5 ${
                    active ? "text-blue-700 font-bold" : "text-slate-500"
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span className="text-[10px] truncate max-w-[70px]">{tab.label}</span>
                </button>
              );
            })}
            <button
              onClick={() => setSidebarOpen((prev) => !prev)}
              className="flex-1 flex flex-col items-center justify-center py-0.5 text-slate-600"
            >
              <Menu className="w-4 h-4" />
              <span className="text-[10px]">Menu</span>
            </button>
          </nav>
        )}
      </div>
    </div>
  );
}
