import React, { useEffect, useState } from "react";
import { Cpu, Database, RefreshCw, Upload } from "lucide-react";
import { apiRequest } from "../api/client";

export default function DevicesPage({ userRole, onSyncCompleted }) {
  const [devicesData, setDevicesData] = useState(null);
  const [syncData, setSyncData] = useState(null);
  const [punches, setPunches] = useState([]);
  const [syncing, setSyncing] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [banner, setBanner] = useState("");

  const loadAll = () => {
    apiRequest("/devices/").then(setDevicesData).catch(() => {});
    apiRequest("/sync/status/").then(setSyncData).catch(() => {});
    apiRequest("/punches/").then(setPunches).catch(() => {});
  };

  useEffect(() => {
    loadAll();
  }, []);

  const triggerSync = async (fullHistory = false) => {
    setSyncing(true);
    setBanner("");
    try {
      const res = await apiRequest("/sync/trigger/", {
        method: "POST",
        body: JSON.stringify({ full_history: fullHistory }),
      });
      setBanner(
        `Sync #${res.id} [${res.status}]: fetched ${res.records_fetched}, created ${res.records_created}, updated ${res.records_updated}, raw punches +${res.raw_punches_imported}.`
      );
      loadAll();
      onSyncCompleted?.();
    } catch (err) {
      alert(err.message);
    } finally {
      setSyncing(false);
    }
  };

  const handleExcelUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setBanner("");
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await apiRequest("/sync/import-excel/", {
        method: "POST",
        body: formData,
      });
      setBanner(
        `Excel Import #${res.id} [${res.status}]: fetched ${res.records_fetched}, created ${res.records_created}, updated ${res.records_updated}.`
      );
      loadAll();
      onSyncCompleted?.();
    } catch (err) {
      alert(err.message);
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const st = syncData?.status || devicesData?.sync_status || {};
  const logs = syncData?.logs || [];
  const devices = devicesData?.devices || [];

  return (
    <div className="space-y-6">
      {banner && (
        <div className="bg-blue-50 border border-blue-200 rounded-xl p-3 text-xs font-semibold text-blue-800">
          {banner}
        </div>
      )}

      {/* Sync Status Overview */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs text-slate-500">Integration Mode</div>
          <div className="text-lg font-bold text-slate-900 mt-1">
            {st.connected ? "Connected · LIVE DB" : "Disconnected · IMPORT MODE"}
          </div>
          <div className="text-[11px] text-slate-500 mt-1 truncate" title={st.mdb_path}>
            {st.mdb_path}
          </div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs text-slate-500">Last Successful Sync</div>
          <div className="text-sm font-bold text-slate-900 mt-1">
            {st.last_successful_sync ? new Date(st.last_successful_sync).toLocaleString() : "Never"}
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            Now: every {st.active_sync_interval_minutes ?? st.sync_interval_minutes ?? 10}m (8–9 AM: {st.morning_sync_interval_minutes ?? 1}m · 2–3 PM: {st.afternoon_sync_interval_minutes ?? 2}m · Other: {st.sync_interval_minutes ?? 10}m)
          </div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm">
          <div className="text-xs text-slate-500">Total Records Imported</div>
          <div className="text-lg font-bold text-emerald-700 mt-1">
            {st.total_records_imported ?? 0} daily / {st.total_raw_punches ?? 0} punches
          </div>
          <div className="text-[11px] text-slate-500 mt-1">Failed sync runs: {st.failed_imports ?? 0}</div>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-col justify-between gap-2">
          {userRole === "ADMIN" ? (
            <>
              <div className="flex gap-2">
                <button
                  onClick={() => triggerSync(false)}
                  disabled={syncing}
                  className="flex-1 inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${syncing ? "animate-spin" : ""}`} /> Sync Now
                </button>
                <button
                  onClick={() => triggerSync(true)}
                  disabled={syncing}
                  className="px-3 py-2 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-semibold"
                >
                  Full Sync
                </button>
              </div>
              <label className="inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-900 text-white text-xs font-semibold cursor-pointer">
                <Upload className="w-3.5 h-3.5" />
                {uploading ? "Importing..." : "Import Excel (.xls/.xlsx)"}
                <input
                  type="file"
                  accept=".xls,.xlsx,.xlsm"
                  onChange={handleExcelUpload}
                  className="hidden"
                />
              </label>
            </>
          ) : (
            <div className="text-xs text-slate-500">Read-only viewer access</div>
          )}
        </div>
      </div>

      {/* Physical & Virtual Devices */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 flex items-center gap-2">
            <Cpu className="w-4 h-4 text-blue-600" />
            <h4 className="text-sm font-bold text-slate-900">Biometric Devices</h4>
          </div>
          <div className="divide-y divide-slate-100 text-xs">
            {devices
              .filter((d) => !d.is_virtual)
              .map((d) => (
                <div key={d.id} className="p-4 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-sm text-slate-900">{d.name}</span>
                    <span className="px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 font-semibold">
                      {d.connection_type} · {d.ip_address}
                    </span>
                  </div>
                  <div className="text-slate-600">
                    Serial: <span className="font-mono">{d.serial_number || "-"}</span> · Direction:{" "}
                    {d.device_direction || "-"}
                  </div>
                  <div className="text-slate-500">
                    Last Device Download:{" "}
                    {d.last_log_download_at ? new Date(d.last_log_download_at).toLocaleString() : "-"}
                  </div>
                </div>
              ))}
          </div>
        </div>

        {/* Sync History */}
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 flex items-center gap-2">
            <Database className="w-4 h-4 text-blue-600" />
            <h4 className="text-sm font-bold text-slate-900">Recent Synchronization Logs</h4>
          </div>
          <div className="max-h-72 overflow-y-auto divide-y divide-slate-100 text-xs">
            {logs.map((l) => (
              <div key={l.id} className="px-4 py-2.5 flex items-center justify-between gap-2">
                <div>
                  <div className="font-semibold text-slate-800">
                    {l.source} ({l.mode})
                  </div>
                  <div className="text-[11px] text-slate-500">
                    {new Date(l.started_at).toLocaleString()} · fetched {l.records_fetched}, +
                    {l.records_created} new, ~{l.records_updated} upd, +{l.raw_punches_imported} punches
                  </div>
                  {l.error_message && <div className="text-[11px] text-red-600">{l.error_message}</div>}
                </div>
                <span
                  className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                    l.status === "SUCCESS"
                      ? "bg-emerald-50 text-emerald-700"
                      : l.status === "FAILED"
                      ? "bg-red-50 text-red-700"
                      : "bg-amber-50 text-amber-700"
                  }`}
                >
                  {l.status}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Raw Punches */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200">
          <h4 className="text-sm font-bold text-slate-900">Raw Biometric Punch Logs (Latest 300)</h4>
        </div>
        <div className="overflow-x-auto max-h-96">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 sticky top-0">
              <tr>
                <th className="px-4 py-2.5">User Code</th>
                <th className="px-4 py-2.5">Staff Name</th>
                <th className="px-4 py-2.5">Department</th>
                <th className="px-4 py-2.5">Punch Timestamp</th>
                <th className="px-4 py-2.5">Device</th>
                <th className="px-4 py-2.5">Source Table</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {punches.map((p) => (
                <tr key={p.id}>
                  <td className="px-4 py-2 font-mono">{p.employee_code || p.user_code}</td>
                  <td className="px-4 py-2 font-medium">{p.employee_name || "-"}</td>
                  <td className="px-4 py-2 text-slate-500">{p.department_name || "-"}</td>
                  <td className="px-4 py-2 font-mono">{new Date(p.punch_time).toLocaleString()}</td>
                  <td className="px-4 py-2">{p.device_name || "-"}</td>
                  <td className="px-4 py-2 font-mono text-slate-400">{p.source_table}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
