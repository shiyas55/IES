import React, { useEffect, useState } from "react";
import { MessageSquare, Plus, Send, Trash2 } from "lucide-react";
import { apiRequest } from "../api/client";

export default function WhatsAppPage({ selectedDate, userRole }) {
  const [cfg, setCfg] = useState(null);
  const [preview, setPreview] = useState("");
  const todayIso = new Date().toLocaleDateString("en-CA");
  const [previewDate, setPreviewDate] = useState(selectedDate || todayIso);
  const [logs, setLogs] = useState([]);
  const [tokenInput, setTokenInput] = useState("");
  const [newName, setNewName] = useState("");
  const [newRole, setNewRole] = useState("Principal");
  const [newPhone, setNewPhone] = useState("");
  const [testPhone, setTestPhone] = useState("");
  const [saving, setSaving] = useState(false);
  const [msgBanner, setMsgBanner] = useState("");

  const loadAll = () => {
    apiRequest("/whatsapp/config/").then(setCfg).catch(() => {});
    apiRequest(`/whatsapp/preview/?date=${previewDate}`)
      .then((res) => setPreview(res.message))
      .catch(() => {});
    apiRequest("/whatsapp/logs/").then(setLogs).catch(() => {});
  };

  useEffect(() => {
    loadAll();
  }, [previewDate]);

  if (!cfg) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
        Loading WhatsApp configuration...
      </div>
    );
  }

  const recipients = cfg.recipients_json || [];

  const saveConfig = async (e) => {
    e.preventDefault();
    setSaving(true);
    setMsgBanner("");
    try {
      const payload = {
        enabled: cfg.enabled,
        api_version: cfg.api_version,
        phone_number_id: cfg.phone_number_id,
        daily_report_time: cfg.daily_report_time,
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
      setTokenInput("");
      setMsgBanner("WhatsApp configuration saved securely.");
      loadAll();
    } catch (err) {
      alert(err.message);
    } finally {
      setSaving(false);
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
    try {
      const log = await apiRequest("/whatsapp/send-test/", {
        method: "POST",
        body: JSON.stringify({ phone: testPhone, date: previewDate }),
      });
      setMsgBanner(`Test message status: ${log.status} ${log.error_message || ""}`);
      loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const sendDailyNow = async () => {
    try {
      const res = await apiRequest("/whatsapp/send-daily/", {
        method: "POST",
        body: JSON.stringify({ date: previewDate }),
      });
      setMsgBanner(`Dispatched to ${res.length} recipient(s).`);
      loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 text-xs text-amber-900">
        <b>Official WhatsApp Business Cloud API:</b> Automated messages remain{" "}
        <b>{cfg.enabled ? "ENABLED" : "DISABLED"}</b> until you enter your Phone Number ID, Access Token
        (or set <code>WHATSAPP_ACCESS_TOKEN</code> in <code>.env</code>), add authorized recipients, and
        enable automation below.
      </div>

      {msgBanner && (
        <div className="bg-blue-50 border border-blue-200 rounded-xl p-3 text-xs font-semibold text-blue-800">
          {msgBanner}
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <form onSubmit={saveConfig} className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <MessageSquare className="w-4 h-4 text-blue-600" /> Cloud API Settings
            </h4>
            <label className="inline-flex items-center gap-2 text-xs font-semibold">
              <input
                type="checkbox"
                checked={cfg.enabled}
                onChange={(e) => setCfg({ ...cfg, enabled: e.target.checked })}
                disabled={userRole !== "ADMIN"}
              />
              Enable Daily Automation
            </label>
          </div>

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
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">Daily Schedule (24h)</label>
              <input
                type="time"
                value={cfg.daily_report_time}
                onChange={(e) => setCfg({ ...cfg, daily_report_time: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">API Version</label>
              <input
                type="text"
                value={cfg.api_version}
                onChange={(e) => setCfg({ ...cfg, api_version: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-xs"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-4 pt-1">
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

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">
              Message Template
            </label>
            <textarea
              rows={8}
              value={cfg.message_template}
              onChange={(e) => setCfg({ ...cfg, message_template: e.target.value })}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 font-mono text-xs"
            />
          </div>

          {/* Recipients */}
          <div className="space-y-2">
            <label className="block text-xs font-semibold text-slate-600">
              Authorized Recipients (Principal / Administrators)
            </label>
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
                placeholder="9198XXXXXXXX"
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
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-bold text-slate-900">Daily Report Message Preview</h4>
              <input
                type="date"
                value={previewDate}
                onChange={(e) => setPreviewDate(e.target.value)}
                className="px-2.5 py-1 rounded border border-slate-300 text-xs"
              />
            </div>
            <pre className="p-4 rounded-lg bg-slate-900 text-emerald-300 font-mono text-xs whitespace-pre-wrap leading-relaxed">
              {preview}
            </pre>

            {userRole === "ADMIN" && (
              <div className="flex flex-wrap items-center gap-2 pt-2">
                <input
                  type="text"
                  value={testPhone}
                  onChange={(e) => setTestPhone(e.target.value)}
                  placeholder="Test phone (e.g. 9198...)"
                  className="px-3 py-1.5 rounded-lg border border-slate-300 text-xs"
                />
                <button
                  type="button"
                  onClick={sendTest}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-900 text-white text-xs font-semibold"
                >
                  <Send className="w-3.5 h-3.5" /> Send Test
                </button>
                <button
                  type="button"
                  onClick={sendDailyNow}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
                >
                  <Send className="w-3.5 h-3.5" /> Send Daily Report
                </button>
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
        </div>
      </div>
    </div>
  );
}
