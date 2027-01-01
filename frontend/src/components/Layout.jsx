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
  Share,
  Smartphone,
  LayoutGrid,
  Bell,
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
  { id: "students_settings", label: "Settings", icon: Settings, portal: "students", path: "/students/settings" },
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

export const CAMPUS_NAV_ITEMS = [
  { id: "campus_3d", label: "Class & Sub Duty", icon: LayoutGrid, portal: "campus", path: "/campus/plan" },
  { id: "campus_timetable", label: "Bell & Timetable", icon: Bell, portal: "campus", path: "/campus/timetable" },
];

export const ALL_NAV_ITEMS = [
  ...ATTENDANCE_NAV_ITEMS,
  ...STUDENTS_NAV_ITEMS,
  ...STORE_NAV_ITEMS,
  ...CAMPUS_NAV_ITEMS,
];

export function detectIsLocalPc(syncStatus, user) {
  if (syncStatus && typeof syncStatus.is_local_pc === "boolean") {
    return syncStatus.is_local_pc;
  }
  if (user && typeof user.is_local_pc === "boolean") {
    return user.is_local_pc;
  }
  if (typeof window !== "undefined") {
    return /^(localhost|127\.|192\.168\.|10\.|172\.(1[6-9]|2\d|3[0-1])\.)/i.test(
      window.location.hostname || ""
    );
  }
  return false;
}

export function getAllowedNavItems(role, isLocalPc = true) {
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
      ...(isLocalPc ? CAMPUS_NAV_ITEMS : []),
    ];
  }
  return isLocalPc
    ? ALL_NAV_ITEMS
    : ALL_NAV_ITEMS.filter((n) => n.portal !== "campus");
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
  const [showInstallModal, setShowInstallModal] = useState(false);
  const [pwaBannerDismissed, setPwaBannerDismissed] = useState(() => {
    try {
      return localStorage.getItem("ies_pwa_dismissed_v1") === "1";
    } catch {
      return false;
    }
  });

  const isStandalone =
    typeof window !== "undefined" &&
    (window.matchMedia?.("(display-mode: standalone)")?.matches || window.navigator?.standalone === true);
  const isIos =
    typeof navigator !== "undefined" && /iphone|ipad|ipod/i.test(navigator.userAgent || "");
  const isMobileBrowser =
    typeof navigator !== "undefined" && /android|iphone|ipad|ipod/i.test(navigator.userAgent || "");

  React.useEffect(() => {
    const handler = (e) => {
      e.preventDefault();
      setInstallPrompt(e);
    };
    window.addEventListener("beforeinstallprompt", handler);
    return () => window.removeEventListener("beforeinstallprompt", handler);
  }, []);

  const dismissPwaBanner = () => {
    setPwaBannerDismissed(true);
    try {
      localStorage.setItem("ies_pwa_dismissed_v1", "1");
    } catch {
      // ignore
    }
  };

  const handleInstallPwa = async () => {
    if (installPrompt) {
      installPrompt.prompt();
      try {
        const res = await installPrompt.userChoice;
        if (res?.outcome === "accepted") {
          dismissPwaBanner();
        }
      } catch {
        // ignore
      }
      setInstallPrompt(null);
      return;
    }
    setShowInstallModal(true);
  };

  const role = user?.role || "VIEWER";
  const isLocalPc = detectIsLocalPc(syncStatus, user);
  const isReportOnly = role === "REPORT_VIEWER";
  const isTeacherOnly = role === "TEACHER";
  const isSingleView = isReportOnly || isTeacherOnly;
  const allowedItems = getAllowedNavItems(role, isLocalPc);

  const activeNav = allowedItems.find((n) => n.id === activePage) || allowedItems[0];
  const activePortal = activeNav?.portal || "attendance";

  const availablePortals = [
    { id: "store", label: "Store", icon: ShoppingBag },
    { id: "students", label: "Students", icon: GraduationCap },
    { id: "attendance", label: "Staff", icon: CalendarCheck },
    ...(isLocalPc ? [{ id: "campus", label: "School Plan", icon: Building2 }] : []),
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

  const portalLabel =
    activePortal === "store"
      ? "School Store"
      : activePortal === "students"
      ? "Students"
      : activePortal === "campus"
      ? "School Plan & Sub Duty (Local PC)"
      : "Attendance";

  return (
    <div className="h-screen overflow-hidden flex bg-[#f4f7fb] text-slate-900">
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-slate-900/50 z-30 lg:hidden backdrop-blur-[1px]"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Rich Navy SaaS Sidebar (hidden completely for Class Teachers) */}
      {!isTeacherOnly && (
        <aside
          className={`fixed lg:static inset-y-0 left-0 z-40 w-60 shrink-0 h-full bg-gradient-to-b from-[#0a235a] via-[#0c1a3d] to-[#081229] text-slate-100 flex flex-col border-r border-blue-950/60 transition-transform duration-150 ${
            sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
          }`}
        >
        <div className="px-3.5 py-3 border-b border-white/10 flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <img
              src="/icons/icon-192.png"
              alt="IES"
              className="w-9 h-9 rounded-lg object-contain bg-white p-0.5 shadow-sm shrink-0"
            />
            <div className="min-w-0">
              <h1 className="text-[13px] font-bold text-white leading-tight truncate">
                Irshad English School
              </h1>
              <p className="text-[10px] text-blue-200/80 truncate">
                {activePortal === "store"
                  ? "School Store & Billing"
                  : activePortal === "students"
                  ? "Central Student ERP"
                  : activePortal === "campus"
                  ? "Class & Sub Duty (Local PC)"
                  : "Melattur · Attendance ERP"}
              </p>
            </div>
          </div>
          <button
            className="lg:hidden text-slate-300 hover:text-white p-1 rounded-lg hover:bg-white/10"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Portal Switcher */}
        {availablePortals.length > 1 && (
          <div
            className={`px-2.5 py-2.5 border-b border-white/10 grid gap-1.5 shrink-0 ${
              availablePortals.length >= 4 ? "grid-cols-2" : "grid-cols-3"
            }`}
          >
            {availablePortals.map((p) => {
              const PIcon = p.icon;
              const isAct = activePortal === p.id;
              return (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => switchPortal(p.id)}
                  className={`flex items-center justify-center gap-1 py-1.5 px-1.5 rounded-lg text-[11px] font-semibold border transition-colors ${
                    isAct
                      ? "bg-blue-600 border-blue-500 text-white shadow-xs"
                      : "bg-white/5 border-white/10 text-slate-300 hover:bg-white/10"
                  }`}
                >
                  <PIcon className="w-3 h-3 shrink-0" />
                  <span>{p.label}</span>
                </button>
              );
            })}
          </div>
        )}

        <nav className="flex-1 overflow-y-auto px-2.5 py-2.5 space-y-1">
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
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-[13.5px] font-medium transition-colors ${
                  active
                    ? "bg-blue-600 text-white shadow-sm"
                    : "text-slate-300 hover:bg-white/10 hover:text-white"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-3 border-t border-white/10 bg-black/20 shrink-0">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <div className="w-7 h-7 rounded-full bg-blue-600/30 border border-blue-400/40 flex items-center justify-center shrink-0">
                <ShieldCheck className="w-4 h-4 text-blue-300" />
              </div>
              <div className="min-w-0">
                <div className="text-xs font-semibold text-white truncate">{user?.username}</div>
                <div className="text-[10px] text-blue-200/75 uppercase tracking-wide">{user?.role}</div>
              </div>
            </div>
            <button
              onClick={onLogout}
              className="px-2.5 py-1 rounded-lg bg-white/10 hover:bg-white/20 text-[11px] font-semibold text-slate-100 shrink-0"
            >
              Sign Out
            </button>
          </div>
        </div>
      </aside>
      )}

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 h-full overflow-hidden">
        <header className="min-h-14 pt-[env(safe-area-inset-top)] shrink-0 bg-white/95 backdrop-blur-xs border-b border-slate-200/80 px-3 sm:px-5 flex items-center justify-between gap-2 z-20">
          <div className="flex items-center gap-2.5 min-w-0">
            {!isSingleView && (
              <button
                className="lg:hidden p-1.5 rounded-lg border border-slate-200 text-slate-700 hover:bg-slate-50 shrink-0"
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
                className="w-8 h-8 rounded-lg object-contain border border-slate-200 bg-white shrink-0"
              />
            )}
            <div className="min-w-0">
              {!isSingleView && (
                <div className="hidden sm:flex items-center gap-1.5 text-[11px] text-slate-400 font-medium leading-none mb-0.5">
                  <span>{portalLabel}</span>
                  <span>/</span>
                  <span className="text-slate-600">{activeNav?.label || "Dashboard"}</span>
                </div>
              )}
              <h2 className="text-sm sm:text-base font-bold text-slate-900 truncate leading-tight">
                {isTeacherOnly
                  ? user?.first_name || user?.username || "Class Attendance"
                  : activeNav?.label || "Dashboard"}
              </h2>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {!isOnline && (
              <span className="inline-flex items-center px-2.5 py-1 rounded-full text-[11px] font-semibold bg-red-50 text-red-700 border border-red-200">
                Offline
              </span>
            )}
            {!isTeacherOnly && (
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-semibold border ${
                  isConnected
                    ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                    : "bg-amber-50 text-amber-800 border-amber-200"
                }`}
              >
                <span className={`w-1.5 h-1.5 rounded-full ${isConnected ? "bg-emerald-500" : "bg-amber-500"}`} />
                <span className="hidden sm:inline">{isConnected ? "Online" : "Local"}</span>
                <span className="hidden md:inline text-slate-300">·</span>
                <span className="hidden md:inline">{modeLabel}</span>
              </span>
            )}

            {lastUpdatedAt && (
              <span className="hidden xl:inline text-[11px] text-slate-400">
                {new Date(lastUpdatedAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
              </span>
            )}

            {!isStandalone && (
              <button
                type="button"
                onClick={handleInstallPwa}
                className="inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold shadow-xs"
                title="Add App Shortcut to Home Screen (Android / iPhone)"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Install App</span>
              </button>
            )}

            {onRefreshData && (
              <button
                onClick={onRefreshData}
                title="Refresh view"
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold shadow-2xs"
              >
                <RefreshCw className="w-3.5 h-3.5" />
                <span className="hidden md:inline">Refresh</span>
              </button>
            )}

            {role === "ADMIN" && activePortal === "attendance" && (
              <button
                onClick={onSyncNow}
                disabled={syncing}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-xs font-semibold shadow-xs"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${syncing ? "animate-spin" : ""}`} />
                <span className="hidden sm:inline">{syncing ? "Syncing..." : "Sync Now"}</span>
              </button>
            )}

            {isSingleView && (
              <button
                type="button"
                onClick={onLogout}
                title="Sign Out"
                className={`${
                  isTeacherOnly ? "" : "lg:hidden"
                } inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold`}
              >
                <LogOut className="w-3.5 h-3.5" />
                <span>Sign Out</span>
              </button>
            )}
          </div>
        </header>

        <main className={`flex-1 overflow-y-auto p-3 sm:p-5 ${isSingleView ? "pb-24" : "pb-20 lg:pb-5"}`}>
          <div className="max-w-[1600px] w-full mx-auto">{children}</div>
        </main>

        {/* Compact Mobile Bottom Nav */}
        {!isSingleView && (
          <nav
            aria-label="Mobile Navigation"
            className="lg:hidden fixed bottom-0 inset-x-0 z-30 bg-white/95 backdrop-blur-xs border-t border-slate-200 px-1.5 py-1.5 flex items-center justify-around shadow-sm"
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
                  className={`flex-1 flex flex-col items-center justify-center py-1 rounded-xl ${
                    active ? "text-blue-600 bg-blue-50 font-bold" : "text-slate-500"
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span className="text-[10px] truncate max-w-[70px] mt-0.5">{tab.label}</span>
                </button>
              );
            })}
            <button
              onClick={() => setSidebarOpen((prev) => !prev)}
              className="flex-1 flex flex-col items-center justify-center py-1 rounded-xl text-slate-600"
            >
              <Menu className="w-4 h-4" />
              <span className="text-[10px] mt-0.5">Menu</span>
            </button>
          </nav>
        )}
      </div>

      {/* Auto Mobile PWA Install Shortcut Bar (Android & iPhone) */}
      {!isStandalone && isMobileBrowser && !pwaBannerDismissed && !showInstallModal && (
        <div
          className={`fixed ${
            isTeacherOnly ? "top-16" : "bottom-16 lg:bottom-4"
          } inset-x-3 sm:left-auto sm:right-4 sm:max-w-sm z-40 bg-slate-900 text-white rounded-2xl shadow-xl border border-slate-700 p-3 flex items-center justify-between gap-2.5`}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <img src="/icons/icon-192.png" alt="IES" className="w-9 h-9 rounded-xl bg-white p-0.5 shrink-0" />
            <div className="min-w-0">
              <div className="text-xs font-bold truncate">Add IES App Shortcut</div>
              <div className="text-[10px] text-slate-300 truncate">
                {isIos ? "iPhone: Tap Install for Add to Home Screen steps" : "Install on Android Home Screen"}
              </div>
            </div>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              onClick={handleInstallPwa}
              className="px-2.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-[11px] font-bold"
            >
              Install
            </button>
            <button
              type="button"
              onClick={dismissPwaBanner}
              className="p-1.5 rounded-lg text-slate-300 hover:text-white hover:bg-white/10"
              aria-label="Dismiss install prompt"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}

      {/* PWA Install Shortcut Instructions Popup (Android & iPhone) */}
      {showInstallModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4">
          <div className="bg-white w-full sm:max-w-md rounded-t-2xl sm:rounded-2xl shadow-2xl border border-slate-200 overflow-hidden">
            <div className="px-4 py-3.5 bg-slate-900 text-white flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Smartphone className="w-5 h-5 text-blue-400" />
                <div>
                  <div className="text-sm font-bold">Install IES App Shortcut</div>
                  <div className="text-[11px] text-slate-300">Works on iPhone (iOS) &amp; Android</div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setShowInstallModal(false)}
                className="p-1 rounded-lg text-slate-300 hover:text-white hover:bg-white/10"
                aria-label="Close"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-4 space-y-3 text-xs text-slate-700">
              <div className="rounded-xl border border-blue-200 bg-blue-50/70 p-3 space-y-1.5">
                <div className="font-bold text-blue-950 flex items-center gap-1.5">
                  <Share className="w-4 h-4 text-blue-600" />
                  <span>iPhone / iPad (Safari)</span>
                </div>
                <ol className="list-decimal list-inside space-y-1 text-[11px] text-slate-700">
                  <li>Open this page in <strong>Safari</strong>.</li>
                  <li>Tap the <strong>Share</strong> icon (square with up arrow) at the bottom/top bar.</li>
                  <li>Scroll down and tap <strong>Add to Home Screen</strong>, then tap <strong>Add</strong>.</li>
                </ol>
              </div>
              <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3 space-y-1.5">
                <div className="font-bold text-emerald-950 flex items-center gap-1.5">
                  <Download className="w-4 h-4 text-emerald-600" />
                  <span>Android (Chrome / Edge)</span>
                </div>
                <ol className="list-decimal list-inside space-y-1 text-[11px] text-slate-700">
                  <li>Tap Chrome menu <strong>⋮</strong> (top right).</li>
                  <li>Tap <strong>Add to Home screen</strong> or <strong>Install app</strong>.</li>
                  <li>Tap <strong>Install</strong> to place the IES icon on your phone.</li>
                </ol>
              </div>
            </div>
            <div className="px-4 py-3 bg-slate-50 border-t border-slate-200 flex items-center gap-2">
              <button
                type="button"
                onClick={() => {
                  dismissPwaBanner();
                  setShowInstallModal(false);
                }}
                className="flex-1 py-2 px-3 rounded-xl border border-slate-300 bg-white text-slate-700 text-xs font-semibold"
              >
                Don&apos;t show popup
              </button>
              <button
                type="button"
                onClick={() => setShowInstallModal(false)}
                className="flex-1 py-2 px-3 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold"
              >
                Got it
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
