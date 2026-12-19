import React, { useEffect, useState } from "react";
import { Calendar, CheckCircle2, MessageSquare, Pencil, Phone, Plus, QrCode, RefreshCw, Send, Trash2, Unplug, Users } from "lucide-react";
import { apiRequest } from "../api/client";

const WEEK_DAYS = ["Friday", "Saturday", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"];

export default function WhatsAppPage({ selectedDate, userRole }) {
  const [cfg, setCfg] = useState(null);
  const [bridge, setBridge] = useState(null);
  const [bridgeBusy, setBridgeBusy] = useState(false);
  const [previewMode, setPreviewMode] = useState("weekly"); // "daily" | "weekly"
  const [dailyPreview, setDailyPreview] = useState("");
  const [weeklyPreview, setWeeklyPreview] = useState("");
  const [weeklyCardImage, setWeeklyCardImage] = useState("");
  const [previewEmpId, setPreviewEmpId] = useState("");
  const todayIso = new Date().toLocaleDateString("en-CA");
  const [previewDate, setPreviewDate] = useState(selectedDate || todayIso);
  const [logs, setLogs] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [tokenInput, setTokenInput] = useState("");
  const [newName, setNewName] = useState("");
  const [newRole, setNewRole] = useState("Principal");
  const [newPhone, setNewPhone] = useState("");
  const [testPhone, setTestPhone] = useState("");
  const [includeTeachersWeekly, setIncludeTeachersWeekly] = useState(false);
  const [saving, setSaving] = useState(false);
  const [sending, setSending] = useState(false);
  const [msgBanner, setMsgBanner] = useState("");
  const [editingEmpId, setEditingEmpId] = useState(null);
  const [empPhoneDraft, setEmpPhoneDraft] = useState("");
  const [savingEmpPhone, setSavingEmpPhone] = useState(false);

  const saveEmployeePhone = async (emp) => {
    setSavingEmpPhone(true);
    try {
      const updated = await apiRequest(`/employees/${emp.id}/`, {
        method: "PATCH",
        body: JSON.stringify({ phone_number: empPhoneDraft.trim() }),
      });
      setEmployees((prev) => prev.map((x) => (x.id === emp.id ? { ...x, phone_number: updated.phone_number } : x)));
      setEditingEmpId(null);
      setMsgBanner(`Saved WhatsApp number for ${emp.full_name}.`);
    } catch (err) {
      alert(err.message);
    } finally {
      setSavingEmpPhone(false);
    }
  };

  const loadBridge = () => {
    apiRequest("/whatsapp/bridge/status/")
      .then(setBridge)
      .catch(() => {});
  };

  const loadAll = () => {
    apiRequest("/whatsapp/config/")
      .then((c) => {
        setCfg(c);
        setIncludeTeachersWeekly(Boolean(c.weekly_send_to_teachers));
      })
      .catch(() => {});
    apiRequest(`/whatsapp/preview/?date=${previewDate}`)
      .then((res) => setDailyPreview(res.message))
      .catch(() => {});
    apiRequest(`/whatsapp/weekly-preview/?date=${previewDate}`)
      .then((res) => setWeeklyPreview(res.message))
      .catch(() => {});
    const cardQuery = `date=${previewDate}${previewEmpId ? `&employee_id=${previewEmpId}` : ""}`;
    apiRequest(`/whatsapp/weekly-card-preview/?${cardQuery}`)
      .then((res) => {
        setWeeklyCardImage(res.imageBase64 || "");
        if (!previewEmpId && res.employee?.id) {
          setPreviewEmpId(String(res.employee.id));
        }
      })
      .catch(() => setWeeklyCardImage(""));
    apiRequest("/whatsapp/logs/").then(setLogs).catch(() => {});
    apiRequest("/employees/").then((d) => setEmployees(d.results || d)).catch(() => {});
    loadBridge();
  };

  useEffect(() => {
    loadAll();
  }, [previewDate]);

  useEffect(() => {
    if (!previewEmpId) return;
    apiRequest(`/whatsapp/weekly-card-preview/?date=${previewDate}&employee_id=${previewEmpId}`)
      .then((res) => setWeeklyCardImage(res.imageBase64 || ""))
      .catch(() => {});
  }, [previewEmpId]);

  useEffect(() => {
    if (!bridge || bridge.status === "CONNECTED" || bridge.status === "LOCAL_ONLY") {
      return undefined;
    }
    if (bridge.status === "QR_READY" || bridge.status === "CONNECTING") {
      const id = setInterval(loadBridge, 3000);
      return () => clearInterval(id);
    }
    return undefined;
  }, [bridge?.status]);

  if (!cfg) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
        Loading WhatsApp configuration...
      </div>
    );
  }

  const recipients = cfg.recipients_json || [];
  const teachersWithPhone = employees.filter((e) => (e.phone_number || "").trim() !== "");

  const saveConfig = async (e) => {
    e.preventDefault();
    setSaving(true);
    setMsgBanner("");
    try {
      const payload = {
        enabled: cfg.enabled,
        provider: cfg.provider || "QR_BRIDGE",
        bridge_url: cfg.bridge_url || "http://127.0.0.1:8787",
        api_version: cfg.api_version,
        phone_number_id: cfg.phone_number_id,
        daily_report_time: cfg.daily_report_time,
        daily_send_to_teachers: Boolean(cfg.daily_send_to_teachers),
        daily_teacher_time: cfg.daily_teacher_time || "14:30",
        absent_alert_to_teachers: Boolean(cfg.absent_alert_to_teachers),
        late_alert_to_teachers: Boolean(cfg.late_alert_to_teachers),
        weekly_enabled: Boolean(cfg.weekly_enabled),
        weekly_report_day: cfg.weekly_report_day || "Friday",
        weekly_report_time: cfg.weekly_report_time || "15:00",
        weekly_send_to_teachers: Boolean(cfg.weekly_send_to_teachers),
        weekly_attach_pdf: Boolean(cfg.weekly_attach_pdf),
        use_template: cfg.use_template,
        template_name: cfg.template_name,
        template_language: cfg.template_language,
        message_template: cfg.message_template,
        recipients_json: recipients,
      };
      if (tokenInput.trim()) {
        payload.access_token_input = tokenInput.trim();
      }
      const updated = await apiRequest("/whatsapp/config/", {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      setCfg(updated);
      setIncludeTeachersWeekly(Boolean(updated.weekly_send_to_teachers));
      setTokenInput("");
      setMsgBanner("WhatsApp & Weekend Weekly Report settings saved.");
      loadAll();
    } catch (err) {
      alert(err.message);
    } finally {
      setSaving(false);
    }
  };

  const connectBridge = async (forceFresh = false) => {
    setBridgeBusy(true);
    try {
      const res = await apiRequest("/whatsapp/bridge/connect/", {
        method: "POST",
        body: JSON.stringify({ force_fresh: forceFresh }),
      });
      setBridge(res);
    } catch (err) {
      alert(err.message);
    } finally {
      setBridgeBusy(false);
    }
  };

  const disconnectBridge = async () => {
    setBridgeBusy(true);
    try {
      const res = await apiRequest("/whatsapp/bridge/disconnect/", {
        method: "POST",
        body: JSON.stringify({}),
      });
      setBridge(res);
    } catch (err) {
      alert(err.message);
    } finally {
      setBridgeBusy(false);
    }
  };

  const addRecipient = () => {
    if (!newPhone.trim()) return;
    const next = [
      ...recipients,
      { name: newName.trim() || "Administrator", role: newRole, phone: newPhone.trim(), active: true },
    ];
    setCfg({ ...cfg, recipients_json: next });
    setNewName("");
    setNewPhone("");
  };

  const removeRecipient = (idx) => {
    setCfg({ ...cfg, recipients_json: recipients.filter((_, i) => i !== idx) });
  };

  const sendTest = async () => {
    setSending(true);
    try {
      const log = await apiRequest("/whatsapp/send-test/", {
        method: "POST",
        body: JSON.stringify({ phone: testPhone, date: previewDate, mode: previewMode }),
      });
      setMsgBanner(`Test message status: ${log.status} ${log.error_message || ""}`);
      loadAll();
    } catch (err) {
      alert(err.message);
    } finally {
      setSending(false);
    }
  };

  const sendDailyNow = async () => {
    setSending(true);
    try {
      const res = await apiRequest("/whatsapp/send-daily/", {
        method: "POST",
        body: JSON.stringify({ date: previewDate }),
      });
      const sentCount = res.filter((r) => r.status === "SENT").length;
      setMsgBanner(`Daily report processed: ${sentCount}/${res.length} sent.`);
      loadAll();
    } catch (err) {
      alert(err.message);
    } finally {
      setSending(false);
    }
  };

  const sendWeeklyNow = async () => {
    setSending(true);
    try {
      const res = await apiRequest("/whatsapp/send-weekly/", {
        method: "POST",
        body: JSON.stringify({ date: previewDate, include_teachers: includeTeachersWeekly }),
      });
      const sentCount = res.filter((r) => r.status === "SENT").length;
      setMsgBanner(`Weekend weekly report processed: ${sentCount}/${res.length} sent.`);
      loadAll();
    } catch (err) {
      alert(err.message);
    } finally {
      setSending(false);
    }
  };

  const sendTeacherAction = async (endpoint, label) => {
    setSending(true);
    try {
      const res = await apiRequest(endpoint, {
        method: "POST",
        body: JSON.stringify({ date: previewDate }),
      });
      const sentCount = res.filter((r) => r.status === "SENT").length;
      setMsgBanner(`${label}: ${sentCount}/${res.length} sent.`);
      loadAll();
    } catch (err) {
      alert(err.message);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Status + QR Bridge Connect Card */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <QrCode className="w-4 h-4 text-emerald-600" /> WhatsApp QR Bridge Connection
            </h4>
            <p className="text-xs text-slate-500 mt-0.5">
              Link WhatsApp once by scanning the QR code on the school PC — send daily & weekend weekly reports with PDF directly without Meta API charges.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border ${
                bridge?.connected
                  ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                  : bridge?.status === "QR_READY"
                  ? "bg-amber-50 text-amber-800 border-amber-200"
                  : "bg-slate-100 text-slate-700 border-slate-200"
              }`}
            >
              {bridge?.connected ? (
                <>
                  <CheckCircle2 className="w-3.5 h-3.5" /> Connected {bridge.phone ? `(+${bridge.phone})` : ""}
                </>
              ) : (
                bridge?.status || "CHECKING"
              )}
            </span>
            <button
              type="button"
              onClick={loadBridge}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 text-xs font-semibold"
            >
              <RefreshCw className="w-3.5 h-3.5" /> Refresh
            </button>
            {userRole === "ADMIN" && !bridge?.connected && bridge?.status !== "LOCAL_ONLY" && (
              <button
                type="button"
                disabled={bridgeBusy}
                onClick={() => connectBridge(false)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60 text-white text-xs font-semibold"
              >
                <QrCode className="w-3.5 h-3.5" /> {bridgeBusy ? "Starting..." : "Connect / Show QR"}
              </button>
            )}
            {userRole === "ADMIN" && bridge?.status !== "LOCAL_ONLY" && (
              <>
                <button
                  type="button"
                  disabled={bridgeBusy}
                  onClick={() => connectBridge(true)}
                  className="px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-semibold"
                >
                  New QR
                </button>
                {bridge?.connected && (
                  <button
                    type="button"
                    disabled={bridgeBusy}
                    onClick={disconnectBridge}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-red-600 hover:bg-red-700 text-white text-xs font-semibold"
                  >
                    <Unplug className="w-3.5 h-3.5" /> Disconnect
                  </button>
                )}
              </>
            )}
          </div>
        </div>

        {bridge?.qrDataUrl && !bridge?.connected && (
          <div className="mt-4 p-4 rounded-xl bg-slate-50 border border-slate-200 flex flex-col sm:flex-row items-center gap-5">
            <img
              src={bridge.qrDataUrl}
              alt="Scan WhatsApp QR Code"
              className="w-52 h-52 rounded-lg border border-slate-300 bg-white p-2 shrink-0"
            />
            <div className="text-xs text-slate-700 space-y-1.5">
              <div className="text-sm font-bold text-slate-900">Scan with WhatsApp on your phone:</div>
              <p>1. Open <b>WhatsApp</b> on your phone → <b>Linked Devices</b>.</p>
              <p>2. Tap <b>Link a Device</b> and scan this QR code.</p>
              <p>3. This status refreshes automatically every 3 seconds once connected.</p>
            </div>
          </div>
        )}

        {bridge?.lastError && !bridge?.connected && (
          <div className="mt-3 text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
            {bridge.lastError}
          </div>
        )}
      </div>

      {msgBanner && (
        <div className="bg-blue-50 border border-blue-200 rounded-xl p-3 text-xs font-semibold text-blue-800">
          {msgBanner}
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <form onSubmit={saveConfig} className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <MessageSquare className="w-4 h-4 text-blue-600" /> Delivery Mode & Schedule
            </h4>
            <label className="inline-flex items-center gap-2 text-xs font-semibold">
              <input
                type="checkbox"
                checked={cfg.enabled}
                onChange={(e) => setCfg({ ...cfg, enabled: e.target.checked })}
                disabled={userRole !== "ADMIN"}
              />
              Enable Automated Sending
            </label>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Sending Provider</label>
              <select
                value={cfg.provider || "QR_BRIDGE"}
                onChange={(e) => setCfg({ ...cfg, provider: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs"
              >
                <option value="QR_BRIDGE">WhatsApp QR Bridge (Local Scan)</option>
                <option value="CLOUD_API">Official Meta Cloud API</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Daily Schedule (24h)</label>
              <input
                type="time"
                value={cfg.daily_report_time}
                onChange={(e) => setCfg({ ...cfg, daily_report_time: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs"
              />
            </div>
          </div>

          {/* Weekend Weekly Report Schedule */}
          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-bold text-slate-900 flex items-center gap-1.5">
                <Calendar className="w-3.5 h-3.5 text-blue-600" /> Weekend Weekly Report Schedule
              </span>
              <label className="inline-flex items-center gap-1.5 text-xs font-semibold">
                <input
                  type="checkbox"
                  checked={Boolean(cfg.weekly_enabled)}
                  onChange={(e) => setCfg({ ...cfg, weekly_enabled: e.target.checked })}
                />
                Enable Weekly Auto-Send
              </label>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Weekend Day</label>
                <select
                  value={cfg.weekly_report_day || "Friday"}
                  onChange={(e) => setCfg({ ...cfg, weekly_report_day: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs bg-white"
                >
                  {WEEK_DAYS.map((d) => (
                    <option key={d} value={d}>{d}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Weekend Send Time (24h)</label>
                <input
                  type="time"
                  value={cfg.weekly_report_time || "15:00"}
                  onChange={(e) => setCfg({ ...cfg, weekly_report_time: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs bg-white"
                />
              </div>
            </div>
            <div className="flex flex-wrap gap-4 text-xs">
              <label className="inline-flex items-center gap-1.5 font-medium">
                <input
                  type="checkbox"
                  checked={Boolean(cfg.weekly_attach_pdf)}
                  onChange={(e) => setCfg({ ...cfg, weekly_attach_pdf: e.target.checked })}
                />
                Attach Weekly PDF (QR Bridge)
              </label>
              <label className="inline-flex items-center gap-1.5 font-medium">
                <input
                  type="checkbox"
                  checked={Boolean(cfg.weekly_send_to_teachers)}
                  onChange={(e) => setCfg({ ...cfg, weekly_send_to_teachers: e.target.checked })}
                />
                Send Full Weekly Report (+ PDF) to Each Teacher ({teachersWithPhone.length})
              </label>
            </div>
          </div>

          {/* Individual Teacher Daily, Absent & Late Alerts */}
          <div className="p-3.5 rounded-xl bg-emerald-50/60 border border-emerald-200 space-y-2.5 text-xs">
            <div className="font-bold text-slate-900 flex items-center gap-1.5">
              <Users className="w-3.5 h-3.5 text-emerald-700" /> Each Teacher Personal Reports & Alerts
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 items-center">
              <label className="inline-flex items-center gap-2 font-medium">
                <input
                  type="checkbox"
                  checked={Boolean(cfg.daily_send_to_teachers)}
                  onChange={(e) => setCfg({ ...cfg, daily_send_to_teachers: e.target.checked })}
                />
                Send Daily Report to Each Teacher
              </label>
              <div className="flex items-center gap-2">
                <span className="text-slate-600 font-semibold">Teacher Daily Time:</span>
                <input
                  type="time"
                  value={cfg.daily_teacher_time || "14:30"}
                  onChange={(e) => setCfg({ ...cfg, daily_teacher_time: e.target.value })}
                  className="px-2.5 py-1 rounded border border-slate-300 bg-white"
                />
              </div>
              <label className="inline-flex items-center gap-2 font-medium">
                <input
                  type="checkbox"
                  checked={Boolean(cfg.absent_alert_to_teachers)}
                  onChange={(e) => setCfg({ ...cfg, absent_alert_to_teachers: e.target.checked })}
                />
                Send Absent Alert to Absent Teachers
              </label>
              <label className="inline-flex items-center gap-2 font-medium">
                <input
                  type="checkbox"
                  checked={Boolean(cfg.late_alert_to_teachers)}
                  onChange={(e) => setCfg({ ...cfg, late_alert_to_teachers: e.target.checked })}
                />
                Send Late Alert (&gt;08:30) to Late Teachers
              </label>
            </div>
          </div>

          {cfg.provider === "CLOUD_API" ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Phone Number ID</label>
                <input
                  type="text"
                  value={cfg.phone_number_id}
                  onChange={(e) => setCfg({ ...cfg, phone_number_id: e.target.value })}
                  placeholder="Meta Cloud Phone Number ID"
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  Access Token ({cfg.has_access_token ? "Configured ✓" : "Not Set"})
                </label>
                <input
                  type="password"
                  value={tokenInput}
                  onChange={(e) => setTokenInput(e.target.value)}
                  placeholder={cfg.has_access_token ? "•••••••• (leave blank to keep)" : "Paste Meta token"}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs"
                />
              </div>
              <div className="sm:col-span-2 flex flex-wrap items-center gap-4">
                <label className="inline-flex items-center gap-2 text-xs font-medium">
                  <input
                    type="checkbox"
                    checked={cfg.use_template}
                    onChange={(e) => setCfg({ ...cfg, use_template: e.target.checked })}
                  />
                  Use Approved Template
                </label>
                {cfg.use_template && (
                  <input
                    type="text"
                    value={cfg.template_name}
                    onChange={(e) => setCfg({ ...cfg, template_name: e.target.value })}
                    placeholder="Template name"
                    className="px-3 py-1.5 rounded-lg border border-slate-300 text-xs"
                  />
                )}
              </div>
            </div>
          ) : (
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Local Bridge URL</label>
              <input
                type="text"
                value={cfg.bridge_url || "http://127.0.0.1:8787"}
                onChange={(e) => setCfg({ ...cfg, bridge_url: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs font-mono"
              />
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Daily Message Template</label>
            <textarea
              rows={6}
              value={cfg.message_template}
              onChange={(e) => setCfg({ ...cfg, message_template: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 font-mono text-xs"
            />
          </div>

          {/* Recipients */}
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="block text-xs font-semibold text-slate-600">
                Authorized Recipients (Principal / Administrators)
              </label>
              {teachersWithPhone.length > 0 && (
                <select
                  defaultValue=""
                  onChange={(e) => {
                    const emp = teachersWithPhone.find((x) => String(x.id) === e.target.value);
                    if (emp) {
                      const exists = recipients.some((r) => String(r.phone || "").trim() === String(emp.phone_number).trim());
                      if (!exists) {
                        setCfg({
                          ...cfg,
                          recipients_json: [
                            ...recipients,
                            { name: emp.full_name, role: "Teacher", phone: emp.phone_number, active: true },
                          ],
                        });
                      }
                    }
                    e.target.value = "";
                  }}
                  className="px-2 py-1 rounded border border-slate-300 text-[11px]"
                >
                  <option value="">+ Add Teacher to Recipients ({teachersWithPhone.length})</option>
                  {teachersWithPhone.map((emp) => (
                    <option key={emp.id} value={emp.id}>
                      {emp.full_name} ({emp.phone_number})
                    </option>
                  ))}
                </select>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              <input
                type="text"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Name (e.g. Principal)"
                className="px-2.5 py-1.5 rounded border border-slate-300 text-xs flex-1"
              />
              <input
                type="text"
                value={newPhone}
                onChange={(e) => setNewPhone(e.target.value)}
                placeholder="9496XXXXXX"
                className="px-2.5 py-1.5 rounded border border-slate-300 text-xs w-36"
              />
              <button
                type="button"
                onClick={addRecipient}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded bg-slate-800 text-white text-xs font-semibold"
              >
                <Plus className="w-3.5 h-3.5" /> Add
              </button>
            </div>

            <div className="divide-y divide-slate-100 border border-slate-200 rounded-lg">
              {recipients.map((rec, idx) => (
                <div key={idx} className="px-3 py-2 flex items-center justify-between text-xs">
                  <div>
                    <b>{rec.name}</b> ({rec.role}) — <span className="font-mono">{rec.phone}</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => removeRecipient(idx)}
                    className="text-red-600 hover:text-red-800"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
              {recipients.length === 0 && (
                <div className="px-3 py-3 text-xs text-slate-400">No recipients added yet.</div>
              )}
            </div>
          </div>

          {userRole === "ADMIN" && (
            <button
              type="submit"
              disabled={saving}
              className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold"
            >
              {saving ? "Saving..." : "Save WhatsApp Configuration"}
            </button>
          )}
        </form>

        {/* Preview + Manual Send */}
        <div className="space-y-6">
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 bg-slate-100 p-1 rounded-lg text-xs font-semibold">
                <button
                  type="button"
                  onClick={() => setPreviewMode("weekly")}
                  className={`px-3 py-1 rounded-md ${
                    previewMode === "weekly" ? "bg-white text-blue-700 shadow-sm" : "text-slate-600"
                  }`}
                >
                  Weekend Weekly Report
                </button>
                <button
                  type="button"
                  onClick={() => setPreviewMode("daily")}
                  className={`px-3 py-1 rounded-md ${
                    previewMode === "daily" ? "bg-white text-blue-700 shadow-sm" : "text-slate-600"
                  }`}
                >
                  Daily Report
                </button>
              </div>
              <input
                type="date"
                value={previewDate}
                onChange={(e) => setPreviewDate(e.target.value)}
                className="px-2.5 py-1 rounded border border-slate-300 text-xs"
              />
            </div>

            {previewMode === "weekly" && (
              <div className="space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] font-bold uppercase tracking-wide text-slate-600">
                    Teacher WhatsApp Image Card Preview
                  </span>
                  <div className="flex items-center gap-2">
                    <select
                      value={previewEmpId}
                      onChange={(e) => setPreviewEmpId(e.target.value)}
                      className="px-2.5 py-1 rounded border border-slate-300 text-xs bg-white max-w-[200px]"
                    >
                      {employees.map((emp) => (
                        <option key={emp.id} value={emp.id}>
                          {emp.full_name}
                        </option>
                      ))}
                    </select>
                    {weeklyCardImage && (
                      <a
                        href={`data:image/png;base64,${weeklyCardImage}`}
                        download={`ies_weekly_report_${previewDate}.png`}
                        className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-900 text-white text-[11px] font-semibold"
                      >
                        Download PNG
                      </a>
                    )}
                  </div>
                </div>
                {weeklyCardImage && (
                  <div className="rounded-xl bg-slate-950 p-3 flex justify-center border border-slate-800">
                    <img
                      src={`data:image/png;base64,${weeklyCardImage}`}
                      alt="IES Weekly Attendance Report Card"
                      className="max-h-[420px] w-auto rounded-lg shadow-lg"
                    />
                  </div>
                )}
              </div>
            )}

            <pre className="p-4 rounded-lg bg-slate-900 text-emerald-300 font-mono text-xs whitespace-pre-wrap leading-relaxed max-h-80 overflow-y-auto">
              {previewMode === "weekly" ? weeklyPreview : dailyPreview}
            </pre>

            {userRole === "ADMIN" && (
              <div className="space-y-2.5 pt-2">
                <label className="inline-flex items-center gap-2 text-xs text-slate-700 font-medium">
                  <input
                    type="checkbox"
                    checked={includeTeachersWeekly}
                    onChange={(e) => setIncludeTeachersWeekly(e.target.checked)}
                  />
                  <Users className="w-3.5 h-3.5 text-slate-500" />
                  Include individual teacher weekly reports ({teachersWithPhone.length} teachers with phone numbers)
                </label>

                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="text"
                    value={testPhone}
                    onChange={(e) => setTestPhone(e.target.value)}
                    placeholder="Test mobile (e.g. 9496XXXXXX)"
                    className="px-3 py-1.5 rounded-lg border border-slate-300 text-xs"
                  />
                  <button
                    type="button"
                    disabled={sending}
                    onClick={sendTest}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-900 disabled:opacity-60 text-white text-xs font-semibold"
                  >
                    <Send className="w-3.5 h-3.5" /> Send Test
                  </button>
                  <button
                    type="button"
                    disabled={sending}
                    onClick={sendDailyNow}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60 text-white text-xs font-semibold"
                  >
                    <Send className="w-3.5 h-3.5" /> Send Daily
                  </button>
                  <button
                    type="button"
                    disabled={sending}
                    onClick={sendWeeklyNow}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-xs font-semibold"
                  >
                    <Send className="w-3.5 h-3.5" /> Send Weekly Report
                  </button>
                  <button
                    type="button"
                    disabled={sending}
                    onClick={() => sendTeacherAction("/whatsapp/send-teacher-daily/", "Teacher Daily Reports")}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-60 text-white text-xs font-semibold"
                  >
                    <Send className="w-3.5 h-3.5" /> Send Teacher Daily
                  </button>
                  <button
                    type="button"
                    disabled={sending}
                    onClick={() => sendTeacherAction("/whatsapp/send-absent-alerts/", "Absent Teacher Alerts")}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 disabled:opacity-60 text-white text-xs font-semibold"
                  >
                    <Send className="w-3.5 h-3.5" /> Send Absent Alerts
                  </button>
                  <button
                    type="button"
                    disabled={sending}
                    onClick={() => sendTeacherAction("/whatsapp/send-late-alerts/", "Late Teacher Alerts")}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 disabled:opacity-60 text-white text-xs font-semibold"
                  >
                    <Send className="w-3.5 h-3.5" /> Send Late Alerts
                  </button>
                </div>
              </div>
            )}
          </div>

          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200">
              <h4 className="text-sm font-bold text-slate-900">Delivery Status Logs</h4>
            </div>
            <div className="max-h-72 overflow-y-auto divide-y divide-slate-100 text-xs">
              {logs.map((l) => (
                <div key={l.id} className="px-4 py-2.5 flex items-center justify-between gap-3">
                  <div>
                    <div className="font-semibold">
                      {l.recipient_name} ({l.recipient_phone})
                    </div>
                    <div className="text-[11px] text-slate-500">
                      {l.report_date} · {l.message_type} {l.error_message ? `· ${l.error_message}` : ""}
                    </div>
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                      l.status === "SENT"
                        ? "bg-emerald-50 text-emerald-700"
                        : l.status === "FAILED"
                        ? "bg-red-50 text-red-700"
                        : "bg-slate-100 text-slate-600"
                    }`}
                  >
                    {l.status}
                  </span>
                </div>
              ))}
              {logs.length === 0 && (
                <div className="p-6 text-center text-slate-400">No WhatsApp deliveries logged yet.</div>
              )}
            </div>
          </div>

          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
              <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <Phone className="w-4 h-4 text-emerald-600" /> Teacher WhatsApp Numbers ({teachersWithPhone.length}/{employees.length})
              </h4>
              <span className="text-[11px] text-slate-500">10-digit Indian numbers auto-add +91</span>
            </div>
            <div className="max-h-72 overflow-y-auto divide-y divide-slate-100 text-xs">
              {employees.map((emp) => (
                <div key={emp.id} className="px-4 py-2 flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="font-semibold text-slate-800 truncate">
                      {emp.employee_code} · {emp.full_name}
                    </div>
                    <div className="text-[11px] text-slate-500">{emp.department_name}</div>
                  </div>
                  {editingEmpId === emp.id ? (
                    <div className="flex items-center gap-1 shrink-0">
                      <input
                        type="text"
                        value={empPhoneDraft}
                        onChange={(e) => setEmpPhoneDraft(e.target.value)}
                        placeholder="9496XXXXXX"
                        className="w-28 px-2 py-1 rounded border border-slate-300 text-xs font-mono"
                      />
                      <button
                        type="button"
                        disabled={savingEmpPhone}
                        onClick={() => saveEmployeePhone(emp)}
                        className="px-2 py-1 rounded bg-blue-600 text-white text-[11px] font-semibold"
                      >
                        Save
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingEmpId(null)}
                        className="px-1.5 py-1 rounded border border-slate-200 text-[11px]"
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <div className="flex items-center gap-2 shrink-0">
                      <span className={`font-mono ${emp.phone_number ? "text-emerald-700 font-semibold" : "text-slate-400"}`}>
                        {emp.phone_number || "Not set"}
                      </span>
                      {userRole === "ADMIN" && (
                        <button
                          type="button"
                          onClick={() => {
                            setEditingEmpId(emp.id);
                            setEmpPhoneDraft(emp.phone_number || "");
                          }}
                          className="p-1 rounded hover:bg-slate-100 text-slate-500"
                          title="Add or edit WhatsApp number"
                        >
                          <Pencil className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
