import React, { useEffect, useState } from "react";
import {
  Activity,
  Cloud,
  Cpu,
  Database,
  Download,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Wifi,
} from "lucide-react";
import { apiRequest, downloadAuthorizedFile } from "../api/client";

function StatusPill({ ok, okLabel = "Connected", badLabel = "Offline" }) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold ${
        ok ? "bg-emerald-100 text-emerald-800" : "bg-red-100 text-red-800"
      }`}
    >
      {ok ? okLabel : badLabel}
    </span>
  );
}

function fmtTime(iso) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

export default function SyncMonitorPage({ userRole = "VIEWER", refreshKey = 0, onSyncCompleted }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyAction, setBusyAction] = useState("");
  const [actionResult, setActionResult] = useState("");
  const [reconcileStart, setReconcileStart] = useState("");
  const [reconcileEnd, setReconcileEnd] = useState("");
  const [storageInfo, setStorageInfo] = useState(null);

  const loadMonitor = () => {
    setLoading(true);
    setError("");
    apiRequest("/sync/monitor/")
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
    if (userRole === "ADMIN") {
      apiRequest("/sync/supabase-storage/").then(setStorageInfo).catch(() => {});
    }
  };

  useEffect(() => {
    loadMonitor();
  }, [refreshKey]);

  const runAction = async (key, endpoint, body = {}) => {
    setBusyAction(key);
    setActionResult("");
    try {
      const res = await apiRequest(endpoint, {
        method: "POST",
        body: JSON.stringify(body),
        timeoutMs: 30000,
      });
      setActionResult(`${key}: ${JSON.stringify(res).slice(0, 260)}`);
      loadMonitor();
      if (onSyncCompleted) onSyncCompleted();
    } catch (err) {
      setActionResult(`${key} failed: ${err.message}`);
    } finally {
      setBusyAction("");
    }
  };

  const downloadLogs = async () => {
    setBusyAction("logs");
    try {
      await downloadAuthorizedFile("/sync/diagnostic-logs/", "ies_diagnostic_logs.txt");
    } catch (err) {
      alert(err.message);
    } finally {
      setBusyAction("");
    }
  };

  if (loading && !data) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
        Loading synchronization telemetry...
      </div>
    );
  }

  const m = data?.metrics || {};
  const net = data?.network || {};

  const copyUrl = (val, label) => {
    if (!val) return;
    navigator.clipboard?.writeText(val).then(() => setActionResult(`Copied ${label}: ${val}`)).catch(() => {});
  };

  return (
    <div className="space-y-5">
      {error && (
        <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-xs text-red-700 font-medium">
          {error}
        </div>
      )}

      {actionResult && (
        <div className="p-3 rounded-xl bg-blue-50 border border-blue-200 text-xs text-blue-900 font-mono break-all">
          {actionResult}
        </div>
      )}

      {data?.environment === "LOCAL_CONNECTOR" && (net.lan_url || net.mdns_url) && (
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs font-bold text-slate-900 flex items-center gap-2">
              <Wifi className="w-4 h-4 text-blue-600" />
              Same-Network Auto-Run & School Wi-Fi Access
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <StatusPill ok={net.startup_enabled} okLabel="Auto-Start Enabled" badLabel="Auto-Start Off" />
              <StatusPill ok={net.firewall_open} okLabel="Firewall Port 8765 Open" badLabel="Firewall Port Pending" />
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 text-xs">
            {net.lan_url && (
              <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="text-[11px] font-semibold text-slate-500">Admin / Office URL</div>
                  <div className="font-mono font-bold text-slate-900 truncate">{net.lan_url}</div>
                </div>
                <button
                  type="button"
                  onClick={() => copyUrl(net.lan_url, "Office LAN URL")}
                  className="px-2 py-1 rounded bg-slate-800 text-white text-[11px] font-semibold shrink-0"
                >
                  Copy
                </button>
              </div>
            )}
            {net.teacher_lan_url && (
              <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="text-[11px] font-semibold text-slate-500">Class Teacher Mobile URL</div>
                  <div className="font-mono font-bold text-blue-700 truncate">{net.teacher_lan_url}</div>
                </div>
                <button
                  type="button"
                  onClick={() => copyUrl(net.teacher_lan_url, "Teacher Mobile URL")}
                  className="px-2 py-1 rounded bg-blue-600 text-white text-[11px] font-semibold shrink-0"
                >
                  Copy
                </button>
              </div>
            )}
            {net.mdns_url && (
              <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="text-[11px] font-semibold text-slate-500">Hostname URL (if IP changes)</div>
                  <div className="font-mono font-bold text-slate-900 truncate">{net.mdns_url}</div>
                </div>
                <button
                  type="button"
                  onClick={() => copyUrl(net.mdns_url, "Hostname URL")}
                  className="px-2 py-1 rounded bg-slate-800 text-white text-[11px] font-semibold shrink-0"
                >
                  Copy
                </button>
              </div>
            )}
          </div>
          {!net.firewall_open && (
            <div className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-1.5">
              To allow phones/PCs on the same Wi-Fi without Windows Firewall blocking port 8765, run{" "}
              <code className="font-mono font-semibold">install_windows_service.bat</code> once and approve the Windows Admin prompt.
            </div>
          )}
        </div>
      )}

      {/* Health Status Cards (Metrics 1-5) */}
      {storageInfo && (
        <div className="bg-white rounded-sm border border-slate-200 p-3 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div>
            <div className="font-bold text-slate-900">
              Supabase Storage Guard (500 MB Cloud Limit · Full 41-Col CSV Kept on Local Wi-Fi)
            </div>
            <div className="text-slate-600 mt-0.5">
              {storageInfo.configured
                ? `Used: ${storageInfo.used_mb} MB / ${storageInfo.limit_mb} MB (${storageInfo.percent_used}%)`
                : storageInfo.message}
            </div>
          </div>
          <button
            type="button"
            disabled={Boolean(busyAction)}
            onClick={() => runAction("Lightweight Student Sync", "/sync/students-cloud/")}
            className="px-3 py-1.5 bg-slate-900 text-white font-semibold rounded-sm"
          >
            Sync Lightweight Students (Name + Reg No + Class)
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-2">
          <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
            <span>Biometric Device</span>
            <Cpu className="w-4 h-4 text-blue-600" />
          </div>
          <StatusPill ok={m.device_online} okLabel="Online" badLabel="Offline" />
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-2">
          <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
            <span>Python Service</span>
            <Activity className="w-4 h-4 text-indigo-600" />
          </div>
          <StatusPill
            ok={m.worker_running}
            okLabel={`Running (PID ${m.worker_pid || "—"})`}
            badLabel={m.worker_status || "Stopped"}
          />
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-2">
          <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
            <span>Local Database</span>
            <Database className="w-4 h-4 text-emerald-600" />
          </div>
          <StatusPill ok={m.local_db_connected} okLabel="Connected" badLabel="Disconnected" />
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-2">
          <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
            <span>Internet</span>
            <Wifi className="w-4 h-4 text-cyan-600" />
          </div>
          <StatusPill ok={m.internet_connected} okLabel="Connected" badLabel="Disconnected" />
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-2">
          <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
            <span>Supabase Cloud</span>
            <Cloud className="w-4 h-4 text-purple-600" />
          </div>
          <StatusPill ok={m.supabase_connected} okLabel="Connected" badLabel="Disconnected" />
        </div>
      </div>

      {/* Queue & Sync Metrics (Metrics 6-14) */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-semibold text-slate-500 uppercase">Total Raw Punches</div>
          <div className="text-xl font-bold text-slate-900 mt-1">{m.total_raw_records ?? 0}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-semibold text-slate-500 uppercase">Cloud Synced</div>
          <div className="text-xl font-bold text-emerald-700 mt-1">{m.synced_records ?? 0}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-semibold text-slate-500 uppercase">Pending Queue</div>
          <div className="text-xl font-bold text-amber-700 mt-1">{m.pending_records ?? 0}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-semibold text-slate-500 uppercase">Failed Queue</div>
          <div className="text-xl font-bold text-red-700 mt-1">{m.failed_records ?? 0}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="text-[11px] font-semibold text-slate-500 uppercase">Unmapped Logs</div>
          <div className="text-xl font-bold text-orange-700 mt-1">{m.unmapped_records ?? 0}</div>
        </div>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
        <div>
          <div className="text-slate-500 font-semibold">Last Biometric Fetch</div>
          <div className="font-mono text-slate-900 mt-0.5">{fmtTime(m.last_biometric_fetch)}</div>
        </div>
        <div>
          <div className="text-slate-500 font-semibold">Last Cloud Sync</div>
          <div className="font-mono text-slate-900 mt-0.5">{fmtTime(m.last_cloud_sync)}</div>
        </div>
        <div>
          <div className="text-slate-500 font-semibold">Last Service Heartbeat</div>
          <div className="font-mono text-slate-900 mt-0.5">{fmtTime(m.last_service_heartbeat)}</div>
        </div>
        <div>
          <div className="text-slate-500 font-semibold">Next Sync Attempt</div>
          <div className="font-mono text-slate-900 mt-0.5">{fmtTime(m.next_sync_attempt)}</div>
        </div>
      </div>

      {/* Diagnostic & Sync Controls (9 Actions) */}
      {userRole === "ADMIN" && (
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
          <h4 className="text-sm font-bold text-slate-900">Diagnostics & Synchronization Actions</h4>
          <div className="flex flex-wrap gap-2">
            <button
              disabled={Boolean(busyAction)}
              onClick={() => runAction("Test Device", "/sync/test-device/")}
              className="px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-semibold"
            >
              Test Device Connection
            </button>
            <button
              disabled={Boolean(busyAction)}
              onClick={() => runAction("Test Local DB", "/sync/test-db/")}
              className="px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-semibold"
            >
              Test Database Connection
            </button>
            <button
              disabled={Boolean(busyAction)}
              onClick={() => runAction("Test Supabase", "/sync/test-supabase/")}
              className="px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-semibold"
            >
              Test Supabase Connection
            </button>
            <button
              disabled={Boolean(busyAction)}
              onClick={() => runAction("Fetch Now", "/sync/fetch-now/")}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${busyAction === "Fetch Now" ? "animate-spin" : ""}`} />
              Fetch Attendance Now
            </button>
            <button
              disabled={Boolean(busyAction)}
              onClick={() => runAction("Sync Cloud Now", "/sync/cloud-now/")}
              className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
            >
              Synchronize Now
            </button>
            <button
              disabled={Boolean(busyAction)}
              onClick={() => runAction("Retry Failed", "/sync/retry-failed/")}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold"
            >
              <RotateCcw className="w-3.5 h-3.5" /> Retry Failed Records
            </button>
            <button
              disabled={Boolean(busyAction)}
              onClick={() => runAction("Restart Worker", "/sync/restart-worker/")}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-red-300 text-red-700 hover:bg-red-50 text-xs font-semibold"
            >
              <ShieldAlert className="w-3.5 h-3.5" /> Restart Connector
            </button>
            <button
              disabled={Boolean(busyAction)}
              onClick={downloadLogs}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-900 text-white text-xs font-semibold"
            >
              <Download className="w-3.5 h-3.5" /> Download Diagnostic Logs
            </button>
          </div>

          <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center gap-2 text-xs">
            <span className="font-semibold text-slate-600">Reconcile Date Range:</span>
            <input
              type="date"
              value={reconcileStart}
              onChange={(e) => setReconcileStart(e.target.value)}
              className="px-2.5 py-1 rounded border border-slate-300"
            />
            <span>to</span>
            <input
              type="date"
              value={reconcileEnd}
              onChange={(e) => setReconcileEnd(e.target.value)}
              className="px-2.5 py-1 rounded border border-slate-300"
            />
            <button
              disabled={Boolean(busyAction)}
              onClick={() =>
                runAction("Reconcile Range", "/sync/reconcile/", {
                  start_date: reconcileStart || null,
                  end_date: reconcileEnd || null,
                })
              }
              className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-semibold"
            >
              Reconcile Date Range
            </button>
          </div>
        </div>
      )}

      {/* Ignored Duplicate Punches Log */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
        <h4 className="text-sm font-bold text-slate-900 mb-3">
          Recent Ignored Duplicate Punches ({data?.recent_ignored_punches?.length || 0})
        </h4>
        <div className="overflow-x-auto max-h-60">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
              <tr>
                <th className="px-3 py-2">Code</th>
                <th className="px-3 py-2">Teacher</th>
                <th className="px-3 py-2">Date</th>
                <th className="px-3 py-2">Punch Time</th>
                <th className="px-3 py-2">Gap (m)</th>
                <th className="px-3 py-2">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(data?.recent_ignored_punches || []).map((ip) => (
                <tr key={ip.id}>
                  <td className="px-3 py-1.5 font-mono">{ip.user_code}</td>
                  <td className="px-3 py-1.5">{ip.employee_name || "Unmapped"}</td>
                  <td className="px-3 py-1.5 font-mono">{ip.attendance_date}</td>
                  <td className="px-3 py-1.5 font-mono">{fmtTime(ip.punch_time)}</td>
                  <td className="px-3 py-1.5">{ip.gap_minutes}m</td>
                  <td className="px-3 py-1.5 text-slate-600">{ip.reason}</td>
                </tr>
              ))}
              {(!data?.recent_ignored_punches || data.recent_ignored_punches.length === 0) && (
                <tr>
                  <td colSpan={6} className="px-3 py-6 text-center text-slate-400">
                    No duplicate punches ignored recently.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
