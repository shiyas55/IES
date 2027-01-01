import React, { useCallback, useEffect, useState } from "react";
import { apiRequest, getStoredToken, getStoredUser, setStoredToken, setStoredUser } from "./api/client";
import { subscribeAttendanceRealtime } from "./lib/supabaseClient";
import Layout, { ALL_NAV_ITEMS, detectIsLocalPc, getAllowedNavItems } from "./components/Layout";
import LoginPage from "./pages/LoginPage";
import DashboardPage from "./pages/DashboardPage";
import TeachersPage from "./pages/TeachersPage";
import DepartmentsPage from "./pages/DepartmentsPage";
import AttendanceTablePage from "./pages/AttendanceTablePage";
import MonthlyAttendancePage from "./pages/MonthlyAttendancePage";
import ReportsPage from "./pages/ReportsPage";
import WhatsAppPage from "./pages/WhatsAppPage";
import DevicesPage from "./pages/DevicesPage";
import SyncMonitorPage from "./pages/SyncMonitorPage";
import SettingsPage from "./pages/SettingsPage";

// Central Student Portal
import StudentsDirectoryPage from "./pages/students/StudentsDirectoryPage";
import StudentAttendancePage from "./pages/students/StudentAttendancePage";

// School Store & Billing Portal
import StoreDashboardPage from "./pages/store/StoreDashboardPage";
import NewBillPage from "./pages/store/NewBillPage";
import { CategoriesPage, ProductsPage } from "./pages/store/ProductsAndCategoriesPage";
import BookPackagesPage from "./pages/store/BookPackagesPage";
import {
  StockEntryPage,
  StockManagementPage,
  SuppliersPage,
} from "./pages/store/StockAndSuppliersPage";
import {
  PendingPaymentsPage,
  SalesHistoryPage,
  SalesReturnsPage,
} from "./pages/store/SalesAndPaymentsPage";
import {
  StoreReportsPage,
  StoreSettingsPage,
} from "./pages/store/StoreReportsAndSettingsPage";

// Local-PC-Only 3D Campus & Timetable
import School3DPlanPage from "./pages/campus/School3DPlanPage";
import SchoolTimetablePage from "./pages/campus/SchoolTimetablePage";

function detectLoginPortal(pathname) {
  const clean = (pathname || "/").replace(/\/+$/, "") || "/";
  if (clean === "/teacher-login" || clean === "/login/teacher") return "TEACHER";
  if (clean === "/official-login" || clean === "/login/official") return "OFFICIAL";
  return "DEFAULT";
}

function pageIdFromPath(pathname, role, isLocalPc = true) {
  const clean = (pathname || "/").replace(/\/+$/, "") || "/";
  const allowed = getAllowedNavItems(role, isLocalPc);
  if (clean === "/campus/3d") {
    const planItem = allowed.find((item) => item.id === "campus_3d");
    if (planItem) return planItem.id;
  }
  const byPath = allowed.find((item) => item.path === clean);
  if (byPath) return byPath.id;
  if (role === "REPORT_VIEWER") return "reports";
  if (role === "OFFICIAL") return "daily";
  if (role === "TEACHER") return "student_attendance";
  if (role === "STOREKEEPER") return "store_billing";
  if (role === "ACCOUNTANT") return "store_payments";
  return "dashboard";
}

export default function App() {
  const [user, setUser] = useState(() => (getStoredToken() ? getStoredUser() : null));
  const [authChecking, setAuthChecking] = useState(() => Boolean(getStoredToken() && !getStoredUser()));
  const [loginPortal, setLoginPortal] = useState(() =>
    detectLoginPortal(typeof window !== "undefined" ? window.location.pathname : "/")
  );
  const [activePage, setActivePage] = useState(() =>
    pageIdFromPath(
      typeof window !== "undefined" ? window.location.pathname : "/",
      getStoredToken() ? getStoredUser()?.role : null,
      detectIsLocalPc(null, getStoredToken() ? getStoredUser() : null)
    )
  );
  const [selectedDate, setSelectedDate] = useState("");
  const [deptFilter, setDeptFilter] = useState("");
  const [syncStatus, setSyncStatus] = useState(null);
  const [syncing, setSyncing] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const [isOnline, setIsOnline] = useState(typeof navigator !== "undefined" ? navigator.onLine : true);
  const [lastUpdatedAt, setLastUpdatedAt] = useState(null);

  const isLocalPc = detectIsLocalPc(syncStatus, user);

  const navigateTo = useCallback(
    (pageId) => {
      const allowed = getAllowedNavItems(user?.role, isLocalPc);
      const target = allowed.find((n) => n.id === pageId) || allowed[0];
      if (!target) return;
      setActivePage(target.id);
      if (typeof window !== "undefined" && window.location.pathname !== target.path) {
        window.history.pushState({ pageId: target.id }, "", target.path);
      }
    },
    [user?.role, isLocalPc]
  );

  useEffect(() => {
    const onPop = () => {
      setLoginPortal(detectLoginPortal(window.location.pathname));
      setActivePage(pageIdFromPath(window.location.pathname, user?.role, isLocalPc));
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, [user?.role, isLocalPc]);

  const loadSyncStatus = useCallback(() => {
    apiRequest("/sync/status/")
      .then((res) => {
        setSyncStatus(res.status);
        setLastUpdatedAt(new Date().toISOString());
      })
      .catch(() => {});
  }, []);

  const lastRefreshTsRef = React.useRef(0);

  const triggerManualRefresh = useCallback(() => {
    lastRefreshTsRef.current = Date.now();
    loadSyncStatus();
    setRefreshKey((k) => k + 1);
  }, [loadSyncStatus]);

  useEffect(() => {
    const onOnline = () => {
      setIsOnline(true);
      if (getStoredToken()) {
        triggerManualRefresh();
      }
    };
    const onOffline = () => setIsOnline(false);
    const onVisible = () => {
      if (
        document.visibilityState === "visible" &&
        getStoredToken() &&
        Date.now() - lastRefreshTsRef.current > 10000
      ) {
        triggerManualRefresh();
      }
    };
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    window.addEventListener("focus", onVisible);
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
      window.removeEventListener("focus", onVisible);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [triggerManualRefresh]);

  useEffect(() => {
    if (!user) return undefined;
    const unsubscribe = subscribeAttendanceRealtime(() => {
      triggerManualRefresh();
    });
    const timer = setInterval(() => {
      if (document.visibilityState === "visible" && navigator.onLine) {
        triggerManualRefresh();
      }
    }, 45000);
    return () => {
      unsubscribe();
      clearInterval(timer);
    };
  }, [user, triggerManualRefresh]);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setAuthChecking(false);
      return;
    }
    apiRequest("/auth/me/")
      .then((u) => {
        setUser(u);
        setStoredUser(u);
        setActivePage(pageIdFromPath(window.location.pathname, u?.role));
      })
      .catch(() => {})
      .finally(() => setAuthChecking(false));

    const handleUnauth = () => {
      setUser(null);
      setStoredUser(null);
    };
    window.addEventListener("ies:unauthorized", handleUnauth);
    return () => window.removeEventListener("ies:unauthorized", handleUnauth);
  }, []);

  const handleLoginSuccess = (u) => {
    setUser(u);
    setStoredUser(u);
    const nextPage = pageIdFromPath(window.location.pathname, u?.role);
    setActivePage(nextPage);
    const navObj = ALL_NAV_ITEMS.find((n) => n.id === nextPage);
    if (navObj && window.location.pathname !== navObj.path) {
      window.history.replaceState({ pageId: nextPage }, "", navObj.path);
    }
  };

  const handleLogout = async () => {
    try {
      await apiRequest("/auth/logout/", { method: "POST" });
    } catch {
      // ignore
    }
    setStoredToken("");
    setStoredUser(null);
    setUser(null);
  };

  const handleSyncNow = async () => {
    setSyncing(true);
    try {
      await apiRequest("/sync/trigger/", {
        method: "POST",
        body: JSON.stringify({ full_history: false }),
      });
      loadSyncStatus();
      const dash = await apiRequest("/dashboard/");
      if (dash?.selected_date) {
        setSelectedDate(dash.selected_date);
      }
      setRefreshKey((k) => k + 1);
    } catch (err) {
      alert(err.message);
    } finally {
      setSyncing(false);
    }
  };

  if (authChecking) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center text-sm text-slate-500">
        Checking session...
      </div>
    );
  }

  if (!user) {
    return (
      <LoginPage
        portalMode={loginPortal}
        onSwitchPortal={(mode) => {
          setLoginPortal(mode);
          const nextUrl =
            mode === "TEACHER"
              ? "/teacher-login"
              : mode === "OFFICIAL"
              ? "/official-login"
              : "/";
          if (typeof window !== "undefined" && window.location.pathname !== nextUrl) {
            window.history.pushState({}, "", nextUrl);
          }
        }}
        onLoginSuccess={handleLoginSuccess}
      />
    );
  }

  const isReportOnly = user?.role === "REPORT_VIEWER";
  const isTeacherOnly = user?.role === "TEACHER";
  const isOfficial = user?.role === "OFFICIAL";
  const isSuperAdmin = Boolean(user?.is_superuser);

  const renderPage = () => {
    if (isReportOnly) {
      return <ReportsPage selectedDate={selectedDate} userRole={user.role} />;
    }
    if (isTeacherOnly) {
      return <StudentAttendancePage userRole={user.role} />;
    }
    if (isOfficial && !["daily", "late", "absentees", "early", "reports"].includes(activePage)) {
      return (
        <AttendanceTablePage
          mode="daily"
          selectedDate={selectedDate}
          onDateChange={setSelectedDate}
          initialDepartment={deptFilter}
          userRole={user.role}
          refreshKey={refreshKey}
        />
      );
    }
    switch (activePage) {
      // Staff Attendance Portal (Preserved)
      case "dashboard":
        return (
          <DashboardPage
            selectedDate={selectedDate}
            onDateChange={setSelectedDate}
            refreshKey={refreshKey}
            onSyncStatus={(st) => {
              if (st) {
                setSyncStatus(st);
                setLastUpdatedAt(new Date().toISOString());
              }
            }}
          />
        );
      case "teachers":
        return <TeachersPage userRole={user.role} />;
      case "departments":
        return (
          <DepartmentsPage
            onOpenDepartment={(deptId) => {
              setDeptFilter(String(deptId));
              navigateTo("daily");
            }}
          />
        );
      case "daily":
      case "late":
      case "absentees":
      case "early":
        return (
          <AttendanceTablePage
            mode={activePage}
            selectedDate={selectedDate}
            onDateChange={setSelectedDate}
            initialDepartment={deptFilter}
            userRole={user.role}
            refreshKey={refreshKey}
          />
        );
      case "monthly":
        return (
          <MonthlyAttendancePage
            userRole={user.role}
            onOpenWhatsApp={() => navigateTo("whatsapp")}
          />
        );
      case "reports":
        return <ReportsPage selectedDate={selectedDate} userRole={user.role} />;
      case "whatsapp":
        return <WhatsAppPage selectedDate={selectedDate} userRole={user.role} />;
      case "devices":
        return (
          <DevicesPage
            userRole={user.role}
            onSyncCompleted={() => {
              loadSyncStatus();
              setRefreshKey((k) => k + 1);
            }}
          />
        );
      case "sync_monitor":
        return (
          <SyncMonitorPage
            userRole={user.role}
            refreshKey={refreshKey}
            onSyncCompleted={triggerManualRefresh}
          />
        );
      case "settings":
        return <SettingsPage userRole={user.role} />;

      // Central Student Portal
      case "students_directory":
      case "store_students":
        return (
          <StudentsDirectoryPage
            userRole={user.role}
            isSuperAdmin={isSuperAdmin}
            onOpenNewBill={(stu) => {
              try {
                localStorage.setItem(
                  "ies_store_pos_draft_v1",
                  JSON.stringify({ selectedStudent: stu, cart: [], paymentMode: "CASH", billDiscount: "0" })
                );
              } catch {
                // ignore
              }
              navigateTo("store_billing");
            }}
          />
        );
      case "student_attendance":
        return <StudentAttendancePage userRole={user.role} />;
      case "students_settings":
        return <SettingsPage userRole={user.role} studentMode />;

      // School Store & Billing Portal
      case "store_dashboard":
        return <StoreDashboardPage onNavigate={navigateTo} />;
      case "store_billing":
        return <NewBillPage isOnline={isOnline} onNavigate={navigateTo} user={user} />;
      case "store_products":
        return <ProductsPage userRole={user.role} isSuperAdmin={isSuperAdmin} />;
      case "store_categories":
        return <CategoriesPage userRole={user.role} isSuperAdmin={isSuperAdmin} />;
      case "store_packages":
        return <BookPackagesPage userRole={user.role} isSuperAdmin={isSuperAdmin} />;
      case "store_stock_entry":
        return <StockEntryPage userRole={user.role} isSuperAdmin={isSuperAdmin} />;
      case "store_inventory":
        return <StockManagementPage userRole={user.role} isSuperAdmin={isSuperAdmin} />;
      case "store_sales":
        return <SalesHistoryPage userRole={user.role} isSuperAdmin={isSuperAdmin} />;
      case "store_payments":
        return <PendingPaymentsPage userRole={user.role} />;
      case "store_returns":
        return <SalesReturnsPage userRole={user.role} isSuperAdmin={isSuperAdmin} />;
      case "store_suppliers":
        return <SuppliersPage userRole={user.role} isSuperAdmin={isSuperAdmin} />;
      case "store_reports":
        return <StoreReportsPage />;
      case "store_settings":
        return <StoreSettingsPage userRole={user.role} isSuperAdmin={isSuperAdmin} />;

      // Local-PC-Only School 3D Plan & Timetable
      case "campus_3d":
        return isLocalPc ? (
          <School3DPlanPage
            userRole={user.role}
            onOpenTimetable={() => navigateTo("campus_timetable")}
          />
        ) : null;
      case "campus_timetable":
        return isLocalPc ? (
          <SchoolTimetablePage
            userRole={user.role}
            onOpen3D={() => navigateTo("campus_3d")}
          />
        ) : null;
      default:
        return null;
    }
  };

  return (
    <Layout
      activePage={isReportOnly ? "reports" : isTeacherOnly ? "student_attendance" : activePage}
      onNavigate={(page) => {
        if (isReportOnly) {
          navigateTo("reports");
          return;
        }
        if (isTeacherOnly) {
          navigateTo("student_attendance");
          return;
        }
        if (page !== "daily") setDeptFilter("");
        navigateTo(page);
      }}
      user={user}
      syncStatus={syncStatus}
      syncing={syncing}
      isOnline={isOnline}
      lastUpdatedAt={lastUpdatedAt}
      onRefreshData={triggerManualRefresh}
      onSyncNow={handleSyncNow}
      onLogout={handleLogout}
    >
      {renderPage()}
    </Layout>
  );
}
