import React, { useCallback, useEffect, useState } from "react";
import { apiRequest, getStoredToken, getStoredUser, setStoredToken, setStoredUser } from "./api/client";
import { subscribeAttendanceRealtime } from "./lib/supabaseClient";
import Layout from "./components/Layout";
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

export default function App() {
  const [user, setUser] = useState(() => (getStoredToken() ? getStoredUser() : null));
  const [authChecking, setAuthChecking] = useState(() => Boolean(getStoredToken() && !getStoredUser()));
  const [activePage, setActivePage] = useState(() =>
    getStoredToken() && getStoredUser()?.role === "REPORT_VIEWER" ? "reports" : "dashboard"
  );
  const [selectedDate, setSelectedDate] = useState("");
  const [deptFilter, setDeptFilter] = useState("");
  const [syncStatus, setSyncStatus] = useState(null);
  const [syncing, setSyncing] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const [isOnline, setIsOnline] = useState(typeof navigator !== "undefined" ? navigator.onLine : true);
  const [lastUpdatedAt, setLastUpdatedAt] = useState(null);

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
    // Periodic reconciliation refetch every 45s while tab is visible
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
        if (u?.role === "REPORT_VIEWER") {
          setActivePage("reports");
        }
      })
      .catch(() => {
        // Keep persistent token across offline/timeout; 401 handler inside apiRequest clears invalid tokens
      })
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
    setActivePage(u?.role === "REPORT_VIEWER" ? "reports" : "dashboard");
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
    return <LoginPage onLoginSuccess={handleLoginSuccess} />;
  }

  const isReportOnly = user?.role === "REPORT_VIEWER";

  const renderPage = () => {
    if (isReportOnly) {
      return <ReportsPage selectedDate={selectedDate} userRole={user.role} />;
    }
    switch (activePage) {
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
              setActivePage("daily");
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
        return <MonthlyAttendancePage />;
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
      default:
        return null;
    }
  };

  return (
    <Layout
      activePage={isReportOnly ? "reports" : activePage}
      onNavigate={(page) => {
        if (isReportOnly) {
          setActivePage("reports");
          return;
        }
        if (page !== "daily") setDeptFilter("");
        setActivePage(page);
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
