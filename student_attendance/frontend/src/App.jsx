import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Check,
  CheckCheck,
  Cloud,
  CloudOff,
  Download,
  FileText,
  LogOut,
  MessageCircle,
  RefreshCw,
  Search,
  UserCheck,
  UserX,
  CalendarClock,
} from "lucide-react";

const API_ROOT = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const TOKEN_KEY = "ies_sa_token_v1";
const USER_KEY = "ies_sa_user_v1";
const QUEUE_KEY = "ies_sa_offline_queue_v1";

function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY) || "";
  } catch {
    return "";
  }
}

function setSession(token, user) {
  try {
    if (token) {
      localStorage.setItem(TOKEN_KEY, token);
      localStorage.setItem(USER_KEY, JSON.stringify(user || null));
      document.cookie = `${TOKEN_KEY}=${encodeURIComponent(token)}; path=/; max-age=315360000; SameSite=Lax`;
    } else {
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(USER_KEY);
      document.cookie = `${TOKEN_KEY}=; path=/; max-age=0; SameSite=Lax`;
    }
  } catch {
    // ignore storage limits
  }
}

function loadOfflineQueue() {
  try {
    const raw = localStorage.getItem(QUEUE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

function saveOfflineQueue(list) {
  try {
    localStorage.setItem(QUEUE_KEY, JSON.stringify(list || []));
  } catch {
    // ignore
  }
}

async function apiCall(path, options = {}) {
  const token = getToken();
  const headers = { ...(options.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const resp = await fetch(`${API_ROOT}${path}`, { ...options, headers });
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    if (resp.status === 401) {
      setSession("", null);
    }
    throw new Error(data.detail || `Request failed (${resp.status})`);
  }
  return data;
}

export default function App() {
  const [user, setUser] = useState(() => {
    try {
      const raw = localStorage.getItem(USER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  });
  const [checkingAuth, setCheckingAuth] = useState(Boolean(getToken()));
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState("");
  const [loggingIn, setLoggingIn] = useState(false);

  const [installPrompt, setInstallPrompt] = useState(null);
  const [isOnline, setIsOnline] = useState(typeof navigator !== "undefined" ? navigator.onLine : true);

  const todayIso = new Date().toLocaleDateString("en-CA");
  const [date, setDate] = useState(todayIso);
  const [classes, setClasses] = useState([]);
  const [divisionId, setDivisionId] = useState("");
  const [rows, setRows] = useState([]);
  const [absentees, setAbsentees] = useState([]);
  const [loading, setLoading] = useState(false);
  const [saveState, setSaveState] = useState("SAVED"); // SAVED | SAVING | OFFLINE_QUEUED
  const [pendingQueueCount, setPendingQueueCount] = useState(() => loadOfflineQueue().length);
  const [tab, setTab] = useState("mark"); // quick | mark | absentees
  const [filter, setFilter] = useState("ALL"); // ALL | UNMARKED | ABSENT | LEAVE | PRESENT
  const [search, setSearch] = useState("");
  const [globalQuery, setGlobalQuery] = useState("");
  const [globalResults, setGlobalResults] = useState([]);
  const [searchingGlobal, setSearchingGlobal] = useState(false);
  const [schoolSummary, setSchoolSummary] = useState(null);
  const [markingSchool, setMarkingSchool] = useState(false);
  const [toast, setToast] = useState("");

  useEffect(() => {
    const onPrompt = (e) => {
      e.preventDefault();
      setInstallPrompt(e);
    };
    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    window.addEventListener("beforeinstallprompt", onPrompt);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("beforeinstallprompt", onPrompt);
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  const showToast = (text) => {
    setToast(text);
    setTimeout(() => setToast((cur) => (cur === text ? "" : cur)), 3200);
  };

  useEffect(() => {
    if (!getToken()) {
      setCheckingAuth(false);
      return;
    }
    apiCall("/api/auth/me")
      .then((res) => {
        setUser(res.user);
        setClasses(res.classes || []);
        if (res.user?.role && res.user.role !== "TEACHER") {
          setTab("quick");
        }
        if (!divisionId && res.classes?.[0]?.divisions?.[0]?.id) {
          setDivisionId(res.classes[0].divisions[0].id);
        }
      })
      .catch(() => {
        setUser(null);
      })
      .finally(() => setCheckingAuth(false));
  }, []);

  const activeDate = user?.role === "TEACHER" ? todayIso : date;

  const loadSheet = useCallback(() => {
    if (!user) return;
    setLoading(true);
    const q = new URLSearchParams({ date: activeDate });
    if (divisionId) q.set("division_id", divisionId);
    apiCall(`/api/attendance?${q.toString()}`)
      .then((res) => {
        setClasses(res.classes || []);
        if (!divisionId && res.selected_division_id) {
          setDivisionId(res.selected_division_id);
        }
        setRows(res.rows || []);
      })
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [user, activeDate, divisionId]);

  const loadAbsentees = useCallback(() => {
    if (!user) return;
    apiCall(`/api/absentees?date=${activeDate}`)
      .then((res) => setAbsentees(res.rows || []))
      .catch(() => {});
  }, [user, activeDate]);

  const loadSchoolSummary = useCallback(() => {
    if (!user) return;
    apiCall(`/api/summary?date=${activeDate}`)
      .then(setSchoolSummary)
      .catch(() => {});
  }, [user, activeDate]);

  useEffect(() => {
    if (user) {
      loadSheet();
      loadAbsentees();
      loadSchoolSummary();
    }
  }, [user, loadSheet, loadAbsentees, loadSchoolSummary]);

  useEffect(() => {
    if (!user || !globalQuery.trim()) {
      setGlobalResults([]);
      return undefined;
    }
    const timer = setTimeout(() => {
      setSearchingGlobal(true);
      apiCall(`/api/students/search?date=${activeDate}&q=${encodeURIComponent(globalQuery.trim())}`)
        .then((res) => setGlobalResults(res.rows || []))
        .catch(() => setGlobalResults([]))
        .finally(() => setSearchingGlobal(false));
    }, 180);
    return () => clearTimeout(timer);
  }, [user, activeDate, globalQuery]);

  // Flush queued offline attendance taps automatically when back online
  const flushOfflineQueue = useCallback(async () => {
    const queued = loadOfflineQueue();
    if (!queued.length || !navigator.onLine) return;
    setSaveState("SAVING");
    try {
      const byDate = {};
      for (const item of queued) {
        const d = item.date || activeDate;
        byDate[d] = byDate[d] || [];
        byDate[d].push({ student_id: item.student_id, status: item.status, remarks: item.remarks || "" });
      }
      for (const [d, entries] of Object.entries(byDate)) {
        await apiCall("/api/attendance/mark-batch", {
          method: "POST",
          body: JSON.stringify({ date: d, entries }),
        });
      }
      saveOfflineQueue([]);
      setPendingQueueCount(0);
      setSaveState("SAVED");
      loadSheet();
      loadAbsentees();
      showToast("Offline marks synced to cloud.");
    } catch {
      setSaveState("OFFLINE_QUEUED");
    }
  }, [activeDate, loadSheet, loadAbsentees]);

  useEffect(() => {
    if (isOnline && user && pendingQueueCount > 0) {
      flushOfflineQueue();
    }
  }, [isOnline, user, pendingQueueCount, flushOfflineQueue]);

  // Refresh WhatsApp delivery statuses on Absentees tab every 12 seconds
  useEffect(() => {
    if (!user || tab !== "absentees") return undefined;
    const id = setInterval(loadAbsentees, 12000);
    return () => clearInterval(id);
  }, [user, tab, loadAbsentees]);

  const handleLogin = async (e) => {
    e.preventDefault();
    setLoginError("");
    setLoggingIn(true);
    try {
      const res = await apiCall("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      setSession(res.token, res.user);
      setUser(res.user);
      setClasses(res.classes || []);
      setTab(res.user?.role && res.user.role !== "TEACHER" ? "quick" : "mark");
      const firstDiv = res.classes?.[0]?.divisions?.[0]?.id || "";
      setDivisionId(firstDiv);
      setPassword("");
    } catch (err) {
      setLoginError(err.message || "Sign in failed.");
    } finally {
      setLoggingIn(false);
    }
  };

  const handleLogout = () => {
    setSession("", null);
    setUser(null);
    setRows([]);
    setDivisionId("");
  };

  const handleMarkLive = async (studentId, nextStatus, remarksOverride = null) => {
    const existing =
      rows.find((r) => r.student_id === studentId) ||
      globalResults.find((r) => r.student_id === studentId);
    const remarks = remarksOverride !== null ? remarksOverride : existing?.remarks || "";

    const patchRow = (r) =>
      r.student_id === studentId
        ? {
            ...r,
            status: nextStatus,
            remarks,
            whatsapp_queued: nextStatus === "ABSENT" || nextStatus === "LEAVE",
            whatsapp_status:
              nextStatus === "ABSENT" || nextStatus === "LEAVE" ? "QUEUED_FOR_PC" : "",
          }
        : r;

    setRows((prev) => prev.map(patchRow));
    setGlobalResults((prev) => prev.map(patchRow));
    setSaveState("SAVING");
    try {
      await apiCall("/api/attendance/mark-live", {
        method: "POST",
        body: JSON.stringify({
          date: activeDate,
          student_id: studentId,
          status: nextStatus,
          remarks,
        }),
      });
      setSaveState("SAVED");
      loadSchoolSummary();
      if (nextStatus === "ABSENT" || nextStatus === "LEAVE") {
        showToast(
          `${existing?.full_name || "Student"} marked ${nextStatus} — auto-saved & Parent WhatsApp queued on school PC.`
        );
        loadAbsentees();
      }
    } catch {
      const q = loadOfflineQueue().filter(
        (x) => !(x.student_id === studentId && x.date === activeDate)
      );
      q.push({ date: activeDate, student_id: studentId, status: nextStatus, remarks });
      saveOfflineQueue(q);
      setPendingQueueCount(q.length);
      setSaveState("OFFLINE_QUEUED");
    }
  };

  const handleMarkPendingPresent = async () => {
    const targets = rows.filter((r) => !r.status || r.status === "UNMARKED");
    if (!targets.length) {
      showToast("All students in this class are already marked.");
      return;
    }
    setRows((prev) =>
      prev.map((r) =>
        !r.status || r.status === "UNMARKED" ? { ...r, status: "PRESENT", whatsapp_queued: false } : r
      )
    );
    setSaveState("SAVING");
    try {
      await apiCall("/api/attendance/mark-batch", {
        method: "POST",
        body: JSON.stringify({
          date: activeDate,
          entries: targets.map((t) => ({ student_id: t.student_id, status: "PRESENT", remarks: "" })),
        }),
      });
      setSaveState("SAVED");
      showToast(`Marked ${targets.length} remaining student(s) Present.`);
    } catch {
      setSaveState("OFFLINE_QUEUED");
    }
  };

  const handleMarkAllSchoolPresent = async () => {
    const pendingCnt = schoolSummary?.unmarked ?? 0;
    if (
      !window.confirm(
        `Mark all ${pendingCnt} remaining pending students PRESENT for ${activeDate}? Existing Absent/Leave marks will NOT change.`
      )
    ) {
      return;
    }
    setMarkingSchool(true);
    setSaveState("SAVING");
    try {
      const res = await apiCall("/api/attendance/mark-remaining-present", {
        method: "POST",
        body: JSON.stringify({ date: activeDate }),
      });
      setSchoolSummary(res.summary || null);
      setSaveState("SAVED");
      loadSheet();
      loadAbsentees();
      if (globalQuery.trim()) {
        apiCall(`/api/students/search?date=${activeDate}&q=${encodeURIComponent(globalQuery.trim())}`)
          .then((sres) => setGlobalResults(sres.rows || []))
          .catch(() => {});
      }
      showToast(`Marked ${res.marked_present_count || 0} pending students Present across school!`);
    } catch (err) {
      setSaveState("OFFLINE_QUEUED");
      showToast(err.message || "Failed to mark remaining present.");
    } finally {
      setMarkingSchool(false);
    }
  };

  const summary = useMemo(() => {
    let present = 0;
    let absent = 0;
    let leave = 0;
    let unmarked = 0;
    for (const r of rows) {
      if (r.status === "PRESENT" || r.status === "LATE") present += 1;
      else if (r.status === "ABSENT") absent += 1;
      else if (r.status === "LEAVE") leave += 1;
      else unmarked += 1;
    }
    return { total: rows.length, present, absent, leave, unmarked };
  }, [rows]);

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    return rows.filter((r) => {
      if (filter === "UNMARKED" && r.status && r.status !== "UNMARKED") return false;
      if (filter === "ABSENT" && r.status !== "ABSENT") return false;
      if (filter === "LEAVE" && r.status !== "LEAVE") return false;
      if (filter === "PRESENT" && r.status !== "PRESENT" && r.status !== "LATE") return false;
      if (!q) return true;
      return (
        (r.full_name || "").toLowerCase().includes(q) ||
        (r.admission_number || "").toLowerCase().includes(q) ||
        (r.roll_number || "").toLowerCase().includes(q)
      );
    });
  }, [rows, filter, search]);

  const allDivisions = useMemo(() => {
    const out = [];
    for (const c of classes) {
      for (const d of c.divisions || []) {
        out.push({ id: d.id, label: d.name.startsWith(c.name) ? d.name : `${c.name} · ${d.name}` });
      }
    }
    return out;
  }, [classes]);

  const activeDivLabel = allDivisions.find((d) => d.id === divisionId)?.label || "Class";

  if (checkingAuth) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 text-sm text-slate-500">
        Opening IES Student Attendance...
      </div>
    );
  }

  if (!user) {
    return (
      <div className="min-h-screen bg-gradient-to-b from-[#0a235a] to-[#081229] flex flex-col items-center justify-center p-4">
        <div className="w-full max-w-sm bg-white rounded-3xl shadow-2xl p-6 space-y-5">
          <div className="flex items-center gap-3">
            <img
              src="/ies-crest.png"
              alt="IES Crest"
              className="w-12 h-12 rounded-full border border-slate-200 object-contain shrink-0"
            />
            <div>
              <h1 className="text-lg font-extrabold text-slate-900 leading-tight">
                IES Student Attendance
              </h1>
              <p className="text-xs text-slate-500">Irshad English School, Melattur</p>
            </div>
          </div>

          <form onSubmit={handleLogin} className="space-y-3.5">
            {loginError && (
              <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-xs font-semibold text-red-700">
                {loginError}
              </div>
            )}
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">
                Class Teacher Username
              </label>
              <input
                type="text"
                required
                autoFocus
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="e.g. 1A, 2B, LKGA, admin"
                className="w-full px-3.5 py-3 rounded-xl border border-slate-300 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-600/30"
              />
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Password</label>
              <input
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="password"
                className="w-full px-3.5 py-3 rounded-xl border border-slate-300 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-600/30"
              />
            </div>
            <button
              type="submit"
              disabled={loggingIn}
              className="w-full py-3.5 rounded-xl bg-[#0a235a] hover:bg-[#12337d] text-white font-bold text-sm shadow-md active:scale-[0.99]"
            >
              {loggingIn ? "Signing In..." : "Open Today Attendance"}
            </button>
          </form>

          {installPrompt && (
            <button
              type="button"
              onClick={async () => {
                installPrompt.prompt();
                await installPrompt.userChoice.catch(() => {});
                setInstallPrompt(null);
              }}
              className="w-full py-2.5 rounded-xl border border-blue-200 bg-blue-50 text-blue-800 text-xs font-bold flex items-center justify-center gap-2"
            >
              <Download className="w-4 h-4" /> Install Mobile App Icon
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-100 pb-24">
      {/* Sticky Top App Bar */}
      <header className="sticky top-0 z-30 bg-[#0a235a] text-white shadow-md">
        <div className="max-w-lg mx-auto px-3.5 py-2.5 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 min-w-0">
            <img
              src="/ies-crest.png"
              alt="IES"
              className="w-9 h-9 rounded-full bg-white p-0.5 object-contain shrink-0"
            />
            <div className="min-w-0">
              <div className="text-sm font-extrabold truncate">{activeDivLabel}</div>
              <div className="text-[11px] text-blue-200 flex items-center gap-1.5">
                <span>{activeDate}</span>
                <span>•</span>
                {saveState === "SAVING" ? (
                  <span className="text-amber-300 font-semibold">Live Saving...</span>
                ) : saveState === "OFFLINE_QUEUED" ? (
                  <span className="text-rose-300 font-semibold flex items-center gap-1">
                    <CloudOff className="w-3 h-3" /> {pendingQueueCount} Queued
                  </span>
                ) : (
                  <span className="text-emerald-300 font-semibold flex items-center gap-1">
                    <Cloud className="w-3 h-3" /> Live Saved
                  </span>
                )}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            {installPrompt && (
              <button
                type="button"
                onClick={async () => {
                  installPrompt.prompt();
                  await installPrompt.userChoice.catch(() => {});
                  setInstallPrompt(null);
                }}
                className="p-2 rounded-lg bg-white/10 hover:bg-white/20"
                title="Install App"
              >
                <Download className="w-4 h-4" />
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                loadSheet();
                loadAbsentees();
              }}
              className="p-2 rounded-lg bg-white/10 hover:bg-white/20"
              title="Refresh"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
            </button>
            <button
              type="button"
              onClick={handleLogout}
              className="p-2 rounded-lg bg-white/10 hover:bg-rose-500/80"
              title="Sign Out"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Class & Tab Selector Bar (hidden in clean 2-button Teacher view) */}
        {user.role !== "TEACHER" && (
        <div className="max-w-lg mx-auto px-3.5 pb-2.5 flex items-center gap-2">
          {allDivisions.length > 1 && (
            <select
              value={divisionId}
              onChange={(e) => setDivisionId(e.target.value)}
              className="flex-1 bg-white/15 border border-white/20 text-white rounded-xl px-2.5 py-1.5 text-xs font-bold focus:outline-none"
            >
              {allDivisions.map((d) => (
                <option key={d.id} value={d.id} className="text-slate-900">
                  {d.label}
                </option>
              ))}
            </select>
          )}
          <input
            type="date"
            value={date}
            onChange={(e) => setDate(e.target.value)}
            className="bg-white/15 border border-white/20 text-white rounded-xl px-2.5 py-1 text-xs font-bold"
          />
          <div className="flex bg-white/15 rounded-xl p-0.5 text-xs font-bold ml-auto shrink-0">
            <button
              type="button"
              onClick={() => setTab("quick")}
              className={`px-2.5 py-1 rounded-lg ${
                tab === "quick" ? "bg-white text-[#0a235a]" : "text-white/90"
              }`}
            >
              Quick Mark
            </button>
            <button
              type="button"
              onClick={() => setTab("mark")}
              className={`px-2.5 py-1 rounded-lg ${tab === "mark" ? "bg-white text-[#0a235a]" : "text-white/90"}`}
            >
              Class ({summary.total})
            </button>
            <button
              type="button"
              onClick={() => setTab("absentees")}
              className={`px-2.5 py-1 rounded-lg ${
                tab === "absentees" ? "bg-white text-[#0a235a]" : "text-white/90"
              }`}
            >
              Abs ({absentees.length})
            </button>
          </div>
        </div>
        )}
      </header>

      <main className="max-w-lg mx-auto px-3 pt-3 space-y-3">
        {toast && (
          <div className="p-2.5 rounded-xl bg-emerald-600 text-white text-xs font-semibold shadow-sm flex items-center gap-2">
            <CheckCheck className="w-4 h-4 shrink-0" />
            <span>{toast}</span>
          </div>
        )}

        {/* Live Counters Strip (Admin only; Teacher view goes straight to student list) */}
        {user.role !== "TEACHER" && (
        <div className="grid grid-cols-4 gap-2 text-center">
          <div className="bg-white rounded-2xl p-2 border border-slate-200 shadow-2xs">
            <div className="text-[10px] font-bold uppercase text-slate-400">Present</div>
            <div className="text-lg font-extrabold text-emerald-600">
              {tab === "quick" && schoolSummary ? schoolSummary.present : summary.present}
            </div>
          </div>
          <div className="bg-white rounded-2xl p-2 border border-slate-200 shadow-2xs">
            <div className="text-[10px] font-bold uppercase text-slate-400">Absent</div>
            <div className="text-lg font-extrabold text-rose-600">
              {tab === "quick" && schoolSummary ? schoolSummary.absent : summary.absent}
            </div>
          </div>
          <div className="bg-white rounded-2xl p-2 border border-slate-200 shadow-2xs">
            <div className="text-[10px] font-bold uppercase text-slate-400">Leave</div>
            <div className="text-lg font-extrabold text-amber-600">
              {tab === "quick" && schoolSummary ? schoolSummary.leave : summary.leave}
            </div>
          </div>
          <div className="bg-white rounded-2xl p-2 border border-slate-200 shadow-2xs">
            <div className="text-[10px] font-bold uppercase text-slate-400">Pending</div>
            <div className="text-lg font-extrabold text-slate-700">
              {tab === "quick" && schoolSummary ? schoolSummary.unmarked : summary.unmarked}
            </div>
          </div>
        </div>
        )}

        {tab === "quick" ? (
          <div className="space-y-3">
            {/* Whole-School Morning Send Present Card */}
            <div className="bg-white rounded-2xl border border-slate-200 p-3.5 shadow-2xs space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <div className="text-xs font-extrabold text-slate-900">
                    Morning Quick Absent &amp; Send Present
                  </div>
                  <div className="text-[11px] text-slate-500">
                    1. Search Adm No or Name below to mark Absent/Leave · 2. Send Present for all remaining students.
                  </div>
                </div>
              </div>
              <button
                type="button"
                disabled={markingSchool}
                onClick={handleMarkAllSchoolPresent}
                className="w-full py-3 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60 text-white font-extrabold text-xs shadow-sm flex items-center justify-center gap-2 active:scale-[0.99]"
              >
                <Check className="w-4 h-4" />
                {markingSchool
                  ? "Marking All Pending Present..."
                  : `Send Present for Remaining (${schoolSummary?.unmarked ?? 0} Pending Students)`}
              </button>
            </div>

            {/* Global Admission No / Name Search */}
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5" />
              <input
                type="text"
                autoFocus
                value={globalQuery}
                onChange={(e) => setGlobalQuery(e.target.value)}
                placeholder="Type Admission No (e.g. 2520) or Student Name..."
                className="w-full pl-10 pr-3 py-3 rounded-2xl bg-white border-2 border-blue-200 text-sm font-medium shadow-2xs focus:outline-none focus:border-blue-600"
              />
            </div>

            {searchingGlobal && (
              <div className="text-center text-xs text-slate-500 py-2">Searching all classes...</div>
            )}

            <div className="space-y-2.5">
              {globalResults.map((stu) => {
                const isPresent = stu.status === "PRESENT" || stu.status === "LATE";
                const isAbsent = stu.status === "ABSENT";
                const isLeave = stu.status === "LEAVE";
                return (
                  <div
                    key={stu.student_id}
                    className={`bg-white rounded-2xl border p-3 shadow-2xs ${
                      isAbsent
                        ? "border-rose-300 bg-rose-50/40"
                        : isLeave
                        ? "border-amber-300 bg-amber-50/40"
                        : isPresent
                        ? "border-emerald-200"
                        : "border-slate-200"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2 mb-2.5">
                      <div className="min-w-0">
                        <div className="text-[15px] font-extrabold text-slate-900">
                          {stu.full_name}
                        </div>
                        <div className="text-xs text-slate-500 mt-0.5 flex flex-wrap items-center gap-2">
                          <span className="px-1.5 py-0.5 rounded bg-slate-100 font-bold text-slate-700">
                            {stu.division_name || stu.class_name}
                          </span>
                          <span>Adm {stu.admission_number}</span>
                          {stu.parent_phone && <span>• {stu.parent_phone}</span>}
                        </div>
                      </div>
                      {(isAbsent || isLeave) && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-extrabold bg-blue-100 text-blue-800 shrink-0">
                          {stu.whatsapp_status === "SENT" ? "WA Sent" : "PC Auto-WA"}
                        </span>
                      )}
                    </div>
                    <div className="grid grid-cols-3 gap-2">
                      <button
                        type="button"
                        onClick={() => handleMarkLive(stu.student_id, "PRESENT")}
                        className={`min-h-[44px] rounded-xl font-bold text-xs flex items-center justify-center gap-1 border active:scale-95 ${
                          isPresent
                            ? "bg-emerald-600 text-white border-emerald-600"
                            : "bg-slate-50 text-slate-700 border-slate-200"
                        }`}
                      >
                        <UserCheck className="w-4 h-4" /> Present
                      </button>
                      <button
                        type="button"
                        onClick={() => handleMarkLive(stu.student_id, "ABSENT")}
                        className={`min-h-[44px] rounded-xl font-bold text-xs flex items-center justify-center gap-1 border active:scale-95 ${
                          isAbsent
                            ? "bg-rose-600 text-white border-rose-600"
                            : "bg-slate-50 text-slate-700 border-slate-200"
                        }`}
                      >
                        <UserX className="w-4 h-4" /> Absent
                      </button>
                      <button
                        type="button"
                        onClick={() => handleMarkLive(stu.student_id, "LEAVE")}
                        className={`min-h-[44px] rounded-xl font-bold text-xs flex items-center justify-center gap-1 border active:scale-95 ${
                          isLeave
                            ? "bg-amber-500 text-white border-amber-500"
                            : "bg-slate-50 text-slate-700 border-slate-200"
                        }`}
                      >
                        <CalendarClock className="w-4 h-4" /> Leave
                      </button>
                    </div>
                    {isLeave && (
                      <input
                        type="text"
                        defaultValue={stu.remarks || ""}
                        onBlur={(e) => {
                          if (e.target.value !== (stu.remarks || "")) {
                            handleMarkLive(stu.student_id, "LEAVE", e.target.value);
                          }
                        }}
                        placeholder="Optional leave reason (auto-saves)..."
                        className="mt-2 w-full px-3 py-1.5 rounded-xl border border-amber-200 bg-white text-xs focus:outline-none"
                      />
                    )}
                  </div>
                );
              })}
              {globalQuery.trim() && !searchingGlobal && globalResults.length === 0 && (
                <div className="bg-white rounded-2xl border border-slate-200 p-6 text-center text-xs text-slate-500">
                  No student found matching &ldquo;{globalQuery}&rdquo;.
                </div>
              )}
              {!globalQuery.trim() && (
                <div className="bg-white rounded-2xl border border-dashed border-slate-300 p-6 text-center text-xs text-slate-500">
                  Search any Admission No or Student Name above to quickly mark Absent or Leave, or switch to the <b>Class</b> tab to mark a division row by row.
                </div>
              )}
            </div>
          </div>
        ) : tab === "mark" ? (
          <>
            {/* Search & Quick Filter */}
            <div className="space-y-2">
              <div className="flex gap-2">
                <div className="relative flex-1">
                  <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                  <input
                    type="text"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search student name or Adm No..."
                    className="w-full pl-9 pr-3 py-2.5 rounded-2xl bg-white border border-slate-200 text-sm shadow-2xs focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                  />
                </div>
                {summary.unmarked > 0 && (
                  <button
                    type="button"
                    onClick={handleMarkPendingPresent}
                    className="px-3 py-2 rounded-2xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-extrabold shadow-2xs shrink-0 active:scale-95"
                  >
                    All Present
                  </button>
                )}
              </div>

              {user.role !== "TEACHER" && (
              <div className="flex gap-1.5 overflow-x-auto pb-1">
                {[
                  { id: "ALL", label: "All" },
                  { id: "UNMARKED", label: `Pending (${summary.unmarked})` },
                  { id: "ABSENT", label: `Absent (${summary.absent})` },
                  { id: "LEAVE", label: `Leave (${summary.leave})` },
                  { id: "PRESENT", label: `Present (${summary.present})` },
                ].map((f) => (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => setFilter(f.id)}
                    className={`px-3 py-1.5 rounded-full text-xs font-bold whitespace-nowrap border ${
                      filter === f.id
                        ? "bg-[#0a235a] text-white border-[#0a235a]"
                        : "bg-white text-slate-600 border-slate-200"
                    }`}
                  >
                    {f.label}
                  </button>
                ))}
              </div>
              )}
            </div>

            {/* Big Thumb-Friendly Student Cards */}
            <div className="space-y-2.5">
              {filteredRows.map((stu, idx) => {
                const isPresent = stu.status === "PRESENT" || stu.status === "LATE";
                const isAbsent = stu.status === "ABSENT";
                const isLeave = stu.status === "LEAVE";
                return (
                  <div
                    key={stu.student_id}
                    className={`bg-white rounded-2xl border p-3 shadow-2xs transition ${
                      isAbsent
                        ? "border-rose-300 bg-rose-50/40"
                        : isLeave
                        ? "border-amber-300 bg-amber-50/40"
                        : isPresent
                        ? "border-emerald-200"
                        : "border-slate-200"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2 mb-2.5">
                      <div className="min-w-0">
                        <div className="text-[15px] font-extrabold text-slate-900 leading-snug">
                          {idx + 1}. {stu.full_name}
                        </div>
                        {user.role !== "TEACHER" && (
                          <div className="text-xs text-slate-500 mt-0.5 flex flex-wrap items-center gap-2">
                            <span>Adm {stu.admission_number}</span>
                            {stu.roll_number && <span>• Roll {stu.roll_number}</span>}
                            {stu.parent_phone && <span>• {stu.parent_phone}</span>}
                          </div>
                        )}
                      </div>
                      {user.role !== "TEACHER" && (isAbsent || isLeave) && (
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-extrabold shrink-0 flex items-center gap-1 ${
                            stu.whatsapp_status === "SENT"
                              ? "bg-emerald-100 text-emerald-800"
                              : stu.whatsapp_status === "NO_PHONE"
                              ? "bg-slate-200 text-slate-600"
                              : "bg-blue-100 text-blue-800"
                          }`}
                        >
                          <MessageCircle className="w-3 h-3" />
                          {stu.whatsapp_status === "SENT"
                            ? "WA Sent"
                            : stu.whatsapp_status === "NO_PHONE"
                            ? "No Phone"
                            : "PC Auto-WA"}
                        </span>
                      )}
                    </div>

                    <div className={`grid gap-2 ${user.role === "TEACHER" ? "grid-cols-2" : "grid-cols-3"}`}>
                      <button
                        type="button"
                        onClick={() => handleMarkLive(stu.student_id, "PRESENT")}
                        className={`min-h-[44px] rounded-xl font-bold text-xs flex items-center justify-center gap-1.5 border active:scale-95 ${
                          isPresent
                            ? "bg-emerald-600 text-white border-emerald-600 shadow-sm"
                            : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-emerald-50"
                        }`}
                      >
                        <UserCheck className="w-4 h-4" /> Present
                      </button>
                      <button
                        type="button"
                        onClick={() => handleMarkLive(stu.student_id, "ABSENT")}
                        className={`min-h-[44px] rounded-xl font-bold text-xs flex items-center justify-center gap-1.5 border active:scale-95 ${
                          isAbsent
                            ? "bg-rose-600 text-white border-rose-600 shadow-sm"
                            : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-rose-50"
                        }`}
                      >
                        <UserX className="w-4 h-4" /> Absent
                      </button>
                      {user.role !== "TEACHER" && (
                        <button
                          type="button"
                          onClick={() => handleMarkLive(stu.student_id, "LEAVE")}
                          className={`min-h-[44px] rounded-xl font-bold text-xs flex items-center justify-center gap-1.5 border active:scale-95 ${
                            isLeave
                              ? "bg-amber-500 text-white border-amber-500 shadow-sm"
                              : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-amber-50"
                          }`}
                        >
                          <CalendarClock className="w-4 h-4" /> Leave
                        </button>
                      )}
                    </div>

                    {user.role !== "TEACHER" && isLeave && (
                      <input
                        type="text"
                        defaultValue={stu.remarks || ""}
                        onBlur={(e) => {
                          if (e.target.value !== (stu.remarks || "")) {
                            handleMarkLive(stu.student_id, "LEAVE", e.target.value);
                          }
                        }}
                        placeholder="Optional leave reason (auto-saves)..."
                        className="mt-2 w-full px-3 py-1.5 rounded-xl border border-amber-200 bg-white text-xs focus:outline-none"
                      />
                    )}
                  </div>
                );
              })}

              {!loading && filteredRows.length === 0 && (
                <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-xs text-slate-500">
                  No students match this filter.
                </div>
              )}
            </div>
          </>
        ) : (
          /* Absentees & Auto-Parent WhatsApp Tab */
          <div className="space-y-2.5">
            <div className="bg-blue-50 border border-blue-200 rounded-2xl p-3 text-xs text-blue-900">
              <b>Auto-Parent WhatsApp Active on School PC:</b> Every student marked <b>Absent</b> or{" "}
              <b>Leave</b> saves live to cloud &amp; local PC and sends an automatic WhatsApp alert to
              their parent&apos;s mobile number.
            </div>
            {absentees.map((a) => (
              <div
                key={`${a.student_id}_${a.status}`}
                className="bg-white rounded-2xl border border-slate-200 p-3 flex items-center justify-between gap-2 shadow-2xs"
              >
                <div className="min-w-0">
                  <div className="text-sm font-extrabold text-slate-900 truncate">{a.full_name}</div>
                  <div className="text-xs text-slate-500">
                    {a.division_name || a.class_name} · Adm {a.admission_number} ·{" "}
                    {a.parent_phone || "No parent phone"}
                  </div>
                  {a.remarks && (
                    <div className="text-[11px] text-amber-700 mt-0.5 flex items-center gap-1">
                      <FileText className="w-3 h-3" /> {a.remarks}
                    </div>
                  )}
                </div>
                <div className="flex flex-col items-end gap-1 shrink-0">
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-extrabold ${
                      a.status === "LEAVE"
                        ? "bg-amber-100 text-amber-800"
                        : "bg-rose-100 text-rose-800"
                    }`}
                  >
                    {a.status}
                  </span>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                      a.whatsapp_status === "SENT"
                        ? "bg-emerald-100 text-emerald-800"
                        : a.whatsapp_status === "FAILED"
                        ? "bg-red-100 text-red-700"
                        : "bg-slate-100 text-slate-700"
                    }`}
                  >
                    {a.whatsapp_status}
                  </span>
                </div>
              </div>
            ))}
            {absentees.length === 0 && (
              <div className="bg-white rounded-2xl border border-slate-200 p-8 text-center text-xs text-slate-500">
                No absent or leave students for {activeDate}.
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
