import React, { useEffect, useState } from "react";
import { Calendar, Plus, RefreshCw, Shield, Trash2 } from "lucide-react";
import { apiRequest } from "../api/client";

export default function SettingsPage({ userRole, studentMode = false }) {
  const [policy, setPolicy] = useState(null);
  const [holidays, setHolidays] = useState([]);
  const [leaves, setLeaves] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [ruleVersions, setRuleVersions] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [users, setUsers] = useState([]);
  const [studentClasses, setStudentClasses] = useState([]);

  const [holidayForm, setHolidayForm] = useState({ holiday_date: "", name: "", holiday_type: "Public Holiday" });
  const [leaveForm, setLeaveForm] = useState({ employee: "", leave_date: "", leave_type: "CL", reason: "" });
  const [userForm, setUserForm] = useState({
    username: "",
    first_name: "",
    email: "",
    password: "",
    role: "OFFICIAL",
    assigned_division_id: "",
  });
  const [showQuickClass, setShowQuickClass] = useState(false);
  const [quickClassForm, setQuickClassForm] = useState({ class_name: "", division_name: "A" });
  const [classDrafts, setClassDrafts] = useState({});
  const [samplePwd, setSamplePwd] = useState("1234");
  const [classBulkBusy, setClassBulkBusy] = useState(false);
  const [ruleForm, setRuleForm] = useState({
    name: "",
    department: "",
    employee: "",
    school_start_time: "08:30",
    school_end_time: "14:00",
    duplicate_protection_minutes: 30,
    half_day_policy: "MIN_HOURS",
    auto_checkout_time: "18:00",
  });
  const [recalcForm, setRecalcForm] = useState({
    start_date: "",
    end_date: "",
    department_id: "",
    employee_id: "",
    rule_version_id: "",
    include_overridden: false,
    reason: "Administrator recalculation",
  });
  const [recalcPreview, setRecalcPreview] = useState(null);
  const [recalcBusy, setRecalcBusy] = useState(false);
  const [banner, setBanner] = useState("");

  const loadAll = () => {
    apiRequest("/policy/").then(setPolicy).catch(() => {});
    apiRequest("/holidays/").then((d) => setHolidays(d.results || d)).catch(() => {});
    apiRequest("/leaves/").then((d) => setLeaves(d.results || d)).catch(() => {});
    apiRequest("/employees/").then((d) => setEmployees(d.results || d)).catch(() => {});
    apiRequest("/departments/").then((d) => setDepartments(d.results || d)).catch(() => {});
    apiRequest("/rule-versions/").then((d) => setRuleVersions(d.results || d)).catch(() => {});
    if (userRole === "ADMIN") {
      apiRequest("/audit-logs/").then(setAuditLogs).catch(() => {});
      apiRequest("/users/").then(setUsers).catch(() => {});
      apiRequest("/students/classes/").then(setStudentClasses).catch(() => {});
    }
  };

  useEffect(() => {
    loadAll();
  }, [userRole]);

  const savePolicy = async (e, recalculate = false) => {
    e.preventDefault();
    setBanner("");
    try {
      const updated = await apiRequest("/policy/", {
        method: "PATCH",
        body: JSON.stringify({ ...policy, recalculate }),
      });
      setPolicy(updated);
      setBanner(
        recalculate
          ? `Policy saved & recalculated ${updated.recalculated_count || 0} record(s).`
          : "School policy saved."
      );
    } catch (err) {
      alert(err.message);
    }
  };

  const addHoliday = async (e) => {
    e.preventDefault();
    try {
      await apiRequest("/holidays/", { method: "POST", body: JSON.stringify(holidayForm) });
      setHolidayForm({ holiday_date: "", name: "", holiday_type: "Public Holiday" });
      loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const deleteHoliday = async (id) => {
    await apiRequest(`/holidays/${id}/`, { method: "DELETE" });
    loadAll();
  };

  const addLeave = async (e) => {
    e.preventDefault();
    try {
      await apiRequest("/leaves/", { method: "POST", body: JSON.stringify(leaveForm) });
      setLeaveForm({ employee: "", leave_date: "", leave_type: "CL", reason: "" });
      loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const createUser = async (e) => {
    e.preventDefault();
    try {
      const payload = {
        username: userForm.username,
        first_name: userForm.first_name,
        email: userForm.email,
        password: userForm.password,
        role: userForm.role,
      };
      if (userForm.role === "TEACHER" && userForm.assigned_division_id) {
        payload.assigned_division_ids = [userForm.assigned_division_id];
      }
      const created = await apiRequest("/users/", { method: "POST", body: JSON.stringify(payload) });
      setUserForm({ username: "", first_name: "", email: "", password: "", role: "OFFICIAL", assigned_division_id: "" });
      setBanner(
        created.cloud_synced
          ? `Created user '${created.username}' (${created.role}) and synced to Supabase.`
          : `Created user '${created.username}' (${created.role}).`
      );
      loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const toggleUserActive = async (u) => {
    try {
      await apiRequest(`/users/${u.id}/`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !u.is_active }),
      });
      loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const deleteUser = async (u) => {
    if (!window.confirm(`Remove portal user '${u.username}'?`)) return;
    try {
      await apiRequest(`/users/${u.id}/`, { method: "DELETE" });
      loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const updateTeacherDivision = async (u, divisionId) => {
    try {
      await apiRequest(`/users/${u.id}/`, {
        method: "PATCH",
        body: JSON.stringify({ assigned_division_ids: divisionId ? [divisionId] : [] }),
      });
      setBanner(`Updated assigned class for teacher '${u.username}'.`);
      loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const addQuickClassDivision = async () => {
    if (!quickClassForm.class_name.trim()) return;
    try {
      const res = await apiRequest("/students/classes/create/", {
        method: "POST",
        body: JSON.stringify({
          kind: "CLASS_DIVISION",
          class_name: quickClassForm.class_name.trim(),
          division_name: (quickClassForm.division_name || "A").trim(),
        }),
      });
      const updatedClasses = await apiRequest("/students/classes/");
      setStudentClasses(updatedClasses || []);
      if (res?.division?.id) {
        setUserForm((prev) => ({ ...prev, assigned_division_id: res.division.id }));
      }
      setQuickClassForm({ class_name: "", division_name: "A" });
      setShowQuickClass(false);
      setBanner(`Added class ${res?.class?.name || ""} ${res?.division?.name || ""}.`);
    } catch (err) {
      alert(err.message);
    }
  };

  const suggestDivisionUsername = (clsName, divName) => {
    const romans = { x: "10", ix: "9", viii: "8", vii: "7", vi: "6", v: "5", iv: "4", iii: "3", ii: "2", i: "1" };
    const divClean = (divName || "").toLowerCase().replace(/[^a-z0-9]+/g, "");
    for (const [rom, num] of Object.entries(romans)) {
      if (divClean.startsWith(rom) && divClean.length > rom.length) {
        return `${num}${divClean.slice(rom.length)}`;
      }
    }
    const clsClean = (clsName || "").toLowerCase().replace(/^class\s*/i, "").replace(/[^a-z0-9]+/g, "");
    if (divClean.startsWith(clsClean)) return divClean;
    return `${clsClean}${divClean}` || "teacher";
  };

  const saveClassTeacherRow = async (cls, div) => {
    const draft = classDrafts[div.id] || {};
    const teacherName = draft.teacher_name !== undefined ? draft.teacher_name : div.class_teacher_name || "";
    const phoneNumber = draft.phone_number !== undefined ? draft.phone_number : div.class_teacher_phone || "";
    const username =
      draft.username !== undefined
        ? draft.username
        : div.class_teacher_username || suggestDivisionUsername(cls.name, div.name);
    const password = draft.password || "";
    try {
      const res = await apiRequest("/users/class-teachers/", {
        method: "POST",
        body: JSON.stringify({
          action: "upsert_one",
          division_id: div.id,
          teacher_name: teacherName,
          phone_number: phoneNumber,
          username,
          password,
        }),
      });
      setBanner(
        `Saved ${cls.name} ${div.name}: ${res.teacher_name || res.username} (login: ${res.username}).`
      );
      setClassDrafts((prev) => {
        const next = { ...prev };
        delete next[div.id];
        return next;
      });
      loadAll();
    } catch (err) {
      alert(err.message);
    }
  };

  const generateAllSampleClassLogins = async () => {
    setClassBulkBusy(true);
    try {
      const res = await apiRequest("/users/class-teachers/", {
        method: "POST",
        body: JSON.stringify({
          action: "generate_samples",
          default_password: samplePwd || "1234",
        }),
      });
      setBanner(
        `Created ${res.created_count} sample class teacher login(s) (passcode: ${samplePwd || "1234"}). Now pick who each class teacher is below or customize passwords.`
      );
      loadAll();
    } catch (err) {
      alert(err.message);
    } finally {
      setClassBulkBusy(false);
    }
  };

  if (!studentMode && !policy) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
        Loading settings...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {banner && (
        <div className="bg-blue-50 border border-blue-200 rounded-xl p-3 text-xs font-semibold text-blue-800">
          {banner}
        </div>
      )}

      {studentMode && userRole !== "ADMIN" && (
        <div className="bg-white rounded-xl border border-slate-200 p-6 text-sm text-slate-600">
          Only Administrators can create or edit Class Teacher logins and portal user roles.
        </div>
      )}

      {!studentMode && policy && (
        <>
          {/* 6-Section Configurable Policy */}
          <form onSubmit={(e) => savePolicy(e, false)} className="space-y-4">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
          {/* 1. School Hours */}
          <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
            <h4 className="text-sm font-bold text-slate-900">1. School Hours</h4>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="sm:col-span-2">
                <label className="block font-semibold text-slate-600 mb-1">School Name</label>
                <input
                  type="text"
                  value={policy.school_name}
                  onChange={(e) => setPolicy({ ...policy, school_name: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Starting Time</label>
                <input
                  type="time"
                  value={policy.school_start_time}
                  onChange={(e) => setPolicy({ ...policy, school_start_time: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Ending Time</label>
                <input
                  type="time"
                  value={policy.school_end_time}
                  onChange={(e) => setPolicy({ ...policy, school_end_time: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Afternoon Session Start</label>
                <input
                  type="time"
                  value={policy.afternoon_session_start || "12:00"}
                  onChange={(e) => setPolicy({ ...policy, afternoon_session_start: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Timezone</label>
                <input
                  type="text"
                  value={policy.timezone_name || "Asia/Kolkata"}
                  onChange={(e) => setPolicy({ ...policy, timezone_name: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block font-semibold text-slate-600 mb-1">Weekly Holidays (comma-separated)</label>
                <input
                  type="text"
                  value={policy.weekly_off_days}
                  onChange={(e) => setPolicy({ ...policy, weekly_off_days: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
            </div>
          </div>

          {/* 2. Punch Rules */}
          <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
            <h4 className="text-sm font-bold text-slate-900">2. Punch Classification & Debounce</h4>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Duplicate Lock (0–120m)</label>
                <input
                  type="number"
                  min={0}
                  max={120}
                  value={policy.duplicate_protection_minutes ?? 30}
                  onChange={(e) =>
                    setPolicy({
                      ...policy,
                      duplicate_protection_minutes: Number(e.target.value),
                      min_punch_pair_minutes: Number(e.target.value),
                    })
                  }
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Earliest Normal Checkout</label>
                <input
                  type="time"
                  value={policy.earliest_normal_checkout_time || "09:00"}
                  onChange={(e) => setPolicy({ ...policy, earliest_normal_checkout_time: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Check-in Debounce (m)</label>
                <input
                  type="number"
                  min={0}
                  max={120}
                  value={policy.checkin_debounce_minutes ?? 30}
                  onChange={(e) => setPolicy({ ...policy, checkin_debounce_minutes: Number(e.target.value) })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Checkout Debounce (m)</label>
                <input
                  type="number"
                  min={0}
                  max={120}
                  value={policy.checkout_debounce_minutes ?? 30}
                  onChange={(e) => setPolicy({ ...policy, checkout_debounce_minutes: Number(e.target.value) })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block font-semibold text-slate-600 mb-1">Checkout Classification Policy</label>
                <select
                  value={policy.checkout_policy || "LATEST_PUNCH"}
                  onChange={(e) => setPolicy({ ...policy, checkout_policy: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                >
                  <option value="LATEST_PUNCH">First Valid Check-in & Latest Eligible Checkout</option>
                  <option value="PREFER_SCHOOL_END">Prefer Punch Near School Ending Time</option>
                  <option value="TIME_WINDOW">Strict Time Window (Flag Early Taps)</option>
                  <option value="DEVICE_STATUS">Use Device IN/OUT Direction Priority</option>
                  <option value="FIRST_VALID_CHECKOUT">First Eligible Punch After Minimum Time</option>
                </select>
              </div>
            </div>
          </div>

          {/* 3. Attendance Rules */}
          <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
            <h4 className="text-sm font-bold text-slate-900">3. Punctuality & Half-Day Rules</h4>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Late Grace (mins)</label>
                <input
                  type="number"
                  min={0}
                  max={120}
                  value={policy.grace_late_minutes}
                  onChange={(e) => setPolicy({ ...policy, grace_late_minutes: Number(e.target.value) })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Early Grace (mins)</label>
                <input
                  type="number"
                  min={0}
                  max={120}
                  value={policy.grace_early_minutes}
                  onChange={(e) => setPolicy({ ...policy, grace_early_minutes: Number(e.target.value) })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Half-Day Policy</label>
                <select
                  value={policy.half_day_policy || "MIN_HOURS"}
                  onChange={(e) => setPolicy({ ...policy, half_day_policy: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                >
                  <option value="MIN_HOURS">Minimum Working Hours</option>
                  <option value="SESSION_BASED">Session-Based (Morning / Afternoon)</option>
                  <option value="APPROVED_LEAVE_OR_MANUAL">Approved Leave or Manual Only</option>
                  <option value="DISABLED">Disabled</option>
                </select>
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Half-Day Min Hours (mins)</label>
                <input
                  type="number"
                  value={policy.half_day_threshold_minutes}
                  onChange={(e) => setPolicy({ ...policy, half_day_threshold_minutes: Number(e.target.value) })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
            </div>
            <label className="flex items-center gap-2 font-medium text-slate-700 pt-1">
              <input
                type="checkbox"
                checked={policy.use_smartoffice_status_as_truth}
                onChange={(e) => setPolicy({ ...policy, use_smartoffice_status_as_truth: e.target.checked })}
              />
              Preserve imported Smart Office status when raw punches are absent
            </label>
          </div>

          {/* 4. Automatic Checkout */}
          <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
            <h4 className="text-sm font-bold text-slate-900">4. Automatic Checkout</h4>
            <label className="flex items-center gap-2 font-medium text-slate-700">
              <input
                type="checkbox"
                checked={Boolean(policy.auto_checkout_enabled)}
                onChange={(e) => setPolicy({ ...policy, auto_checkout_enabled: e.target.checked })}
              />
              Enable automatic checkout for missed physical checkout (marks verified_checkout = False, zero OT)
            </label>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Preset Time</label>
                <select
                  value={["17:00", "18:00", "19:00"].includes(policy.auto_checkout_time) ? policy.auto_checkout_time : "CUSTOM"}
                  onChange={(e) => {
                    if (e.target.value !== "CUSTOM") {
                      setPolicy({ ...policy, auto_checkout_time: e.target.value });
                    }
                  }}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                >
                  <option value="17:00">05:00 PM (17:00)</option>
                  <option value="18:00">06:00 PM (Default)</option>
                  <option value="19:00">07:00 PM (19:00)</option>
                  <option value="CUSTOM">Custom Time</option>
                </select>
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Custom Checkout Time</label>
                <input
                  type="time"
                  value={policy.auto_checkout_time || "18:00"}
                  onChange={(e) => setPolicy({ ...policy, auto_checkout_time: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
            </div>
            {userRole === "ADMIN" && (
              <button
                type="button"
                onClick={async () => {
                  const res = await apiRequest("/attendance/auto-checkout/", { method: "POST", body: JSON.stringify({}) });
                  setBanner(`Automatic checkout processed (${res.applied || 0} record(s) updated).`);
                }}
                className="px-3 py-1.5 rounded-lg border border-blue-300 text-blue-700 hover:bg-blue-50 font-semibold"
              >
                Run Auto-Checkout Job Now
              </button>
            )}
          </div>

          {/* 5. Synchronization */}
          <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
            <h4 className="text-sm font-bold text-slate-900">5. Device & Cloud Synchronization</h4>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Device Fetch Mode</label>
                <select
                  value={policy.device_fetch_mode || "POLLING"}
                  onChange={(e) => setPolicy({ ...policy, device_fetch_mode: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                >
                  <option value="POLLING">TCP Polling (Recommended)</option>
                  <option value="REALTIME">Realtime Event Stream</option>
                </select>
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Fetch Interval</label>
                <select
                  value={policy.device_fetch_interval_seconds ?? 30}
                  onChange={(e) => setPolicy({ ...policy, device_fetch_interval_seconds: Number(e.target.value) })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                >
                  <option value={5}>5 seconds</option>
                  <option value={10}>10 seconds</option>
                  <option value={15}>15 seconds</option>
                  <option value={30}>30 seconds</option>
                  <option value={60}>60 seconds</option>
                </select>
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Supabase Sync Interval (s)</label>
                <input
                  type="number"
                  min={5}
                  max={300}
                  value={policy.supabase_sync_interval_seconds ?? 15}
                  onChange={(e) => setPolicy({ ...policy, supabase_sync_interval_seconds: Number(e.target.value) })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Batch Size / Max Retries</label>
                <div className="grid grid-cols-2 gap-2">
                  <input
                    type="number"
                    min={20}
                    max={1000}
                    value={policy.sync_batch_size ?? 200}
                    onChange={(e) => setPolicy({ ...policy, sync_batch_size: Number(e.target.value) })}
                    className="w-full px-2.5 py-2 rounded-lg border border-slate-300"
                  />
                  <input
                    type="number"
                    min={1}
                    max={20}
                    value={policy.max_sync_retries ?? 5}
                    onChange={(e) => setPolicy({ ...policy, max_sync_retries: Number(e.target.value) })}
                    className="w-full px-2.5 py-2 rounded-lg border border-slate-300"
                  />
                </div>
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">eSSL IP : Port</label>
                <div className="grid grid-cols-3 gap-2">
                  <input
                    type="text"
                    value={policy.essl_device_ip || "192.168.1.22"}
                    onChange={(e) => setPolicy({ ...policy, essl_device_ip: e.target.value })}
                    className="col-span-2 px-2.5 py-2 rounded-lg border border-slate-300"
                  />
                  <input
                    type="number"
                    value={policy.essl_device_port || 4370}
                    onChange={(e) => setPolicy({ ...policy, essl_device_port: Number(e.target.value) })}
                    className="px-2.5 py-2 rounded-lg border border-slate-300"
                  />
                </div>
              </div>
              <div>
                <label className="block font-semibold text-slate-600 mb-1">Expected Serial Number</label>
                <input
                  type="text"
                  value={policy.essl_device_serial || "JNP2240200879"}
                  onChange={(e) => setPolicy({ ...policy, essl_device_serial: e.target.value })}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 font-mono"
                />
              </div>
            </div>
          </div>

          {/* 6. Reports Theme */}
          <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-sm space-y-3">
            <h4 className="text-sm font-bold text-slate-900">6. Excel & Print Settings</h4>
            <div>
              <label className="block font-semibold text-slate-600 mb-1">Default Excel Color Theme</label>
              <select
                value={policy.report_color_mode || "STATUS_CELL"}
                onChange={(e) => setPolicy({ ...policy, report_color_mode: e.target.value })}
                className="w-full px-3 py-2 rounded-lg border border-slate-300"
              >
                <option value="STATUS_CELL">Status Cell Highlighting (Recommended)</option>
                <option value="FULL_ROW">Full Row Status Highlighting</option>
                <option value="MONOCHROME">Monochrome B&W Print Mode</option>
              </select>
            </div>
            <p className="text-slate-500">
              A4 print sizing, frozen column headers, real `[h]:mm` durations, signature blocks, and school logo are enabled automatically in exports. Config Version: <b>v{policy.config_version || 1}</b>
            </p>
          </div>
        </div>

        {userRole === "ADMIN" && (
          <div className="flex flex-wrap gap-2">
            <button type="submit" className="px-5 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold shadow-sm">
              Save All Settings
            </button>
            <button
              type="button"
              onClick={(e) => savePolicy(e, true)}
              className="px-4 py-2.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold"
            >
              Save & Recalculate Active Policies
            </button>
          </div>
        )}
      </form>

      {/* Safe Historical Recalculation & Rule Versioning (Admin) */}
      {userRole === "ADMIN" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3 text-xs">
            <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <RefreshCw className="w-4 h-4 text-blue-600" /> Safe Historical Recalculation
            </h4>
            <div className="grid grid-cols-2 gap-2">
              <input
                type="date"
                value={recalcForm.start_date}
                onChange={(e) => setRecalcForm({ ...recalcForm, start_date: e.target.value })}
                className="px-2.5 py-1.5 rounded border border-slate-300"
              />
              <input
                type="date"
                value={recalcForm.end_date}
                onChange={(e) => setRecalcForm({ ...recalcForm, end_date: e.target.value })}
                className="px-2.5 py-1.5 rounded border border-slate-300"
              />
              <select
                value={recalcForm.department_id}
                onChange={(e) => setRecalcForm({ ...recalcForm, department_id: e.target.value })}
                className="px-2.5 py-1.5 rounded border border-slate-300"
              >
                <option value="">All Departments</option>
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>{d.name}</option>
                ))}
              </select>
              <select
                value={recalcForm.employee_id}
                onChange={(e) => setRecalcForm({ ...recalcForm, employee_id: e.target.value })}
                className="px-2.5 py-1.5 rounded border border-slate-300"
              >
                <option value="">All Employees</option>
                {employees.map((emp) => (
                  <option key={emp.id} value={emp.id}>{emp.employee_code} - {emp.full_name}</option>
                ))}
              </select>
            </div>
            <label className="flex items-center gap-2 text-slate-700">
              <input
                type="checkbox"
                checked={recalcForm.include_overridden}
                onChange={(e) => setRecalcForm({ ...recalcForm, include_overridden: e.target.checked })}
              />
              Include manually approved overrides
            </label>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={recalcBusy}
                onClick={async () => {
                  setRecalcBusy(true);
                  try {
                    const prev = await apiRequest("/attendance/recalculate/preview/", {
                      method: "POST",
                      body: JSON.stringify(recalcForm),
                    });
                    setRecalcPreview(prev);
                  } finally {
                    setRecalcBusy(false);
                  }
                }}
                className="px-3 py-1.5 rounded-lg border border-blue-300 text-blue-700 hover:bg-blue-50 font-semibold"
              >
                Preview Changes
              </button>
              <button
                type="button"
                disabled={recalcBusy}
                onClick={async () => {
                  setRecalcBusy(true);
                  try {
                    const res = await apiRequest("/attendance/recalculate/apply/", {
                      method: "POST",
                      body: JSON.stringify(recalcForm),
                    });
                    setRecalcPreview(null);
                    setBanner(`Applied historical recalculation: ${res.updated_count} of ${res.total_scanned} record(s) updated.`);
                  } finally {
                    setRecalcBusy(false);
                  }
                }}
                className="px-3 py-1.5 rounded-lg bg-blue-600 text-white hover:bg-blue-700 font-semibold"
              >
                Apply Recalculation
              </button>
            </div>
            {recalcPreview && (
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 space-y-2 max-h-44 overflow-y-auto">
                <div className="font-semibold text-slate-800">
                  Preview: {recalcPreview.changed_count} change(s) out of {recalcPreview.total_scanned} scanned
                </div>
                {(recalcPreview.samples || []).map((s) => (
                  <div key={s.id} className="text-[11px] font-mono text-slate-600">
                    {s.attendance_date} {s.employee_name}: {s.before.status_code} ({s.before.actual_in}-{s.before.actual_out}) → {s.after.status_code} ({s.after.actual_in}-{s.after.actual_out})
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3 text-xs">
            <h4 className="text-sm font-bold text-slate-900">Department / Teacher Rule Versions</h4>
            <div className="grid grid-cols-2 gap-2">
              <input
                type="text"
                placeholder="Rule name (e.g. Non-Teaching Shift)"
                value={ruleForm.name}
                onChange={(e) => setRuleForm({ ...ruleForm, name: e.target.value })}
                className="col-span-2 px-2.5 py-1.5 rounded border border-slate-300"
              />
              <select
                value={ruleForm.department}
                onChange={(e) => setRuleForm({ ...ruleForm, department: e.target.value })}
                className="px-2.5 py-1.5 rounded border border-slate-300"
              >
                <option value="">School-wide Default</option>
                {departments.map((d) => (
                  <option key={d.id} value={d.id}>{d.name}</option>
                ))}
              </select>
              <select
                value={ruleForm.employee}
                onChange={(e) => setRuleForm({ ...ruleForm, employee: e.target.value })}
                className="px-2.5 py-1.5 rounded border border-slate-300"
              >
                <option value="">All Staff in Scope</option>
                {employees.map((e) => (
                  <option key={e.id} value={e.id}>{e.employee_code} - {e.full_name}</option>
                ))}
              </select>
              <input
                type="time"
                value={ruleForm.school_start_time}
                onChange={(e) => setRuleForm({ ...ruleForm, school_start_time: e.target.value })}
                className="px-2.5 py-1.5 rounded border border-slate-300"
              />
              <input
                type="time"
                value={ruleForm.school_end_time}
                onChange={(e) => setRuleForm({ ...ruleForm, school_end_time: e.target.value })}
                className="px-2.5 py-1.5 rounded border border-slate-300"
              />
            </div>
            <button
              type="button"
              onClick={async () => {
                if (!ruleForm.name.trim()) return;
                await apiRequest("/rule-versions/", {
                  method: "POST",
                  body: JSON.stringify({
                    version_number: ruleVersions.length + 1,
                    name: ruleForm.name,
                    department: ruleForm.department || null,
                    employee: ruleForm.employee || null,
                    is_active: true,
                    rules_json: {
                      school_start_time: ruleForm.school_start_time,
                      school_end_time: ruleForm.school_end_time,
                      duplicate_protection_minutes: Number(ruleForm.duplicate_protection_minutes),
                      half_day_policy: ruleForm.half_day_policy,
                      auto_checkout_time: ruleForm.auto_checkout_time,
                    },
                  }),
                });
                setRuleForm({ ...ruleForm, name: "" });
                loadAll();
              }}
              className="px-3 py-1.5 rounded-lg bg-slate-800 text-white font-semibold"
            >
              Add Rule Version
            </button>
            <div className="divide-y divide-slate-100 max-h-36 overflow-y-auto">
              {ruleVersions.map((rv) => (
                <div key={rv.id} className="py-1.5 flex items-center justify-between">
                  <span>
                    <b>v{rv.version_number} · {rv.name}</b> ({rv.employee_name || rv.department_name || "Default"})
                  </span>
                  <span className="font-mono text-slate-500">
                    {rv.rules_json?.school_start_time || "—"}–{rv.rules_json?.school_end_time || "—"}
                  </span>
                </div>
              ))}
              {ruleVersions.length === 0 && <div className="py-2 text-slate-400">Using school base policy.</div>}
            </div>
          </div>
        </div>
      )}

      {/* Holidays & Leaves */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
          <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Calendar className="w-4 h-4 text-blue-600" /> Holiday Calendar
          </h4>
          {userRole === "ADMIN" && (
            <form onSubmit={addHoliday} className="flex flex-wrap gap-2 text-xs">
              <input
                type="date"
                required
                value={holidayForm.holiday_date}
                onChange={(e) => setHolidayForm({ ...holidayForm, holiday_date: e.target.value })}
                className="px-2.5 py-1.5 rounded border border-slate-300"
              />
              <input
                type="text"
                required
                placeholder="Holiday name"
                value={holidayForm.name}
                onChange={(e) => setHolidayForm({ ...holidayForm, name: e.target.value })}
                className="px-2.5 py-1.5 rounded border border-slate-300 flex-1"
              />
              <button type="submit" className="inline-flex items-center gap-1 px-3 py-1.5 rounded bg-blue-600 text-white font-semibold">
                <Plus className="w-3.5 h-3.5" /> Add
              </button>
            </form>
          )}
          <div className="divide-y divide-slate-100 max-h-56 overflow-y-auto text-xs">
            {holidays.map((h) => (
              <div key={h.id} className="py-2 flex items-center justify-between">
                <div>
                  <span className="font-mono font-semibold">{h.holiday_date}</span> — {h.name}
                </div>
                {userRole === "ADMIN" && (
                  <button onClick={() => deleteHoliday(h.id)} className="text-red-600">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            ))}
            {holidays.length === 0 && <div className="py-4 text-slate-400">No holidays added.</div>}
          </div>
        </div>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
          <h4 className="text-sm font-bold text-slate-900">Leave Records</h4>
          {userRole === "ADMIN" && (
            <form onSubmit={addLeave} className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
              <select
                required
                value={leaveForm.employee}
                onChange={(e) => setLeaveForm({ ...leaveForm, employee: e.target.value })}
                className="px-2 py-1.5 rounded border border-slate-300 col-span-2"
              >
                <option value="">Select Teacher</option>
                {employees.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.employee_code} - {e.full_name}
                  </option>
                ))}
              </select>
              <input
                type="date"
                required
                value={leaveForm.leave_date}
                onChange={(e) => setLeaveForm({ ...leaveForm, leave_date: e.target.value })}
                className="px-2 py-1.5 rounded border border-slate-300"
              />
              <select
                value={leaveForm.leave_type}
                onChange={(e) => setLeaveForm({ ...leaveForm, leave_type: e.target.value })}
                className="px-2 py-1.5 rounded border border-slate-300"
              >
                <option value="CL">Casual (CL)</option>
                <option value="SL">Sick (SL)</option>
                <option value="PL">Paid (PL)</option>
                <option value="COFF">Comp Off</option>
              </select>
              <input
                type="text"
                placeholder="Reason"
                value={leaveForm.reason}
                onChange={(e) => setLeaveForm({ ...leaveForm, reason: e.target.value })}
                className="px-2 py-1.5 rounded border border-slate-300 col-span-3"
              />
              <button type="submit" className="px-3 py-1.5 rounded bg-blue-600 text-white font-semibold">
                Save Leave
              </button>
            </form>
          )}
          <div className="divide-y divide-slate-100 max-h-56 overflow-y-auto text-xs">
            {leaves.map((l) => (
              <div key={l.id} className="py-2 flex items-center justify-between">
                <div>
                  <b>{l.employee_name}</b> · <span className="font-mono">{l.leave_date}</span> ({l.leave_type})
                </div>
                <span className="text-slate-500">{l.status}</span>
              </div>
            ))}
            {leaves.length === 0 && <div className="py-4 text-slate-400">No leave entries yet.</div>}
          </div>
        </div>
      </div>
        </>
      )}

      {/* Users & Audit Logs (Admin Only) */}
      {userRole === "ADMIN" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
            <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Shield className="w-4 h-4 text-blue-600" /> Authorized Portal Users
            </h4>
            <form onSubmit={createUser} className="grid grid-cols-2 gap-2 text-xs">
              <input
                type="text"
                required
                placeholder="Username"
                value={userForm.username}
                onChange={(e) => setUserForm({ ...userForm, username: e.target.value })}
                className="px-2.5 py-1.5 rounded border border-slate-300"
              />
              <select
                value={userForm.role}
                onChange={(e) => setUserForm({ ...userForm, role: e.target.value })}
                className="px-2.5 py-1.5 rounded border border-slate-300"
              >
                <option value="OFFICIAL">Official (Teacher Attendance Views Only)</option>
                <option value="REPORT_VIEWER">Report Viewer (Reports & Download Only)</option>
                <option value="STOREKEEPER">Storekeeper (POS Billing & View Only)</option>
                <option value="ACCOUNTANT">Accountant (Payments & Store Reports)</option>
                <option value="TEACHER">Class Teacher (Mobile Attendance Only — Own Class)</option>
                <option value="PRINCIPAL">Principal (View All + Reports)</option>
                <option value="VIEWER">Staff Viewer (Read-only All)</option>
                <option value="ADMIN">Administrator (Full Access)</option>
              </select>
              {userForm.role === "TEACHER" && (
                <div className="col-span-2 space-y-1.5">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                    <select
                      value=""
                      onChange={(e) => {
                        const empName = e.target.value;
                        if (!empName) return;
                        const slug = empName.toLowerCase().replace(/[^a-z0-9]+/g, "").slice(0, 14);
                        setUserForm((prev) => ({
                          ...prev,
                          first_name: empName,
                          username: prev.username || slug,
                        }));
                      }}
                      className="px-2.5 py-1.5 rounded border border-slate-300 bg-white"
                    >
                      <option value="">Pick Who is Class Teacher (Staff)...</option>
                      {employees
                        .filter((emp) => emp.is_active !== false)
                        .map((emp) => (
                          <option key={emp.id} value={emp.full_name}>
                            {emp.full_name} ({emp.employee_code})
                          </option>
                        ))}
                    </select>
                    <input
                      type="text"
                      placeholder="Class Teacher Name (e.g. Shifa Parveen)"
                      value={userForm.first_name}
                      onChange={(e) => setUserForm({ ...userForm, first_name: e.target.value })}
                      className="px-2.5 py-1.5 rounded border border-slate-300"
                    />
                  </div>
                  <div className="flex gap-1.5 items-center">
                    <select
                      required
                      value={userForm.assigned_division_id}
                      onChange={(e) => setUserForm({ ...userForm, assigned_division_id: e.target.value })}
                      className="flex-1 px-2.5 py-1.5 rounded border border-blue-300 bg-blue-50 font-medium"
                    >
                      <option value="">
                        {studentClasses.some((c) => (c.divisions || []).length > 0)
                          ? "Select Teacher Assigned Class & Division *"
                          : "No Classes Added Yet — Click '+ Add Class'"}
                      </option>
                      {studentClasses.flatMap((c) =>
                        (c.divisions || []).map((d) => (
                          <option key={d.id} value={d.id}>
                            {c.name} - {d.name}
                            {d.class_teacher_username ? ` (Current: ${d.class_teacher_username})` : ""}
                          </option>
                        ))
                      )}
                    </select>
                    <button
                      type="button"
                      onClick={() => setShowQuickClass((v) => !v)}
                      className="px-2.5 py-1.5 rounded border border-blue-300 bg-white text-blue-800 font-semibold whitespace-nowrap hover:bg-blue-50"
                    >
                      + Add Class
                    </button>
                  </div>

                  {(showQuickClass || !studentClasses.some((c) => (c.divisions || []).length > 0)) && (
                    <div className="flex flex-wrap gap-1.5 p-2 rounded border border-slate-200 bg-slate-50">
                      <input
                        type="text"
                        placeholder="Class (e.g. LKG, Class 1)"
                        value={quickClassForm.class_name}
                        onChange={(e) => setQuickClassForm({ ...quickClassForm, class_name: e.target.value })}
                        className="flex-1 min-w-[120px] px-2 py-1 rounded border border-slate-300 bg-white"
                      />
                      <input
                        type="text"
                        placeholder="Div (e.g. A)"
                        value={quickClassForm.division_name}
                        onChange={(e) => setQuickClassForm({ ...quickClassForm, division_name: e.target.value })}
                        className="w-20 px-2 py-1 rounded border border-slate-300 bg-white"
                      />
                      <button
                        type="button"
                        onClick={addQuickClassDivision}
                        className="px-2.5 py-1 rounded bg-blue-700 text-white font-semibold"
                      >
                        Save Class
                      </button>
                    </div>
                  )}
                </div>
              )}
              <input
                type="password"
                required
                minLength={userForm.role === "ADMIN" ? 8 : 4}
                placeholder={userForm.role === "ADMIN" ? "Password (min 8 chars)" : "Passcode / Password (min 4 chars)"}
                value={userForm.password}
                onChange={(e) => setUserForm({ ...userForm, password: e.target.value })}
                className="px-2.5 py-1.5 rounded border border-slate-300"
              />
              <button type="submit" className="px-3 py-1.5 rounded bg-slate-800 text-white font-semibold">
                Create User
              </button>
            </form>
            <div className="p-2.5 bg-slate-50 border border-slate-200 rounded-sm text-xs space-y-1">
              <div className="font-semibold text-slate-800">Direct Role Login URLs (Shareable Links):</div>
              <div className="flex flex-wrap gap-3 text-slate-700">
                <span>
                  Teacher Login:{" "}
                  <code className="bg-white border border-slate-200 px-1.5 py-0.5 select-all">
                    {typeof window !== "undefined" ? `${window.location.origin}/teacher-login` : "/teacher-login"}
                  </code>
                </span>
                <span>
                  Official Login:{" "}
                  <code className="bg-white border border-slate-200 px-1.5 py-0.5 select-all">
                    {typeof window !== "undefined" ? `${window.location.origin}/official-login` : "/official-login"}
                  </code>
                </span>
              </div>
            </div>
            <div className="divide-y divide-slate-100 text-xs">
              {users.map((u) => (
                <div key={u.id} className="py-2 flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <span className="font-semibold text-slate-800">{u.username}</span>{" "}
                    {u.first_name && (
                      <span className="text-[11px] text-slate-600 font-medium">({u.first_name}) </span>
                    )}
                    <span className="text-[11px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                      {u.is_superuser ? "SUPER ADMIN" : u.role === "REPORT_VIEWER" ? "Reports Only" : u.role}
                    </span>
                    {u.assigned_divisions?.length > 0 && (
                      <span className="ml-1 text-[11px] px-1.5 py-0.5 rounded bg-blue-50 text-blue-800 font-medium">
                        {u.assigned_divisions.map((d) => `${d.class_name} ${d.name}`).join(", ")}
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    {!u.is_superuser && u.role === "TEACHER" && studentClasses.some((c) => (c.divisions || []).length > 0) && (
                      <select
                        value={u.assigned_divisions?.[0]?.id || ""}
                        onChange={(e) => updateTeacherDivision(u, e.target.value)}
                        className="px-1.5 py-0.5 rounded border border-blue-200 bg-blue-50 text-[11px] font-medium text-blue-900"
                        title="Change assigned class & division"
                      >
                        <option value="">Assign Class...</option>
                        {studentClasses.flatMap((c) =>
                          (c.divisions || []).map((d) => (
                            <option key={d.id} value={d.id}>
                              {c.name} {d.name}
                            </option>
                          ))
                        )}
                      </select>
                    )}
                    <span className={u.is_active ? "text-emerald-700 font-medium" : "text-slate-400"}>
                      {u.is_active ? "Active" : "Disabled"}
                    </span>
                    {!u.is_superuser && (
                      <>
                        <button
                          type="button"
                          onClick={() => toggleUserActive(u)}
                          className="px-2 py-0.5 rounded border border-slate-200 hover:bg-slate-50 text-[11px]"
                        >
                          {u.is_active ? "Disable" : "Enable"}
                        </button>
                        <button
                          type="button"
                          onClick={() => deleteUser(u)}
                          className="text-red-600 hover:text-red-800 p-0.5"
                          title="Remove user"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
            <h4 className="text-sm font-bold text-slate-900">Security Audit Trail</h4>
            <div className="divide-y divide-slate-100 max-h-64 overflow-y-auto text-xs">
              {auditLogs.map((a) => (
                <div key={a.id} className="py-2">
                  <div className="font-semibold text-slate-800">
                    [{a.action}] {a.actor_username}
                  </div>
                  <div className="text-slate-600">{a.summary}</div>
                  <div className="text-[10px] text-slate-400">
                    {new Date(a.created_at).toLocaleString()} · IP {a.ip_address || "local"}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Class-Wise Teacher Assignments & Sample Logins (Admin Only) */}
      {userRole === "ADMIN" && studentClasses.some((c) => (c.divisions || []).length > 0) && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h4 className="text-sm font-bold text-slate-900">
                Class-Wise Teacher Logins (Assign Who Is Class Teacher, Username &amp; Password)
              </h4>
              <p className="text-xs text-slate-500">
                Teachers sign in at <code className="bg-slate-100 px-1">/teacher-login</code> on mobile and see only their assigned class.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <input
                type="text"
                value={samplePwd}
                onChange={(e) => setSamplePwd(e.target.value)}
                placeholder="Default PIN (min 4)"
                className="w-28 px-2.5 py-1.5 rounded-lg border border-slate-300 font-mono"
                title="Default passcode for newly generated sample class logins"
              />
              <button
                type="button"
                disabled={classBulkBusy}
                onClick={generateAllSampleClassLogins}
                className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white font-semibold"
              >
                {classBulkBusy ? "Generating..." : "Auto-Create Unassigned Class Logins"}
              </button>
            </div>
          </div>

          <div className="overflow-x-auto border border-slate-200 rounded-xl">
            <table className="w-full text-xs border-collapse">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                <tr>
                  <th className="text-left px-3 py-2 font-semibold">Class &amp; Division</th>
                  <th className="text-left px-2.5 py-2 font-semibold">Who Is Class Teacher</th>
                  <th className="text-left px-2.5 py-2 font-semibold">WhatsApp Phone</th>
                  <th className="text-left px-2.5 py-2 font-semibold">Login Username</th>
                  <th className="text-left px-2.5 py-2 font-semibold">Passcode / Password</th>
                  <th className="text-right px-3 py-2 font-semibold">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {studentClasses.flatMap((c) =>
                  (c.divisions || []).map((d) => {
                    const draft = classDrafts[d.id] || {};
                    const tName = draft.teacher_name !== undefined ? draft.teacher_name : d.class_teacher_name || "";
                    const tPhone = draft.phone_number !== undefined ? draft.phone_number : d.class_teacher_phone || "";
                    const uName =
                      draft.username !== undefined
                        ? draft.username
                        : d.class_teacher_username || suggestDivisionUsername(c.name, d.name);
                    const pwd = draft.password || "";
                    const isAssigned = Boolean(d.class_teacher_username);
                    const matchedUser = users.find((u) => u.username === d.class_teacher_username);
                    const tLog = matchedUser?.last_login_log;
                    return (
                      <tr key={d.id} className="hover:bg-slate-50">
                        <td className="px-3 py-2 font-semibold text-slate-900 whitespace-nowrap">
                          <div>
                            {c.name} · {d.name}
                            {isAssigned ? (
                              <span className="ml-1.5 px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 text-[10px]">
                                Active
                              </span>
                            ) : (
                              <span className="ml-1.5 px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 text-[10px]">
                                Not Set
                              </span>
                            )}
                          </div>
                          {tLog?.logged_in_at && (
                            <div className="text-[10px] font-normal text-blue-700 mt-0.5">
                              {tLog.status === "LOGGED_OUT" ? "Signed out" : "Last login"}:{" "}
                              {new Date(tLog.logged_in_at).toLocaleString([], {
                                day: "2-digit",
                                month: "short",
                                hour: "2-digit",
                                minute: "2-digit",
                              })}
                              {tLog.device_label ? ` (${tLog.device_label})` : ""}
                            </div>
                          )}
                        </td>
                        <td className="px-2.5 py-1.5">
                          <div className="flex gap-1 min-w-[200px]">
                            <select
                              value={employees.some((e) => e.full_name === tName) ? tName : ""}
                              onChange={(e) => {
                                const val = e.target.value;
                                const empObj = employees.find((emp) => emp.full_name === val);
                                setClassDrafts((prev) => ({
                                  ...prev,
                                  [d.id]: {
                                    ...prev[d.id],
                                    teacher_name: val,
                                    ...(empObj?.phone_number ? { phone_number: empObj.phone_number } : {}),
                                  },
                                }));
                              }}
                              className="w-36 px-2 py-1 rounded border border-slate-200 bg-white"
                            >
                              <option value="">Pick Staff...</option>
                              {employees
                                .filter((emp) => emp.is_active !== false)
                                .map((emp) => (
                                  <option key={emp.id} value={emp.full_name}>
                                    {emp.full_name}
                                  </option>
                                ))}
                            </select>
                            <input
                              type="text"
                              value={tName}
                              placeholder="Teacher name"
                              onChange={(e) =>
                                setClassDrafts((prev) => ({
                                  ...prev,
                                  [d.id]: { ...prev[d.id], teacher_name: e.target.value },
                                }))
                              }
                              className="flex-1 min-w-[110px] px-2 py-1 rounded border border-slate-200"
                            />
                          </div>
                        </td>
                        <td className="px-2.5 py-1.5">
                          <input
                            type="text"
                            value={tPhone}
                            placeholder="10-digit WA"
                            onChange={(e) =>
                              setClassDrafts((prev) => ({
                                ...prev,
                                [d.id]: { ...prev[d.id], phone_number: e.target.value },
                              }))
                            }
                            className="w-28 px-2 py-1 rounded border border-slate-200 font-mono"
                          />
                        </td>
                        <td className="px-2.5 py-1.5">
                          <input
                            type="text"
                            value={uName}
                            onChange={(e) =>
                              setClassDrafts((prev) => ({
                                ...prev,
                                [d.id]: { ...prev[d.id], username: e.target.value },
                              }))
                            }
                            className="w-28 px-2 py-1 rounded border border-slate-200 font-mono"
                          />
                        </td>
                        <td className="px-2.5 py-1.5">
                          <input
                            type="text"
                            value={pwd}
                            placeholder={isAssigned ? "New PIN (optional)" : "Passcode (min 4)"}
                            onChange={(e) =>
                              setClassDrafts((prev) => ({
                                ...prev,
                                [d.id]: { ...prev[d.id], password: e.target.value },
                              }))
                            }
                            className="w-32 px-2 py-1 rounded border border-slate-200 font-mono"
                          />
                        </td>
                        <td className="px-3 py-1.5 text-right">
                          <button
                            type="button"
                            onClick={() => saveClassTeacherRow(c, d)}
                            className="px-2.5 py-1 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-semibold"
                          >
                            {isAssigned ? "Update" : "Set Login"}
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
