import React, { useEffect, useRef, useState } from "react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from "recharts";
import {
  Users,
  CheckCircle2,
  XCircle,
  Clock,
  AlertTriangle,
  CalendarOff,
  Search,
} from "lucide-react";
import { apiRequest, formatClockTime, formatMinutes, loadOfflineCache, saveOfflineCache } from "../api/client";
import StatusBadge from "../components/StatusBadge";

function StatCard({ title, value, subtitle, accent, icon: Icon }) {
  const accentMap = {
    blue: "border-l-blue-600 text-blue-600 bg-blue-50",
    green: "border-l-emerald-600 text-emerald-600 bg-emerald-50",
    red: "border-l-red-600 text-red-600 bg-red-50",
    amber: "border-l-amber-500 text-amber-600 bg-amber-50",
    orange: "border-l-orange-500 text-orange-600 bg-orange-50",
    indigo: "border-l-indigo-600 text-indigo-600 bg-indigo-50",
  };
  const cls = accentMap[accent] || accentMap.blue;
  const [borderCls, textCls, bgCls] = cls.split(" ");

  return (
    <div className={`bg-white rounded-xl border border-slate-200 border-l-4 ${borderCls} p-4 shadow-sm`}>
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">{title}</p>
          <p className="text-2xl font-bold text-slate-900 mt-1">{value}</p>
          {subtitle && <p className="text-xs text-slate-500 mt-1">{subtitle}</p>}
        </div>
        <div className={`p-2 rounded-lg ${bgCls} ${textCls}`}>
          <Icon className="w-5 h-5" />
        </div>
      </div>
    </div>
  );
}

export default function DashboardPage({ selectedDate, onDateChange, refreshKey, onSyncStatus }) {
  const cacheKey = `dash_${selectedDate || "latest"}`;
  const [data, setData] = useState(() => loadOfflineCache(cacheKey)?.data || null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const skipNextDateEffectRef = useRef(false);

  useEffect(() => {
    if (skipNextDateEffectRef.current) {
      skipNextDateEffectRef.current = false;
      return;
    }
    let active = true;
    setLoading(true);
    setError("");
    const query = selectedDate ? `?date=${selectedDate}` : "";
    apiRequest(`/dashboard/${query}`, { timeoutMs: 25000 })
      .then((res) => {
        if (!active) return;
        setData(res);
        if (onSyncStatus && res.sync_status) {
          onSyncStatus(res.sync_status);
        }
        saveOfflineCache("dash_latest", res);
        if (res.selected_date) {
          saveOfflineCache(`dash_${res.selected_date}`, res);
        }
        if (!selectedDate && res.selected_date) {
          skipNextDateEffectRef.current = true;
          onDateChange(res.selected_date);
        }
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedDate, refreshKey]);

  if (loading && !data) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-sm text-slate-500">
        Loading attendance dashboard...
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-sm text-red-700">
        Failed to load dashboard: {error}
      </div>
    );
  }

  if (!data) return null;

  const { cards, departments, trend, recent_punches, records } = data;
  const filteredRecords = (records || []).filter((r) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      r.employee_name.toLowerCase().includes(q) ||
      r.employee_code.toLowerCase().includes(q) ||
      r.department_name.toLowerCase().includes(q)
    );
  });

  return (
    <div className="space-y-6">
      {/* Top Toolbar */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-4 shadow-sm">
        <div>
          <h3 className="text-base font-bold text-slate-900">
            Daily Overview — {data.selected_date}
          </h3>
          <p className="text-xs text-slate-500">
            Attendance Rate: <span className="font-semibold text-blue-700">{cards.attendance_percentage}%</span>
            {data.latest_available_date && data.latest_available_date !== data.selected_date && (
              <>
                {" · "}
                <button
                  type="button"
                  onClick={() => onDateChange(data.latest_available_date)}
                  className="text-blue-600 hover:text-blue-800 font-semibold underline"
                >
                  Jump to latest ({data.latest_available_date})
                </button>
              </>
            )}
          </p>
        </div>

        <div className="flex items-center gap-3">
          <label className="text-xs font-semibold text-slate-600">Date:</label>
          <input
            type="date"
            value={selectedDate || data.selected_date || ""}
            onChange={(e) => onDateChange(e.target.value)}
            className="px-3 py-1.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        </div>
      </div>

      {/* 6 Summary Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
        <StatCard title="Total Staff" value={cards.total_employees} subtitle="Active employees" accent="blue" icon={Users} />
        <StatCard title="Present" value={cards.present} subtitle={`${cards.attendance_percentage}% attendance`} accent="green" icon={CheckCircle2} />
        <StatCard title="Absent" value={cards.absent} subtitle="No punch recorded" accent="red" icon={XCircle} />
        <StatCard title="Half Day" value={cards.half_day} subtitle="Single punch / short hrs" accent="amber" icon={AlertTriangle} />
        <StatCard title="Late" value={cards.late} subtitle="After grace period" accent="orange" icon={Clock} />
        <StatCard title="On Leave" value={cards.on_leave} subtitle={`WO: ${cards.weekly_off} · HO: ${cards.holiday}`} accent="indigo" icon={CalendarOff} />
      </div>

      {/* Department Cards + 14-Day Trend */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
          <h4 className="text-sm font-bold text-slate-900">Department-Wise Attendance</h4>
          <div className="space-y-3">
            {departments.map((d) => (
              <div key={d.department_id} className="p-3.5 rounded-lg bg-slate-50 border border-slate-200">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-sm font-semibold text-slate-800">{d.department_name}</span>
                  <span className="text-xs font-bold text-blue-700">{d.percentage}%</span>
                </div>
                <div className="w-full h-2 bg-slate-200 rounded-full overflow-hidden mb-2">
                  <div
                    className="h-full bg-emerald-500 rounded-full"
                    style={{ width: `${Math.min(100, d.percentage)}%` }}
                  />
                </div>
                <div className="flex flex-wrap gap-3 text-xs text-slate-600">
                  <span>Total: <b>{d.total}</b></span>
                  <span className="text-emerald-700">Present: <b>{d.present}</b></span>
                  <span className="text-amber-700">Half: <b>{d.half_day}</b></span>
                  <span className="text-red-700">Absent: <b>{d.absent}</b></span>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
          <h4 className="text-sm font-bold text-slate-900 mb-4">14-Day Attendance Trend</h4>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="present" name="Present" stackId="a" fill="#10b981" />
                <Bar dataKey="half_day" name="Half Day" stackId="a" fill="#f59e0b" />
                <Bar dataKey="absent" name="Absent" stackId="a" fill="#ef4444" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Staff Attendance & Recent Raw Punches */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className="xl:col-span-2 bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-200 flex flex-wrap items-center justify-between gap-3">
            <h4 className="text-sm font-bold text-slate-900">
              Teacher & Staff Attendance ({filteredRecords.length})
            </h4>
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search name, code, dept..."
                className="pl-9 pr-3 py-1.5 rounded-lg border border-slate-300 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500"
              />
            </div>
          </div>
          {/* Mobile Single-Viewport Cards */}
          <div className="md:hidden divide-y divide-slate-100 max-h-[420px] overflow-y-auto">
            {filteredRecords.map((rec) => (
              <div key={rec.id} className="p-3.5 space-y-1.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-sm font-semibold text-slate-900 truncate">{rec.employee_name}</div>
                    <div className="text-[11px] text-slate-500">#{rec.employee_code} · {rec.department_name}</div>
                  </div>
                  <StatusBadge code={rec.status_code} isLate={rec.is_late} />
                </div>
                <div className="flex items-center justify-between text-xs text-slate-700 time-text pt-0.5">
                  <span>In: <b>{formatClockTime(rec.actual_in)}</b></span>
                  <span>
                    Out:{" "}
                    {rec.checkout_source === "AUTO" ? (
                      <b className="text-blue-700">{formatClockTime(rec.actual_out)} · AUTO</b>
                    ) : rec.is_system_entry_out || rec.missed_out_punch ? (
                      <b className="text-amber-700">Missed OUT</b>
                    ) : (
                      <b>{formatClockTime(rec.actual_out)}</b>
                    )}
                  </span>
                  <span className="text-slate-500">{formatMinutes(rec.work_duration_minutes)}</span>
                </div>
              </div>
            ))}
            {filteredRecords.length === 0 && (
              <div className="p-6 text-center text-xs text-slate-400">
                No attendance records found for {data.selected_date}.
              </div>
            )}
          </div>

          <div className="hidden md:block overflow-x-auto max-h-[420px]">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-600 sticky top-0 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-2.5 font-semibold">Staff</th>
                  <th className="px-4 py-2.5 font-semibold">Department</th>
                  <th className="px-4 py-2.5 font-semibold">In Time</th>
                  <th className="px-4 py-2.5 font-semibold">Out Time</th>
                  <th className="px-4 py-2.5 font-semibold">Work Time</th>
                  <th className="px-4 py-2.5 font-semibold">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredRecords.map((rec) => (
                  <tr key={rec.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <div className="font-semibold text-slate-900">{rec.employee_name}</div>
                      <div className="text-[11px] text-slate-500 time-text">Code #{rec.employee_code}</div>
                    </td>
                    <td className="px-4 py-2.5 text-slate-600">{rec.department_name}</td>
                    <td className="px-4 py-2.5 font-medium text-slate-800 time-text whitespace-nowrap">
                      {formatClockTime(rec.actual_in)}
                    </td>
                    <td className="px-4 py-2.5 font-medium text-slate-800 time-text whitespace-nowrap">
                      {rec.is_system_entry_out ? (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-md bg-amber-50 text-amber-700 border border-amber-200 text-[11px] font-semibold">
                          Missed OUT
                        </span>
                      ) : (
                        formatClockTime(rec.actual_out)
                      )}
                    </td>
                    <td className="px-4 py-2.5 font-medium text-slate-700 time-text whitespace-nowrap">
                      {formatMinutes(rec.work_duration_minutes)}
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge code={rec.status_code} isLate={rec.is_late} />
                    </td>
                  </tr>
                ))}
                {filteredRecords.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-4 py-8 text-center text-slate-400">
                      No attendance records found for {data.selected_date}.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="p-4 border-b border-slate-200">
            <h4 className="text-sm font-bold text-slate-900">Recent Biometric Punches</h4>
          </div>
          <div className="divide-y divide-slate-100 max-h-[420px] overflow-y-auto">
            {recent_punches.map((p) => (
              <div key={p.id} className="px-4 py-3 flex items-center justify-between text-xs">
                <div>
                  <div className="font-semibold text-slate-900">
                    {p.employee_name || `Device User #${p.user_code}`}
                  </div>
                  <div className="text-slate-500">
                    Code {p.employee_code || p.user_code} · {p.device_name || "Principal Room"}
                  </div>
                </div>
                <div className="text-right time-text text-slate-700">
                  <div className="font-semibold text-slate-900">
                    {new Date(p.punch_time).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </div>
                  <div className="text-[11px] text-slate-400">
                    {new Date(p.punch_time).toLocaleDateString()}
                  </div>
                </div>
              </div>
            ))}
            {recent_punches.length === 0 && (
              <div className="p-6 text-center text-xs text-slate-400">
                No raw punch logs recorded yet.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
