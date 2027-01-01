import React, { useEffect, useMemo, useState } from "react";
import {
  CalendarCheck,
  Check,
  CheckCircle2,
  Clock,
  ClockAlert,
  Copy,
  MessageCircle,
  Pencil,
  RefreshCw,
  Save,
  Search,
  Send,
  Users,
  XCircle,
} from "lucide-react";
import { studentsApi } from "../../api/storeClient";
import StudentAvatar from "../../components/StudentAvatar";

function formatClassDiv(clsName, divName) {
  if (!clsName) return divName || "—";
  if (!divName) return clsName;
  if (divName.toUpperCase().startsWith(clsName.toUpperCase())) return divName;
  return `${clsName} - ${divName}`;
}

function formatLoginShort(iso) {
  if (!iso) return "";
  try {
    const d = new Date(iso);
    const now = new Date();
    const sameDay =
      d.getFullYear() === now.getFullYear() &&
      d.getMonth() === now.getMonth() &&
      d.getDate() === now.getDate();
    const tStr = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    if (sameDay) return `Today ${tStr}`;
    return `${d.toLocaleDateString([], { day: "2-digit", month: "short" })} ${tStr}`;
  } catch {
    return iso;
  }
}

export default function StudentAttendancePage({ userRole }) {
  const isTeacher = userRole === "TEACHER";
  const canMark = ["ADMIN", "TEACHER"].includes(userRole);
  const todayIso = new Date().toLocaleDateString("en-CA");
  const [date, setDate] = useState(todayIso);
  const [classes, setClasses] = useState([]);
  const [classId, setClassId] = useState("");
  const [divisionId, setDivisionId] = useState("");
  const [search, setSearch] = useState("");
  const [rows, setRows] = useState([]);
  const [queueWa, setQueueWa] = useState(false);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [activeTab, setActiveTab] = useState("register"); // register | absentees
  const [absentRows, setAbsentRows] = useState([]);
  const [absentLoading, setAbsentLoading] = useState(false);
  const [absentClassFilter, setAbsentClassFilter] = useState("");
  const [sendingWaId, setSendingWaId] = useState("");
  const [cloudSyncing, setCloudSyncing] = useState(false);
  const [waCheckReport, setWaCheckReport] = useState(null);
  const [waChecking, setWaChecking] = useState(false);
  const [fixPhoneDrafts, setFixPhoneDrafts] = useState({});
  const [savingFixId, setSavingFixId] = useState("");
  const [confirmData, setConfirmData] = useState(null);
  const [showConfirmPanel, setShowConfirmPanel] = useState(true);
  const [teacherPhoneDrafts, setTeacherPhoneDrafts] = useState({});
  const [teacherNameDrafts, setTeacherNameDrafts] = useState({});
  const [allConfirmPhone, setAllConfirmPhone] = useState("");
  const [sendingConfirmKey, setSendingConfirmKey] = useState("");
  const [copiedConfirmKey, setCopiedConfirmKey] = useState("");
  const [staffEmployees, setStaffEmployees] = useState([]);
  const [assignDrafts, setAssignDrafts] = useState({});
  const [savingAssignId, setSavingAssignId] = useState("");
  const [teacherConfirmOpen, setTeacherConfirmOpen] = useState(false);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [clearingAtt, setClearingAtt] = useState(false);
  const [showClassBoard, setShowClassBoard] = useState(true);
  const [classBoardView, setClassBoardView] = useState("cards"); // cards | table
  const [classBoardFilter, setClassBoardFilter] = useState("ALL"); // ALL | MARKED | NOT_MARKED

  const refreshClasses = () =>
    studentsApi.classes().then((cls) => {
      const list = cls || [];
      setClasses(list);
      return list;
    });

  useEffect(() => {
    refreshClasses().then((list) => {
      if (!isTeacher) {
        setClassId((prev) => prev || "ALL");
      } else if (list.length && !classId) {
        setClassId(list[0].id);
        if (list[0].divisions?.length === 1) {
          setDivisionId(list[0].divisions[0].id);
        }
      }
    });
    if (!isTeacher) {
      studentsApi
        .staffList()
        .then((res) => setStaffEmployees((res?.results || res || []).filter((e) => e.is_active !== false)))
        .catch(() => {});
    }
  }, []);

  const activeDate = isTeacher ? todayIso : date;

  const loadList = () => {
    if (!classId) return;
    setLoading(true);
    studentsApi
      .attendanceList({
        date: activeDate,
        class_id: classId === "ALL" ? "" : classId,
        division_id: classId === "ALL" ? "" : divisionId,
      })
      .then((res) =>
        setRows(
          (res.rows || []).map((r) => ({
            ...r,
            draftStatus:
              r.status === "UNMARKED"
                ? ""
                : isTeacher && !["PRESENT", "ABSENT", "LATE"].includes(r.status)
                ? ""
                : r.status,
            draftRemarks: isTeacher ? "" : r.remarks || "",
          }))
        )
      )
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (classId) {
      setPage(1);
      loadList();
    }
  }, [activeDate, classId, divisionId]);

  const loadAbsentees = async (syncCloud = false) => {
    if (isTeacher) return;
    setAbsentLoading(true);
    try {
      const [res, confRes] = await Promise.all([
        studentsApi.absentees({
          date: activeDate,
          class_id: absentClassFilter,
          sync: syncCloud ? "1" : "",
        }),
        studentsApi
          .teacherConfirmList({
            date: activeDate,
            class_id: absentClassFilter,
          })
          .catch(() => null),
      ]);
      setAbsentRows(res.rows || []);
      if (confRes) {
        setConfirmData(confRes);
        setTeacherPhoneDrafts((prev) => {
          const next = { ...prev };
          for (const g of confRes.groups || []) {
            if (!next[g.group_key] && g.teacher_phone) {
              next[g.group_key] = g.teacher_phone;
            }
          }
          return next;
        });
      }
    } catch {
      // ignore
    } finally {
      setAbsentLoading(false);
    }
  };

  const handleCopyConfirmText = async (key, text) => {
    try {
      await navigator.clipboard.writeText(text || "");
      setCopiedConfirmKey(key);
      setTimeout(() => setCopiedConfirmKey(""), 2000);
    } catch {
      alert("Copy failed. Please select and copy manually.");
    }
  };

  const handleSendTeacherConfirm = async ({ key, phone, recipientName, message, divisionId: divId }) => {
    const cleanPhone = (phone || "").trim();
    if (!cleanPhone) {
      alert("Select a teacher or enter a 10-digit WhatsApp number first.");
      return;
    }
    setSendingConfirmKey(key);
    setMsg("");
    try {
      const res = await studentsApi.sendTeacherConfirmWhatsApp({
        date: activeDate,
        phone: cleanPhone,
        recipient_name: recipientName || "Class Teacher",
        message,
        division_id: divId || "",
        save_teacher_phone: true,
      });
      setMsg(`Confirmation list sent on WhatsApp to ${res.recipient_name} (${res.wa_phone}).`);
    } catch (err) {
      alert(err.message);
    } finally {
      setSendingConfirmKey("");
    }
  };

  const handleClearTeacherLoginLogs = async () => {
    if (!window.confirm("Clear all temporary Class Teacher last-login logs?")) return;
    setMsg("");
    try {
      await studentsApi.clearTeacherLoginLogs();
      await loadAbsentees();
      setMsg("Cleared temporary Class Teacher last-login logs.");
    } catch (err) {
      alert(err.message || "Failed to clear login logs.");
    }
  };

  const handleSendAllAssignedTeachers = async () => {
    const targets = (confirmData?.groups || [])
      .map((grp) => ({
        grp,
        phone: (teacherPhoneDrafts[grp.group_key] ?? grp.teacher_phone ?? "").trim(),
        name: teacherNameDrafts[grp.group_key] ?? (grp.teacher_name || `${grp.class_label} Teacher`),
      }))
      .filter((t) => Boolean(t.phone));
    if (targets.length === 0) {
      alert("No assigned teacher WhatsApp numbers found. Assign numbers under 'Assign Class Teachers' first.");
      return;
    }
    if (
      !window.confirm(
        `Send each class absent confirmation list via WhatsApp to its assigned Class Teacher (${targets.length} class(es))?`
      )
    ) {
      return;
    }
    setSendingConfirmKey("ALL_ASSIGNED");
    setMsg("");
    let sent = 0;
    let failed = 0;
    try {
      for (const item of targets) {
        try {
          await studentsApi.sendTeacherConfirmWhatsApp({
            date: activeDate,
            phone: item.phone,
            recipient_name: item.name,
            message: item.grp.message,
            division_id: item.grp.division_id || "",
            save_teacher_phone: true,
          });
          sent += 1;
        } catch {
          failed += 1;
        }
      }
      setMsg(`Sent class absent confirmation lists: ${sent} sent${failed ? `, ${failed} failed` : ""}.`);
    } finally {
      setSendingConfirmKey("");
    }
  };

  const handleSendAllNotEnteredReminders = async () => {
    const targets = (confirmData?.not_entered_classes || []).filter((c) => Boolean(c.teacher_phone));
    if (targets.length === 0) {
      alert("No assigned teacher WhatsApp numbers found for Not Entered classes.");
      return;
    }
    if (
      !window.confirm(
        `Send attendance reminder via WhatsApp to ${targets.length} Not-Entered Class Teacher(s)?`
      )
    ) {
      return;
    }
    setSendingConfirmKey("ALL_REMINDERS");
    setMsg("");
    let sent = 0;
    let failed = 0;
    try {
      for (const item of targets) {
        try {
          await studentsApi.sendTeacherConfirmWhatsApp({
            date: activeDate,
            phone: item.teacher_phone,
            recipient_name: item.teacher_name || `${item.class_label} Teacher`,
            message: item.reminder_message,
            division_id: item.division_id,
            save_teacher_phone: false,
          });
          sent += 1;
        } catch {
          failed += 1;
        }
      }
      setMsg(`Sent attendance reminders: ${sent} sent${failed ? `, ${failed} failed` : ""}.`);
    } finally {
      setSendingConfirmKey("");
    }
  };

  const handleClearAttendance = async () => {
    const scopeLabel =
      classId === "ALL"
        ? "ALL CLASSES"
        : formatClassDiv(
            clsObj?.name,
            clsObj?.divisions?.find((d) => d.id === divisionId)?.name
          );
    if (
      !window.confirm(
        `Reset attendance on ${activeDate} for ${scopeLabel} back to "Not Entered" (clears local & Supabase marks so teachers/admin can re-enter)?`
      )
    ) {
      return;
    }
    setClearingAtt(true);
    setMsg("");
    try {
      const res = await studentsApi.clearAttendance({
        date: activeDate,
        class_id: classId === "ALL" ? "" : classId,
        division_id: classId === "ALL" ? "" : divisionId,
      });
      setMsg(`Reset ${res.cleared_count} mark(s) back to Not Entered for ${scopeLabel}.`);
      await Promise.all([loadList(), loadAbsentees(false)]);
    } catch (err) {
      alert(err.message);
    } finally {
      setClearingAtt(false);
    }
  };

  const handleSaveClassTeacherAssign = async (cls, div) => {
    const draft = assignDrafts[div.id] || {};
    const teacherName = draft.teacher_name !== undefined ? draft.teacher_name : div.class_teacher_name || "";
    const phoneNumber = draft.phone_number !== undefined ? draft.phone_number : div.class_teacher_phone || "";
    const username = draft.username !== undefined ? draft.username : div.class_teacher_username || "";
    const password = draft.password || "";
    setSavingAssignId(div.id);
    setMsg("");
    try {
      const res = await studentsApi.assignClassTeacher({
        action: "upsert_one",
        division_id: div.id,
        teacher_name: teacherName,
        phone_number: phoneNumber,
        username,
        password,
        allow_default_password: true,
      });
      setAssignDrafts((prev) => {
        const next = { ...prev };
        delete next[div.id];
        return next;
      });
      setTeacherPhoneDrafts((prev) => ({ ...prev, [div.id]: res.phone_number || "" }));
      setTeacherNameDrafts((prev) => ({ ...prev, [div.id]: res.teacher_name || "" }));
      await Promise.all([refreshClasses(), loadAbsentees(false)]);
      setMsg(
        `Assigned ${formatClassDiv(cls.name, div.name)} -> ${res.teacher_name || res.username}${res.phone_number ? ` (${res.phone_number})` : ""}.`
      );
    } catch (err) {
      alert(err.message);
    } finally {
      setSavingAssignId("");
    }
  };

  const handleSaveAllChangedTeachers = async () => {
    const changedIds = Object.keys(assignDrafts);
    if (changedIds.length === 0) return;
    setSavingAssignId("ALL");
    setMsg("");
    let saved = 0;
    try {
      for (const cls of classes) {
        for (const div of cls.divisions || []) {
          if (!assignDrafts[div.id]) continue;
          const draft = assignDrafts[div.id];
          await studentsApi.assignClassTeacher({
            action: "upsert_one",
            division_id: div.id,
            teacher_name: draft.teacher_name !== undefined ? draft.teacher_name : div.class_teacher_name || "",
            phone_number: draft.phone_number !== undefined ? draft.phone_number : div.class_teacher_phone || "",
            username: draft.username !== undefined ? draft.username : div.class_teacher_username || "",
            password: draft.password || "",
            allow_default_password: true,
          });
          saved += 1;
        }
      }
      setAssignDrafts({});
      await Promise.all([refreshClasses(), loadAbsentees(false)]);
      setMsg(`Saved class teacher assignments for ${saved} class(es).`);
    } catch (err) {
      alert(err.message);
    } finally {
      setSavingAssignId("");
    }
  };

  useEffect(() => {
    if (!isTeacher) {
      loadAbsentees(false);
    }
  }, [activeDate, absentClassFilter, isTeacher]);

  // 1-minute live auto-refresh from local & Supabase on Admin/Principal PC
  useEffect(() => {
    if (isTeacher) return undefined;
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") {
        loadAbsentees(true);
        if (classId) loadList();
      }
    }, 60000);
    return () => clearInterval(timer);
  }, [isTeacher, activeDate, absentClassFilter, classId, divisionId]);

  const handleManualSyncNow = async () => {
    setCloudSyncing(true);
    setMsg("");
    try {
      const res = await studentsApi.syncAttendanceCloud();
      await loadAbsentees(false);
      if (classId) loadList();
      if (res?.skipped) {
        setMsg("Refreshed local attendance & absentees.");
      } else {
        setMsg(
          `Live Supabase sync complete: pulled ${res?.pulled || 0}, pushed ${res?.pushed || 0} student attendance update(s).`
        );
      }
    } catch (err) {
      alert(err.message);
    } finally {
      setCloudSyncing(false);
    }
  };

  const handleSendAbsentWhatsApp = async (studentIds = null) => {
    const key = studentIds && studentIds.length === 1 ? studentIds[0] : "ALL";
    if (
      key === "ALL" &&
      !window.confirm("Send WhatsApp absence alert from this PC to all pending absent students?")
    ) {
      return;
    }
    setSendingWaId(key);
    setMsg("");
    try {
      const res = await studentsApi.sendAbsentWhatsApp({
        date: activeDate,
        student_ids: studentIds || [],
      });
      setMsg(
        `WhatsApp sent: ${res.sent_count}, Failed: ${res.failed_count}, Skipped: ${res.skipped_count}.`
      );
      await loadAbsentees(false);
      if (classId) loadList();
    } catch (err) {
      alert(err.message);
    } finally {
      setSendingWaId("");
    }
  };

  const handleCheckWhatsAppNumbers = async (verifyBridge = false) => {
    setWaChecking(true);
    try {
      const res = await studentsApi.checkWhatsAppNumbers(verifyBridge);
      setWaCheckReport(res);
    } catch (err) {
      alert(err.message);
    } finally {
      setWaChecking(false);
    }
  };

  const handleFixStudentPhone = async (studentId) => {
    const val = (fixPhoneDrafts[studentId] || "").trim();
    if (!val) return;
    setSavingFixId(studentId);
    try {
      await studentsApi.update(studentId, { whatsapp_number: val });
      setMsg("Updated student WhatsApp number.");
      await handleCheckWhatsAppNumbers(false);
      loadList();
    } catch (err) {
      alert(err.message);
    } finally {
      setSavingFixId("");
    }
  };

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    return rows.filter((r) => {
      if (!isTeacher && statusFilter !== "ALL") {
        if (statusFilter === "UNMARKED" && r.draftStatus !== "") return false;
        if (statusFilter !== "UNMARKED" && r.draftStatus !== statusFilter) return false;
      }
      if (!q) return true;
      return (
        (r.full_name || "").toLowerCase().includes(q) ||
        (r.admission_number || "").toLowerCase().includes(q) ||
        (r.roll_number || "").toLowerCase().includes(q)
      );
    });
  }, [rows, search, statusFilter, isTeacher]);

  useEffect(() => {
    setPage(1);
  }, [search, statusFilter, pageSize]);

  const totalPages = useMemo(() => {
    if (pageSize <= 0 || filteredRows.length === 0) return 1;
    return Math.max(1, Math.ceil(filteredRows.length / pageSize));
  }, [filteredRows.length, pageSize]);

  const paginatedRows = useMemo(() => {
    if (pageSize <= 0) return filteredRows;
    const start = (page - 1) * pageSize;
    return filteredRows.slice(start, start + pageSize);
  }, [filteredRows, page, pageSize]);

  const summary = useMemo(() => {
    const counts = { total: rows.length, PRESENT: 0, ABSENT: 0, LEAVE: 0, LATE: 0 };
    for (const r of rows) {
      if (counts[r.draftStatus] !== undefined) counts[r.draftStatus] += 1;
    }
    const marked = counts.PRESENT + counts.ABSENT + counts.LEAVE + counts.LATE;
    const unmarked = Math.max(0, rows.length - marked);
    const pct = (n) => (rows.length > 0 ? `${((n / rows.length) * 100).toFixed(1)}%` : "0.0%");
    return { ...counts, marked, unmarked, pct };
  }, [rows]);

  const setRowStatus = (studentId, status) => {
    setRows((prev) =>
      prev.map((row) =>
        row.student_id === studentId
          ? { ...row, draftStatus: isTeacher && row.draftStatus === status ? "" : status }
          : row
      )
    );
  };

  const setRowRemarks = (studentId, remarks) => {
    setRows((prev) =>
      prev.map((row) => (row.student_id === studentId ? { ...row, draftRemarks: remarks } : row))
    );
  };

  const markAllPresent = () => {
    setRows((prev) => prev.map((row) => ({ ...row, draftStatus: "PRESENT" })));
  };

  const teacherAbsentRows = useMemo(
    () => rows.filter((r) => r.draftStatus === "ABSENT"),
    [rows]
  );

  const teacherLateRows = useMemo(
    () => rows.filter((r) => r.draftStatus === "LATE"),
    [rows]
  );

  const teacherPresentCount = Math.max(0, rows.length - teacherAbsentRows.length - teacherLateRows.length);

  const formattedActiveDate = useMemo(() => {
    try {
      const dt = new Date(`${activeDate}T00:00:00`);
      if (Number.isNaN(dt.getTime())) return activeDate;
      return dt.toLocaleDateString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        weekday: "short",
      });
    } catch {
      return activeDate;
    }
  }, [activeDate]);

  const handleSave = async () => {
    if (isTeacher) {
      if (rows.length === 0) return;
      setTeacherConfirmOpen(true);
      return;
    }
    const entriesToSave = rows
      .filter((r) => ["PRESENT", "ABSENT", "LEAVE", "LATE"].includes(r.draftStatus))
      .map((r) => ({
        student_id: r.student_id,
        status: r.draftStatus,
        remarks: r.draftRemarks,
      }));
    if (entriesToSave.length === 0) {
      alert("Select Present or Absent for at least one student first.");
      return;
    }
    setSaving(true);
    setMsg("");
    try {
      const res = await studentsApi.markAttendance({
        date: activeDate,
        queue_absent_whatsapp: queueWa,
        entries: entriesToSave,
      });
      setMsg(
        `Saved attendance for ${res.saved_count} students · WhatsApp absence alerts queued: ${res.whatsapp_queued_count}.`
      );
      loadList();
      loadAbsentees(false);
    } catch (err) {
      alert(err.message);
    } finally {
      setSaving(false);
    }
  };

  const confirmAndSaveTeacherAttendance = async () => {
    if (rows.length === 0) return;
    const entriesToSave = rows.map((r) => ({
      student_id: r.student_id,
      status:
        r.draftStatus === "ABSENT"
          ? "ABSENT"
          : r.draftStatus === "LATE"
          ? "LATE"
          : "PRESENT",
      remarks: "",
    }));
    const absentCount = entriesToSave.filter((e) => e.status === "ABSENT").length;
    const lateCount = entriesToSave.filter((e) => e.status === "LATE").length;
    const presentCount = entriesToSave.length - absentCount - lateCount;
    setSaving(true);
    setMsg("");
    try {
      await studentsApi.markAttendance({
        date: activeDate,
        queue_absent_whatsapp: false,
        entries: entriesToSave,
      });
      setTeacherConfirmOpen(false);
      setMsg(
        `Saved live (${formattedActiveDate})! Present: ${presentCount} · Absent: ${absentCount}${
          lateCount ? ` · Late: ${lateCount}` : ""
        }`
      );
      loadList();
    } catch (err) {
      alert(err.message);
    } finally {
      setSaving(false);
    }
  };

  const clsObj = classes.find((c) => c.id === classId);
  const singleAssignedClass = isTeacher && classes.length === 1 && (clsObj?.divisions?.length || 0) <= 1;
  const assignedLabel = clsObj
    ? formatClassDiv(
        clsObj.name,
        clsObj.divisions?.find((d) => d.id === divisionId)?.name || clsObj.divisions?.[0]?.name
      )
    : "No Assigned Class";

  const startNum = filteredRows.length === 0 ? 0 : pageSize <= 0 ? 1 : (page - 1) * pageSize + 1;
  const endNum = pageSize <= 0 ? filteredRows.length : Math.min(filteredRows.length, page * pageSize);

  return (
    <div className="space-y-4 pb-24 sm:pb-6">
      {msg && (
        <div className="px-4 py-2.5 bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs sm:text-sm font-semibold flex items-center gap-2 rounded-xl shadow-2xs">
          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
          <span>{msg}</span>
        </div>
      )}

      {/* Top Section Title (hidden in clean Teacher view) */}
      {!isTeacher && (
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-blue-600 text-white flex items-center justify-center shadow-xs shrink-0">
            <CalendarCheck className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-lg sm:text-xl font-bold text-slate-900 leading-tight">
              {isTeacher ? `${assignedLabel} · Daily Attendance` : "Student Attendance"}
            </h1>
            <p className="text-xs text-slate-500">
              {isTeacher
                ? `Today (${todayIso}) · Mark Present or Absent for your class`
                : "Live synced every 1 min with Supabase · Review Absentees and click Send Message manually on this PC"}
            </p>
          </div>
        </div>

        {!isTeacher && (
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex bg-white border border-slate-200 rounded-xl p-1 shadow-2xs text-xs font-semibold">
              <button
                type="button"
                onClick={() => setActiveTab("register")}
                className={`px-3 py-1.5 rounded-lg transition-colors ${
                  activeTab === "register" ? "bg-blue-600 text-white" : "text-slate-600 hover:bg-slate-50"
                }`}
              >
                Class Register
              </button>
              <button
                type="button"
                onClick={() => {
                  setActiveTab("absentees");
                  loadAbsentees(true);
                }}
                className={`px-3 py-1.5 rounded-lg inline-flex items-center gap-1.5 transition-colors ${
                  activeTab === "absentees" ? "bg-red-600 text-white" : "text-slate-600 hover:bg-slate-50"
                }`}
              >
                <span>Absent List &amp; Send WhatsApp</span>
                <span
                  className={`px-1.5 py-0.5 rounded-full text-[10px] font-bold ${
                    activeTab === "absentees" ? "bg-white/20 text-white" : "bg-red-50 text-red-700"
                  }`}
                >
                  {absentRows.length}
                </span>
              </button>
              {userRole === "ADMIN" && (
                <button
                  type="button"
                  onClick={() => setActiveTab("teachers")}
                  className={`px-3 py-1.5 rounded-lg inline-flex items-center gap-1.5 transition-colors ${
                    activeTab === "teachers" ? "bg-indigo-600 text-white" : "text-slate-600 hover:bg-slate-50"
                  }`}
                >
                  <Users className="w-3.5 h-3.5" />
                  <span>Assign Class Teachers</span>
                </button>
              )}
            </div>
            <button
              type="button"
              disabled={cloudSyncing}
              onClick={handleManualSyncNow}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 shadow-2xs"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${cloudSyncing ? "animate-spin" : ""}`} />
              <span>{cloudSyncing ? "Syncing..." : "Sync Supabase Now"}</span>
            </button>
            {userRole === "ADMIN" && (
              <button
                type="button"
                disabled={waChecking}
                onClick={() => handleCheckWhatsAppNumbers(true)}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-emerald-200 bg-emerald-50 hover:bg-emerald-100 text-xs font-semibold text-emerald-800 shadow-2xs"
              >
                <MessageCircle className="w-3.5 h-3.5" />
                <span>{waChecking ? "Checking WA..." : "Check WA Numbers"}</span>
              </button>
            )}
          </div>
        )}
      </div>
      )}

      {!isTeacher && waCheckReport && (
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-2xs space-y-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-bold text-slate-900">
              Student WhatsApp Number Check ({waCheckReport.valid_format_count}/{waCheckReport.total} Valid Format
              {waCheckReport.bridge_checked
                ? ` · ${waCheckReport.not_on_whatsapp_count} Not on WhatsApp`
                : ""})
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {waCheckReport.combined_message && (
                <button
                  type="button"
                  onClick={() => handleCopyConfirmText("WA_ALL", waCheckReport.combined_message)}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-800 font-semibold"
                >
                  <Copy className="w-3 h-3" />
                  {copiedConfirmKey === "WA_ALL" ? "Copied All!" : "Copy All Classes"}
                </button>
              )}
              {userRole === "ADMIN" && (waCheckReport.class_groups || []).some((g) => g.teacher_phone) && (
                <button
                  type="button"
                  disabled={sendingConfirmKey !== ""}
                  onClick={async () => {
                    const targets = (waCheckReport.class_groups || []).filter((g) => g.teacher_phone);
                    if (
                      !window.confirm(
                        `Send each class WhatsApp Number Correction list to its assigned Class Teacher (${targets.length} class(es))?`
                      )
                    ) {
                      return;
                    }
                    setSendingConfirmKey("WA_FIX_ALL");
                    let sent = 0;
                    let failed = 0;
                    try {
                      for (const g of targets) {
                        try {
                          await studentsApi.sendTeacherConfirmWhatsApp({
                            date: activeDate,
                            phone: g.teacher_phone,
                            recipient_name: g.teacher_name || g.class_label,
                            message: g.message,
                            division_id: g.division_id,
                            save_teacher_phone: false,
                          });
                          sent += 1;
                        } catch {
                          failed += 1;
                        }
                      }
                      setMsg(
                        `Sent WhatsApp correction lists to Class Teachers: ${sent} sent${
                          failed ? `, ${failed} failed` : ""
                        }.`
                      );
                    } finally {
                      setSendingConfirmKey("");
                    }
                  }}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white font-semibold"
                >
                  <Send className="w-3 h-3" />
                  {sendingConfirmKey === "WA_FIX_ALL"
                    ? "Sending..."
                    : `Send Each Class to Teacher (${
                        (waCheckReport.class_groups || []).filter((g) => g.teacher_phone).length
                      })`}
                </button>
              )}
              <button
                type="button"
                onClick={() => setWaCheckReport(null)}
                className="text-slate-500 hover:text-slate-800 font-semibold"
              >
                Close
              </button>
            </div>
          </div>
          {waCheckReport.bridge_error && (
            <div className="px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-amber-800">
              Live WhatsApp registration check skipped ({waCheckReport.bridge_error}). Format audit still completed.
            </div>
          )}
          {waCheckReport.issues?.length === 0 ? (
            <div className="px-3 py-2 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 font-semibold">
              All {waCheckReport.total} student WhatsApp numbers look valid!
            </div>
          ) : (
            <div className="space-y-3">
              {(waCheckReport.class_groups || []).length > 0 && (
                <div className="grid gap-2.5 md:grid-cols-2 max-h-96 overflow-y-auto pr-1">
                  {waCheckReport.class_groups.map((grp) => (
                    <div key={grp.group_key} className="border border-amber-200 bg-amber-50/40 rounded-lg p-2.5 space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-1.5">
                        <div>
                          <div className="font-bold text-slate-900">
                            {grp.class_label} · <span className="text-rose-700">{grp.issues.length} issue(s)</span>
                          </div>
                          <div className="text-[11px] text-slate-600">
                            Class Teacher: {grp.teacher_name || "Unassigned"}{" "}
                            {grp.teacher_phone ? `(${grp.teacher_phone})` : ""}
                          </div>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => handleCopyConfirmText(`WA_${grp.group_key}`, grp.message)}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-white border border-slate-200 hover:bg-slate-50 font-semibold"
                          >
                            <Copy className="w-3 h-3" />
                            {copiedConfirmKey === `WA_${grp.group_key}` ? "Copied!" : "Copy"}
                          </button>
                          {userRole === "ADMIN" && (
                            <button
                              type="button"
                              disabled={sendingConfirmKey !== "" || !grp.teacher_phone}
                              onClick={() =>
                                handleSendTeacherConfirm({
                                  key: `WA_${grp.group_key}`,
                                  phone: grp.teacher_phone,
                                  recipientName: grp.teacher_name || grp.class_label,
                                  message: grp.message,
                                  divisionId: grp.division_id,
                                })
                              }
                              className="inline-flex items-center gap-1 px-2 py-1 rounded bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 text-white font-semibold"
                            >
                              <Send className="w-3 h-3" />
                              {sendingConfirmKey === `WA_${grp.group_key}` ? "..." : "Send"}
                            </button>
                          )}
                        </div>
                      </div>
                      <pre className="text-[11px] bg-white border border-amber-200/80 rounded p-2 whitespace-pre-wrap font-sans text-slate-800 max-h-36 overflow-y-auto">
                        {grp.message}
                      </pre>
                    </div>
                  ))}
                </div>
              )}

              <div className="divide-y divide-slate-100 border border-slate-200 rounded-lg max-h-64 overflow-y-auto">
              {waCheckReport.issues.map((iss) => (
                <div key={`${iss.student_id}_${iss.issue}`} className="px-3 py-2 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-bold text-slate-900">{iss.full_name}</span>{" "}
                    <span className="text-slate-500 font-mono">({iss.admission_number} · {iss.class_label})</span>
                    <div className="text-[11px] text-rose-700 font-medium">{iss.detail}</div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <input
                      type="text"
                      value={fixPhoneDrafts[iss.student_id] ?? iss.raw_phone}
                      onChange={(e) => setFixPhoneDrafts((p) => ({ ...p, [iss.student_id]: e.target.value }))}
                      placeholder="10-digit WhatsApp no."
                      className="px-2 py-1 border border-slate-300 rounded text-xs font-mono w-36"
                    />
                    <button
                      type="button"
                      disabled={savingFixId === iss.student_id}
                      onClick={() => handleFixStudentPhone(iss.student_id)}
                      className="px-2.5 py-1 rounded bg-blue-600 hover:bg-blue-700 text-white font-semibold"
                    >
                      {savingFixId === iss.student_id ? "Saving..." : "Save"}
                    </button>
                  </div>
                </div>
              ))}
              </div>
            </div>
          )}
        </div>
      )}

      {!isTeacher && activeTab === "teachers" ? (
        <div className="bg-white border border-slate-200/80 rounded-xl shadow-2xs p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Assign Class Teacher by Class &amp; Division</h2>
              <p className="text-xs text-slate-500">
                Select who teaches each class and their WhatsApp number so Absent Confirmation lists auto-fill cleanly.
              </p>
            </div>
            <button
              type="button"
              disabled={savingAssignId !== "" || Object.keys(assignDrafts).length === 0}
              onClick={handleSaveAllChangedTeachers}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-40 text-white text-xs font-bold shadow-xs"
            >
              <Save className="w-3.5 h-3.5" />
              {savingAssignId === "ALL"
                ? "Saving All..."
                : `Save Changed (${Object.keys(assignDrafts).length})`}
            </button>
          </div>

          <div className="overflow-x-auto border border-slate-200 rounded-xl">
            <table className="w-full text-xs border-collapse">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                <tr>
                  <th className="text-left px-3 py-2.5 font-semibold">Class &amp; Division</th>
                  <th className="text-left px-3 py-2.5 font-semibold">Select Staff Teacher</th>
                  <th className="text-left px-3 py-2.5 font-semibold">Teacher Name</th>
                  <th className="text-left px-3 py-2.5 font-semibold">Teacher WhatsApp</th>
                  <th className="text-left px-3 py-2.5 font-semibold">Login / PIN</th>
                  <th className="text-right px-3 py-2.5 font-semibold">Save</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {classes.flatMap((cls) =>
                  (cls.divisions || []).map((div) => {
                    const draft = assignDrafts[div.id] || {};
                    const tName = draft.teacher_name !== undefined ? draft.teacher_name : div.class_teacher_name || "";
                    const tPhone = draft.phone_number !== undefined ? draft.phone_number : div.class_teacher_phone || "";
                    const uName = draft.username !== undefined ? draft.username : div.class_teacher_username || "";
                    const pwd = draft.password || "";
                    const hasDraft = Boolean(assignDrafts[div.id]);
                    return (
                      <tr key={div.id} className={hasDraft ? "bg-indigo-50/40" : "hover:bg-slate-50"}>
                        <td className="px-3 py-2 font-bold text-slate-900 whitespace-nowrap">
                          {formatClassDiv(cls.name, div.name)}
                          {div.class_teacher_username ? (
                            <span className="ml-1.5 px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 text-[10px] font-semibold">
                              Assigned
                            </span>
                          ) : (
                            <span className="ml-1.5 px-1.5 py-0.5 rounded bg-amber-50 text-amber-700 text-[10px] font-semibold">
                              Unassigned
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-2">
                          <select
                            value={staffEmployees.some((e) => e.full_name === tName) ? tName : ""}
                            onChange={(e) => {
                              const val = e.target.value;
                              const empObj = staffEmployees.find((emp) => emp.full_name === val);
                              setAssignDrafts((prev) => ({
                                ...prev,
                                [div.id]: {
                                  ...prev[div.id],
                                  teacher_name: val,
                                  ...(empObj?.phone_number ? { phone_number: empObj.phone_number } : {}),
                                },
                              }));
                            }}
                            className="w-44 px-2 py-1.5 rounded-lg border border-slate-200 bg-white text-xs"
                          >
                            <option value="">Pick Staff Teacher...</option>
                            {staffEmployees.map((emp) => (
                              <option key={emp.id} value={emp.full_name}>
                                {emp.full_name}{emp.phone_number ? ` (${emp.phone_number})` : ""}
                              </option>
                            ))}
                          </select>
                        </td>
                        <td className="px-3 py-2">
                          <input
                            type="text"
                            value={tName}
                            placeholder="Class teacher name"
                            onChange={(e) =>
                              setAssignDrafts((prev) => ({
                                ...prev,
                                [div.id]: { ...prev[div.id], teacher_name: e.target.value },
                              }))
                            }
                            className="w-40 px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs"
                          />
                        </td>
                        <td className="px-3 py-2">
                          <input
                            type="text"
                            value={tPhone}
                            placeholder="10-digit WhatsApp"
                            onChange={(e) =>
                              setAssignDrafts((prev) => ({
                                ...prev,
                                [div.id]: { ...prev[div.id], phone_number: e.target.value },
                              }))
                            }
                            className="w-32 px-2.5 py-1.5 rounded-lg border border-slate-200 font-mono text-xs"
                          />
                        </td>
                        <td className="px-3 py-2">
                          <div className="flex items-center gap-1">
                            <input
                              type="text"
                              value={uName}
                              placeholder="Login ID"
                              onChange={(e) =>
                                setAssignDrafts((prev) => ({
                                  ...prev,
                                  [div.id]: { ...prev[div.id], username: e.target.value },
                                }))
                              }
                              className="w-20 px-2 py-1.5 rounded-lg border border-slate-200 font-mono text-xs"
                            />
                            <input
                              type="text"
                              value={pwd}
                              placeholder="PIN (opt)"
                              onChange={(e) =>
                                setAssignDrafts((prev) => ({
                                  ...prev,
                                  [div.id]: { ...prev[div.id], password: e.target.value },
                                }))
                              }
                              className="w-20 px-2 py-1.5 rounded-lg border border-slate-200 font-mono text-xs"
                            />
                          </div>
                        </td>
                        <td className="px-3 py-2 text-right">
                          <button
                            type="button"
                            disabled={savingAssignId !== ""}
                            onClick={() => handleSaveClassTeacherAssign(cls, div)}
                            className="px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-40 text-white font-semibold text-xs"
                          >
                            {savingAssignId === div.id ? "Saving..." : "Save"}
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
      ) : !isTeacher && activeTab === "absentees" ? (
        <div className="bg-white border border-slate-200/80 rounded-xl shadow-2xs p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <input
                type="date"
                value={date}
                onChange={(e) => setDate(e.target.value)}
                className="px-3 py-1.5 border border-slate-200 rounded-lg font-medium bg-white"
              />
              <select
                value={absentClassFilter}
                onChange={(e) => setAbsentClassFilter(e.target.value)}
                className="px-3 py-1.5 border border-slate-200 rounded-lg bg-white font-semibold"
              >
                <option value="">All Classes Today</option>
                {classes.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
              <span className="px-2.5 py-1 rounded-full bg-red-50 border border-red-200 text-red-800 font-semibold">
                Absent: {absentRows.length}
              </span>
              <span className="text-[11px] text-slate-500">
                Auto-refreshes every 1 min · Updates to Present disappear automatically
              </span>
            </div>

            {userRole === "ADMIN" && (
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={cloudSyncing}
                  onClick={handleManualSyncNow}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${cloudSyncing ? "animate-spin" : ""}`} />
                  Update List
                </button>
                <button
                  type="button"
                  disabled={sendingWaId !== "" || absentRows.filter((r) => r.wa_status !== "SENT").length === 0}
                  onClick={() => handleSendAbsentWhatsApp(null)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-xs font-bold shadow-xs"
                >
                  <Send className="w-3.5 h-3.5" />
                  {sendingWaId === "ALL"
                    ? "Sending..."
                    : `Send Parents WA (${absentRows.filter((r) => r.wa_status !== "SENT").length})`}
                </button>
              </div>
            )}
          </div>

          <div className="border border-emerald-200 bg-emerald-50/50 rounded-xl p-3 text-xs space-y-1.5">
            <div className="font-bold text-emerald-950 flex items-center gap-1.5">
              <MessageCircle className="w-3.5 h-3.5 text-emerald-600" />
              <span>Parent Absent WhatsApp Message Template</span>
            </div>
            <pre className="text-[11px] leading-relaxed bg-white border border-emerald-200/80 rounded-lg p-2.5 whitespace-pre-wrap font-sans text-slate-800">
              {absentRows[0]?.message_preview ||
                `Dear Parent,\n\nYour child *[Student Name]* ([Class]) is marked *ABSENT* today (${activeDate}).\n\nIf your child is NOT absent, please inform the School Office or Class Teacher.\nClass Teacher: [Teacher Name] ([Teacher Phone])\n\nIrshad English School, Melattur`}
            </pre>
          </div>

          {confirmData && (
            <div
              className={`border rounded-xl p-3 space-y-2 text-xs ${
                (confirmData.not_entered_count || 0) > 0
                  ? "border-amber-200 bg-amber-50/60"
                  : "border-emerald-200 bg-emerald-50/60"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-bold text-slate-900">
                  Class Entry Status ({confirmData.date_display}):{" "}
                  <span className="text-emerald-700">{confirmData.entered_count || 0} Entered</span> ·{" "}
                  <span className={(confirmData.not_entered_count || 0) > 0 ? "text-amber-800" : "text-slate-600"}>
                    {confirmData.not_entered_count || 0} Not Entered Data
                  </span>
                </div>
                {userRole === "ADMIN" && (confirmData.not_entered_count || 0) > 0 && (
                  <button
                    type="button"
                    disabled={sendingConfirmKey !== ""}
                    onClick={handleSendAllNotEnteredReminders}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 disabled:opacity-50 text-white font-semibold"
                  >
                    <Send className="w-3 h-3" />
                    {sendingConfirmKey === "ALL_REMINDERS"
                      ? "Sending Reminders..."
                      : `Send Reminder to All Not-Entered (${
                          (confirmData.not_entered_classes || []).filter((c) => c.teacher_phone).length
                        })`}
                  </button>
                )}
              </div>

              {(confirmData.not_entered_classes || []).length > 0 && (
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3 pt-1">
                  {confirmData.not_entered_classes.map((cls) => (
                    <div
                      key={cls.division_id}
                      className="bg-white border border-amber-200 rounded-lg px-3 py-2 flex items-center justify-between gap-2"
                    >
                      <div className="min-w-0">
                        <div className="font-bold text-slate-900 truncate">
                          {cls.class_label} <span className="text-[10px] text-slate-500">({cls.total_students})</span>
                        </div>
                        <div className="text-[11px] text-slate-600 truncate">
                          {cls.teacher_name || "Unassigned"} {cls.teacher_phone ? `· ${cls.teacher_phone}` : ""}
                        </div>
                      </div>
                      {userRole === "ADMIN" && (
                        <button
                          type="button"
                          disabled={sendingConfirmKey !== "" || !cls.teacher_phone}
                          onClick={() =>
                            handleSendTeacherConfirm({
                              key: `REM_${cls.division_id}`,
                              phone: cls.teacher_phone,
                              recipientName: cls.teacher_name || cls.class_label,
                              message: cls.reminder_message,
                              divisionId: cls.division_id,
                            })
                          }
                          className="px-2.5 py-1 rounded-lg bg-amber-600 hover:bg-amber-700 disabled:opacity-40 text-white font-semibold shrink-0"
                        >
                          {sendingConfirmKey === `REM_${cls.division_id}` ? "..." : "Remind"}
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          <div className="overflow-x-auto border border-slate-200 rounded-xl">
            <table className="w-full text-xs border-collapse">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                <tr>
                  <th className="text-left px-3 py-2.5 font-semibold">#</th>
                  <th className="text-left px-3 py-2.5 font-semibold">Student Name</th>
                  <th className="text-left px-3 py-2.5 font-semibold">Class</th>
                  <th className="text-left px-3 py-2.5 font-semibold">Guardian Phone</th>
                  <th className="text-left px-3 py-2.5 font-semibold">Marked By</th>
                  <th className="text-left px-3 py-2.5 font-semibold">WhatsApp</th>
                  {userRole === "ADMIN" && <th className="text-right px-3 py-2.5 font-semibold">Manual Send</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {absentLoading ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                      Syncing absentees from Supabase &amp; local database...
                    </td>
                  </tr>
                ) : absentRows.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                      No absent students recorded for {activeDate}.
                    </td>
                  </tr>
                ) : (
                  absentRows.map((r, idx) => (
                    <tr key={r.student_id} className="hover:bg-slate-50">
                      <td className="px-3 py-2 font-mono text-slate-500">{idx + 1}</td>
                      <td className="px-3 py-2 font-semibold text-slate-900">
                        {r.full_name}
                        <div className="text-[10px] text-slate-400 font-mono">{r.admission_number}</div>
                      </td>
                      <td className="px-3 py-2 font-medium text-slate-700 whitespace-nowrap">
                        <div>{formatClassDiv(r.class_name, r.division_name)}</div>
                        {(r.teacher_name || r.teacher_phone) && (
                          <div className="text-[10px] text-slate-500 font-normal">
                            Tr: {r.teacher_name || "—"} {r.teacher_phone ? `(${r.teacher_phone})` : ""}
                          </div>
                        )}
                      </td>
                      <td className="px-3 py-2 font-mono text-slate-700">{r.guardian_phone || "—"}</td>
                      <td className="px-3 py-2 text-slate-600">{r.marked_by}</td>
                      <td className="px-3 py-2">
                        <span
                          className={`px-2 py-0.5 rounded-full font-semibold text-[11px] ${
                            r.wa_status === "SENT"
                              ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                              : r.wa_status === "FAILED"
                              ? "bg-red-50 text-red-700 border border-red-200"
                              : "bg-amber-50 text-amber-800 border border-amber-200"
                          }`}
                        >
                          {r.wa_status}
                        </span>
                        {r.wa_error && <div className="text-[10px] text-red-600 mt-0.5">{r.wa_error}</div>}
                      </td>
                      {userRole === "ADMIN" && (
                        <td className="px-3 py-2 text-right">
                          <button
                            type="button"
                            disabled={sendingWaId !== "" || !r.whatsapp_phone}
                            onClick={() => handleSendAbsentWhatsApp([r.student_id])}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 text-white font-semibold"
                          >
                            <Send className="w-3 h-3" />
                            {sendingWaId === r.student_id
                              ? "Sending..."
                              : r.wa_status === "SENT"
                              ? "Resend"
                              : "Send Message"}
                          </button>
                        </td>
                      )}
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {confirmData && (confirmData.groups?.length || 0) > 0 && (
            <div className="mt-4 border border-indigo-200 bg-indigo-50/40 rounded-xl p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="text-sm font-bold text-indigo-950 flex items-center gap-2">
                    <MessageCircle className="w-4 h-4 text-indigo-600" />
                    <span>Class Teacher Absent Confirmation List ({confirmData.date_display})</span>
                  </div>
                  <div className="text-[11px] text-slate-600 mt-0.5">
                    Copy or send each class absent list to its Class Teacher to confirm before sending Parent WhatsApp alerts.
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {userRole === "ADMIN" && (
                    <button
                      type="button"
                      disabled={sendingConfirmKey !== ""}
                      onClick={handleSendAllAssignedTeachers}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-xs font-bold shadow-xs"
                    >
                      <Send className="w-3.5 h-3.5" />
                      {sendingConfirmKey === "ALL_ASSIGNED"
                        ? "Sending to Teachers..."
                        : `Send Each Class to Assigned Teacher (${
                            confirmData.groups.filter((g) => (teacherPhoneDrafts[g.group_key] ?? g.teacher_phone ?? "").trim()).length
                          })`}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleCopyConfirmText("ALL", confirmData.combined_message)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-indigo-300 hover:bg-indigo-50 text-indigo-800 text-xs font-semibold"
                  >
                    <Copy className="w-3.5 h-3.5" />
                    {copiedConfirmKey === "ALL" ? "Copied All Classes!" : "Copy All-Classes List"}
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowConfirmPanel((v) => !v)}
                    className="px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    {showConfirmPanel ? "Hide Per-Class Cards" : `Show ${confirmData.groups.length} Classes`}
                  </button>
                </div>
              </div>

              {userRole === "ADMIN" && (
                <div className="flex flex-wrap items-center gap-2 bg-white border border-indigo-200/80 rounded-lg p-2.5 text-xs">
                  <span className="font-semibold text-slate-700">Send Combined All-Class List to Coordinator/Staff:</span>
                  <select
                    value=""
                    onChange={(e) => {
                      const chosen = (confirmData.staff_phones || []).find((s) => String(s.id) === e.target.value);
                      if (chosen) setAllConfirmPhone(chosen.phone_number);
                    }}
                    className="px-2.5 py-1.5 border border-slate-200 rounded-lg bg-slate-50 text-xs"
                  >
                    <option value="">Pick Staff / Teacher...</option>
                    {(confirmData.staff_phones || []).map((st) => (
                      <option key={st.id} value={st.id}>
                        {st.full_name} ({st.phone_number})
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    value={allConfirmPhone}
                    onChange={(e) => setAllConfirmPhone(e.target.value)}
                    placeholder="WhatsApp number (10 digits)"
                    className="px-2.5 py-1.5 border border-slate-200 rounded-lg font-mono w-44"
                  />
                  <button
                    type="button"
                    disabled={sendingConfirmKey !== "" || !allConfirmPhone.trim()}
                    onClick={() =>
                      handleSendTeacherConfirm({
                        key: "ALL",
                        phone: allConfirmPhone,
                        recipientName: "Coordinator / Staff",
                        message: confirmData.combined_message,
                        divisionId: "",
                      })
                    }
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-semibold"
                  >
                    <Send className="w-3.5 h-3.5" />
                    {sendingConfirmKey === "ALL" ? "Sending..." : "Send All-Class List"}
                  </button>
                </div>
              )}

              {showConfirmPanel && (
                <div className="grid gap-3 md:grid-cols-2">
                  {confirmData.groups.map((grp) => {
                    const draftPhone = teacherPhoneDrafts[grp.group_key] ?? grp.teacher_phone ?? "";
                    const draftName = teacherNameDrafts[grp.group_key] ?? (grp.teacher_name || `${grp.class_label} Teacher`);
                    return (
                      <div key={grp.group_key} className="bg-white border border-slate-200 rounded-xl p-3 space-y-2 shadow-2xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <div className="text-xs font-bold text-slate-900">
                              {grp.class_label} · <span className="text-red-700">{grp.absent_count} Absent</span>
                            </div>
                            <div className="text-[11px] text-slate-500">
                              Class Teacher: {grp.teacher_name || grp.teacher_username || "—"}
                            </div>
                          </div>
                          <button
                            type="button"
                            onClick={() => handleCopyConfirmText(grp.group_key, grp.message)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-200 hover:bg-slate-50 text-[11px] font-semibold text-slate-700"
                          >
                            <Copy className="w-3 h-3" />
                            {copiedConfirmKey === grp.group_key ? "Copied!" : "Copy"}
                          </button>
                        </div>

                        <pre className="text-[11px] leading-relaxed bg-slate-50 border border-slate-200/80 rounded-lg p-2.5 whitespace-pre-wrap font-sans text-slate-800 max-h-40 overflow-y-auto">
                          {grp.message}
                        </pre>

                        {userRole === "ADMIN" && (
                          <div className="flex flex-wrap items-center gap-1.5 pt-1 text-xs">
                            <select
                              value=""
                              onChange={(e) => {
                                const chosen = (confirmData.staff_phones || []).find((s) => String(s.id) === e.target.value);
                                if (chosen) {
                                  setTeacherPhoneDrafts((p) => ({ ...p, [grp.group_key]: chosen.phone_number }));
                                  setTeacherNameDrafts((p) => ({ ...p, [grp.group_key]: chosen.full_name }));
                                }
                              }}
                              className="px-2 py-1 border border-slate-200 rounded-lg bg-slate-50 text-[11px] max-w-[165px]"
                            >
                              <option value="">Select Teacher...</option>
                              {(confirmData.staff_phones || []).map((st) => (
                                <option key={st.id} value={st.id}>
                                  {st.full_name}
                                </option>
                              ))}
                            </select>
                            <input
                              type="text"
                              value={draftPhone}
                              onChange={(e) =>
                                setTeacherPhoneDrafts((p) => ({ ...p, [grp.group_key]: e.target.value }))
                              }
                              placeholder="Teacher WA no."
                              className="px-2 py-1 border border-slate-200 rounded-lg font-mono text-[11px] w-32"
                            />
                            <button
                              type="button"
                              disabled={sendingConfirmKey !== "" || !draftPhone.trim()}
                              onClick={() =>
                                handleSendTeacherConfirm({
                                  key: grp.group_key,
                                  phone: draftPhone,
                                  recipientName: draftName,
                                  message: grp.message,
                                  divisionId: grp.division_id,
                                })
                              }
                              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 text-white text-[11px] font-semibold ml-auto"
                            >
                              <Send className="w-3 h-3" />
                              {sendingConfirmKey === grp.group_key ? "Sending..." : "Send to Teacher"}
                            </button>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>
      ) : (
        <>

      {/* KPI Summary Cards (Admin/Staff only; kept ultra-clean for Teachers) */}
      {!isTeacher && (
      <div className="grid gap-3 grid-cols-2 sm:grid-cols-3 lg:grid-cols-5">
        <div className="rounded-xl border border-blue-100 bg-gradient-to-br from-blue-50/90 to-white p-3.5 shadow-2xs flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-blue-100 text-blue-600 flex items-center justify-center shrink-0">
            <Users className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="text-xs font-medium text-slate-500 truncate">Total Students</div>
            <div className="text-xl sm:text-2xl font-bold text-slate-900 leading-tight">{summary.total}</div>
          </div>
        </div>

        <div className="rounded-xl border border-emerald-100 bg-gradient-to-br from-emerald-50/90 to-white p-3.5 shadow-2xs flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-emerald-100 text-emerald-600 flex items-center justify-center shrink-0">
            <CheckCircle2 className="w-5 h-5" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-xs font-medium text-slate-500 truncate">Present</div>
            <div className="flex items-baseline justify-between gap-1">
              <span className="text-xl sm:text-2xl font-bold text-slate-900 leading-tight">{summary.PRESENT}</span>
              <span className="text-xs font-bold text-emerald-600">{summary.pct(summary.PRESENT)}</span>
            </div>
          </div>
        </div>

        <div className="rounded-xl border border-red-100 bg-gradient-to-br from-red-50/90 to-white p-3.5 shadow-2xs flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-red-100 text-red-600 flex items-center justify-center shrink-0">
            <XCircle className="w-5 h-5" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-xs font-medium text-slate-500 truncate">Absent</div>
            <div className="flex items-baseline justify-between gap-1">
              <span className="text-xl sm:text-2xl font-bold text-slate-900 leading-tight">{summary.ABSENT}</span>
              <span className="text-xs font-bold text-red-600">{summary.pct(summary.ABSENT)}</span>
            </div>
          </div>
        </div>

        {!isTeacher && (
          <>
            <div className="rounded-xl border border-amber-100 bg-gradient-to-br from-amber-50/90 to-white p-3.5 shadow-2xs flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-amber-100 text-amber-600 flex items-center justify-center shrink-0">
                <Clock className="w-5 h-5" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="text-xs font-medium text-slate-500 truncate">Leave</div>
                <div className="flex items-baseline justify-between gap-1">
                  <span className="text-xl sm:text-2xl font-bold text-slate-900 leading-tight">{summary.LEAVE}</span>
                  <span className="text-xs font-bold text-amber-600">{summary.pct(summary.LEAVE)}</span>
                </div>
              </div>
            </div>

            <div className="col-span-2 sm:col-span-1 rounded-xl border border-indigo-100 bg-gradient-to-br from-indigo-50/90 to-white p-3.5 shadow-2xs flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-indigo-100 text-indigo-600 flex items-center justify-center shrink-0">
                <ClockAlert className="w-5 h-5" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="text-xs font-medium text-slate-500 truncate">Late</div>
                <div className="flex items-baseline justify-between gap-1">
                  <span className="text-xl sm:text-2xl font-bold text-slate-900 leading-tight">{summary.LATE}</span>
                  <span className="text-xs font-bold text-indigo-600">{summary.pct(summary.LATE)}</span>
                </div>
              </div>
            </div>
          </>
        )}
      </div>
      )}

      {/* Admin All-Classes Marked vs Not Marked Board (Cards + Full Table) */}
      {!isTeacher && confirmData?.all_classes?.length > 0 && (
        <div className="bg-white border border-slate-200/80 rounded-xl p-3.5 shadow-2xs space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="font-bold text-sm text-slate-900">
                Classes Attendance Status ({confirmData.date_display})
              </span>
              <button
                type="button"
                onClick={() => setClassBoardFilter("ALL")}
                className={`px-2.5 py-1 rounded-full font-semibold border ${
                  classBoardFilter === "ALL"
                    ? "bg-slate-900 text-white border-slate-900"
                    : "bg-slate-50 text-slate-700 border-slate-200"
                }`}
              >
                All ({confirmData.all_classes.length})
              </button>
              <button
                type="button"
                onClick={() => setClassBoardFilter("MARKED")}
                className={`px-2.5 py-1 rounded-full font-semibold border ${
                  classBoardFilter === "MARKED"
                    ? "bg-emerald-600 text-white border-emerald-600"
                    : "bg-emerald-50 text-emerald-800 border-emerald-200"
                }`}
              >
                Marked ({confirmData.all_marked_count || 0})
              </button>
              <button
                type="button"
                onClick={() => setClassBoardFilter("NOT_MARKED")}
                className={`px-2.5 py-1 rounded-full font-semibold border ${
                  classBoardFilter === "NOT_MARKED"
                    ? "bg-amber-600 text-white border-amber-600"
                    : "bg-amber-50 text-amber-800 border-amber-200"
                }`}
              >
                Not Marked ({confirmData.all_not_marked_count || 0})
              </button>
              <button
                type="button"
                onClick={() => {
                  setClassBoardFilter("LOGGED_IN");
                  setShowClassBoard(true);
                }}
                className={`px-2.5 py-1 rounded-full font-semibold border ${
                  classBoardFilter === "LOGGED_IN"
                    ? "bg-blue-600 text-white border-blue-600"
                    : "bg-blue-50 text-blue-800 border-blue-200"
                }`}
              >
                Logged In Today ({confirmData.all_logged_in_today_count || 0})
              </button>
            </div>

            <div className="flex items-center gap-1.5 text-xs">
              <div className="inline-flex border border-slate-200 rounded-lg p-0.5 bg-slate-50">
                <button
                  type="button"
                  onClick={() => {
                    setClassBoardView("cards");
                    setShowClassBoard(true);
                  }}
                  className={`px-2.5 py-1 rounded-md font-semibold ${
                    classBoardView === "cards" && showClassBoard
                      ? "bg-white text-slate-900 shadow-2xs"
                      : "text-slate-600"
                  }`}
                >
                  Cards
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setClassBoardView("table");
                    setShowClassBoard(true);
                  }}
                  className={`px-2.5 py-1 rounded-md font-semibold ${
                    classBoardView === "table" && showClassBoard
                      ? "bg-white text-slate-900 shadow-2xs"
                      : "text-slate-600"
                  }`}
                >
                  Table
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setClassBoardView("logins");
                    setShowClassBoard(true);
                  }}
                  className={`px-2.5 py-1 rounded-md font-semibold ${
                    classBoardView === "logins" && showClassBoard
                      ? "bg-white text-blue-700 shadow-2xs"
                      : "text-slate-600"
                  }`}
                >
                  Login Log ({(confirmData.teacher_login_logs || []).length})
                </button>
              </div>
              <button
                type="button"
                onClick={() => setShowClassBoard((v) => !v)}
                className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 font-semibold text-slate-700"
              >
                {showClassBoard ? "Hide" : "Show"}
              </button>
            </div>
          </div>

          {showClassBoard && (() => {
            if (classBoardView === "logins") {
              const logsList = confirmData.teacher_login_logs || [];
              return (
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
                    <span>
                      Temporary Class Teacher Last Login Log · keeps only the latest login per teacher (old log is auto-deleted when a new login arrives).
                    </span>
                    {userRole === "ADMIN" && logsList.length > 0 && (
                      <button
                        type="button"
                        onClick={handleClearTeacherLoginLogs}
                        className="px-2.5 py-1 rounded-lg border border-red-200 bg-red-50 hover:bg-red-100 text-red-700 font-semibold"
                      >
                        Clear Temp Logs
                      </button>
                    )}
                  </div>
                  {logsList.length === 0 ? (
                    <div className="text-xs text-slate-500 py-4 text-center border border-slate-100 rounded-lg">
                      No teacher login records captured yet.
                    </div>
                  ) : (
                    <div className="overflow-x-auto border border-slate-200 rounded-xl max-h-96 overflow-y-auto">
                      <table className="w-full text-xs border-collapse">
                        <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 sticky top-0">
                          <tr>
                            <th className="text-left px-3 py-2 font-semibold">Class</th>
                            <th className="text-left px-3 py-2 font-semibold">Teacher</th>
                            <th className="text-left px-3 py-2 font-semibold">Username</th>
                            <th className="text-left px-3 py-2 font-semibold">Status</th>
                            <th className="text-left px-3 py-2 font-semibold">Last Login</th>
                            <th className="text-left px-3 py-2 font-semibold">Device</th>
                            <th className="text-left px-3 py-2 font-semibold">Source</th>
                            <th className="text-left px-3 py-2 font-semibold">IP</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {logsList.map((lg) => {
                            const isOut = lg.status === "LOGGED_OUT";
                            const isToday = lg.logged_in_today && !isOut;
                            return (
                              <tr key={lg.id} className="hover:bg-slate-50">
                                <td className="px-3 py-2 font-bold text-slate-900 whitespace-nowrap">
                                  {lg.class_label || "—"}
                                </td>
                                <td className="px-3 py-2 text-slate-800">{lg.teacher_name || lg.username}</td>
                                <td className="px-3 py-2 font-mono text-slate-600">{lg.username}</td>
                                <td className="px-3 py-2">
                                  <span
                                    className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                                      isOut
                                        ? "bg-slate-100 text-slate-600 border-slate-200"
                                        : isToday
                                        ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                        : "bg-blue-50 text-blue-700 border-blue-200"
                                    }`}
                                  >
                                    {isOut ? "Signed Out" : isToday ? "Logged In Today" : "Logged In"}
                                  </span>
                                </td>
                                <td className="px-3 py-2 text-slate-700 whitespace-nowrap">
                                  {formatLoginShort(lg.logged_in_at) || "—"}
                                </td>
                                <td className="px-3 py-2 text-slate-600">{lg.device_label || "—"}</td>
                                <td className="px-3 py-2 text-[10px] font-mono text-slate-500">
                                  {lg.source || "—"}
                                </td>
                                <td className="px-3 py-2 text-[10px] font-mono text-slate-500">
                                  {lg.ip_address || "—"}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              );
            }
            const boardItems = (confirmData.all_classes || []).filter((c) => {
              if (classBoardFilter === "MARKED") return c.marked_count > 0;
              if (classBoardFilter === "NOT_MARKED") return c.marked_count === 0;
              if (classBoardFilter === "LOGGED_IN") return c.teacher_login_status === "LOGGED_IN_TODAY";
              return true;
            });
            if (boardItems.length === 0) {
              return (
                <div className="text-xs text-slate-500 py-4 text-center border border-slate-100 rounded-lg">
                  No classes match this filter.
                </div>
              );
            }
            if (classBoardView === "table") {
              return (
                <div className="overflow-x-auto border border-slate-200 rounded-xl max-h-96 overflow-y-auto">
                  <table className="w-full text-xs border-collapse">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 sticky top-0">
                      <tr>
                        <th className="text-left px-3 py-2 font-semibold">Class</th>
                        <th className="text-left px-3 py-2 font-semibold">Class Teacher</th>
                        <th className="text-left px-3 py-2 font-semibold">Teacher Login</th>
                        <th className="text-left px-3 py-2 font-semibold">Status</th>
                        <th className="text-center px-2 py-2 font-semibold">Total</th>
                        <th className="text-center px-2 py-2 font-semibold">Marked</th>
                        <th className="text-center px-2 py-2 font-semibold">Present</th>
                        <th className="text-center px-2 py-2 font-semibold">Absent</th>
                        <th className="text-center px-2 py-2 font-semibold">Late</th>
                        <th className="text-center px-2 py-2 font-semibold">Not Marked</th>
                        <th className="text-left px-3 py-2 font-semibold">By / Time</th>
                        <th className="text-right px-3 py-2 font-semibold">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {boardItems.map((c) => {
                        const isNot = c.entry_state === "NOT_MARKED";
                        const isPart = c.entry_state === "PARTIAL";
                        const lStat = c.teacher_login_status || "NEVER";
                        return (
                          <tr key={c.division_id} className="hover:bg-slate-50">
                            <td className="px-3 py-2 font-bold text-slate-900 whitespace-nowrap">{c.class_label}</td>
                            <td className="px-3 py-2 text-slate-700">
                              <div>{c.teacher_name || "Unassigned"}</div>
                              {c.teacher_phone && <div className="text-[10px] font-mono text-slate-500">{c.teacher_phone}</div>}
                            </td>
                            <td className="px-3 py-2 whitespace-nowrap">
                              {lStat === "NEVER" ? (
                                <span className="text-[10px] text-slate-400">Not Logged In</span>
                              ) : (
                                <div>
                                  <span
                                    className={`px-1.5 py-0.5 rounded-full text-[10px] font-bold border ${
                                      lStat === "LOGGED_IN_TODAY"
                                        ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                        : lStat === "LOGGED_OUT"
                                        ? "bg-slate-100 text-slate-600 border-slate-200"
                                        : "bg-blue-50 text-blue-700 border-blue-200"
                                    }`}
                                  >
                                    {lStat === "LOGGED_IN_TODAY"
                                      ? "Logged In Today"
                                      : lStat === "LOGGED_OUT"
                                      ? "Signed Out"
                                      : "Logged In"}
                                  </span>
                                  <div className="text-[10px] text-slate-500 mt-0.5">
                                    {formatLoginShort(c.teacher_last_login_at)}
                                    {c.teacher_login_device ? ` · ${c.teacher_login_device}` : ""}
                                  </div>
                                </div>
                              )}
                            </td>
                            <td className="px-3 py-2">
                              <span
                                className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                                  isNot
                                    ? "bg-amber-50 text-amber-800 border-amber-200"
                                    : isPart
                                    ? "bg-blue-50 text-blue-700 border-blue-200"
                                    : "bg-emerald-50 text-emerald-700 border-emerald-200"
                                }`}
                              >
                                {isNot ? "Not Marked" : isPart ? "Partial" : "Marked"}
                              </span>
                            </td>
                            <td className="px-2 py-2 text-center font-bold">{c.total_students}</td>
                            <td className="px-2 py-2 text-center font-bold text-slate-800">{c.marked_count}</td>
                            <td className="px-2 py-2 text-center font-semibold text-emerald-700">{c.present_count}</td>
                            <td className="px-2 py-2 text-center font-semibold text-red-700">{c.absent_count}</td>
                            <td className="px-2 py-2 text-center font-semibold text-amber-700">{c.late_count}</td>
                            <td className="px-2 py-2 text-center font-semibold text-slate-600">{c.unmarked_count}</td>
                            <td className="px-3 py-2 text-[11px] text-slate-500 whitespace-nowrap">
                              {c.marked_by ? `${c.marked_by}` : "—"}
                              {c.last_marked_at
                                ? ` · ${new Date(c.last_marked_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`
                                : ""}
                            </td>
                            <td className="px-3 py-2 text-right whitespace-nowrap space-x-1">
                              <button
                                type="button"
                                onClick={() => {
                                  setClassId(c.class_id);
                                  setDivisionId(c.division_id);
                                }}
                                className="px-2 py-1 rounded bg-slate-900 hover:bg-slate-800 text-white font-semibold"
                              >
                                Open
                              </button>
                              {isNot && userRole === "ADMIN" && c.teacher_phone && (
                                <button
                                  type="button"
                                  disabled={sendingConfirmKey !== ""}
                                  onClick={() =>
                                    handleSendTeacherConfirm({
                                      key: `BRD_${c.division_id}`,
                                      phone: c.teacher_phone,
                                      recipientName: c.teacher_name || c.class_label,
                                      message: c.reminder_message,
                                      divisionId: c.division_id,
                                    })
                                  }
                                  className="px-2 py-1 rounded bg-amber-600 hover:bg-amber-700 disabled:opacity-40 text-white font-semibold"
                                >
                                  {sendingConfirmKey === `BRD_${c.division_id}` ? "..." : "Remind"}
                                </button>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              );
            }
            return (
              <div className="grid gap-2 grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6">
                {boardItems.map((c) => {
                  const isNot = c.entry_state === "NOT_MARKED";
                  const isPart = c.entry_state === "PARTIAL";
                  const isSelected = classId === c.class_id && divisionId === c.division_id;
                  return (
                    <div
                      key={c.division_id}
                      onClick={() => {
                        setClassId(c.class_id);
                        setDivisionId(c.division_id);
                      }}
                      className={`cursor-pointer rounded-xl border p-2.5 text-xs transition-all space-y-1.5 ${
                        isSelected
                          ? "ring-2 ring-blue-500 border-blue-400 bg-blue-50/40"
                          : isNot
                          ? "border-amber-200 bg-amber-50/40 hover:bg-amber-50"
                          : isPart
                          ? "border-blue-200 bg-blue-50/30 hover:bg-blue-50"
                          : "border-emerald-200 bg-emerald-50/30 hover:bg-emerald-50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-1">
                        <span className="font-bold text-slate-900 truncate">{c.class_label}</span>
                        <span
                          className={`px-1.5 py-0.5 rounded-full text-[9px] font-bold shrink-0 ${
                            isNot
                              ? "bg-amber-100 text-amber-800"
                              : isPart
                              ? "bg-blue-100 text-blue-800"
                              : "bg-emerald-100 text-emerald-800"
                          }`}
                        >
                          {isNot ? "Not Marked" : isPart ? "Partial" : "Marked"}
                        </span>
                      </div>
                      <div className="text-[11px] text-slate-600 truncate">
                        {c.teacher_name || "Unassigned"}
                      </div>
                      {isNot ? (
                        <div className="flex items-center justify-between gap-1 text-[11px] text-amber-800 font-semibold">
                          <span>0 / {c.total_students} marked</span>
                          {userRole === "ADMIN" && c.teacher_phone && (
                            <button
                              type="button"
                              disabled={sendingConfirmKey !== ""}
                              onClick={(e) => {
                                e.stopPropagation();
                                handleSendTeacherConfirm({
                                  key: `BRD_${c.division_id}`,
                                  phone: c.teacher_phone,
                                  recipientName: c.teacher_name || c.class_label,
                                  message: c.reminder_message,
                                  divisionId: c.division_id,
                                });
                              }}
                              className="px-2 py-0.5 rounded bg-amber-600 hover:bg-amber-700 text-white text-[10px] font-bold"
                            >
                              {sendingConfirmKey === `BRD_${c.division_id}` ? "..." : "Remind"}
                            </button>
                          )}
                        </div>
                      ) : (
                        <div className="text-[11px] font-semibold flex flex-wrap items-center gap-1.5">
                          <span className="text-emerald-700">P:{c.present_count}</span>
                          <span className="text-red-700">A:{c.absent_count}</span>
                          {c.late_count > 0 && <span className="text-amber-700">L:{c.late_count}</span>}
                          {c.unmarked_count > 0 && <span className="text-slate-500">U:{c.unmarked_count}</span>}
                        </div>
                      )}
                      <div className="text-[10px] pt-0.5 border-t border-slate-200/60 flex items-center justify-between gap-1">
                        {c.teacher_login_status && c.teacher_login_status !== "NEVER" ? (
                          <span
                            className={`truncate font-medium ${
                              c.teacher_login_status === "LOGGED_IN_TODAY"
                                ? "text-emerald-700"
                                : c.teacher_login_status === "LOGGED_OUT"
                                ? "text-slate-500"
                                : "text-blue-700"
                            }`}
                            title={`${c.teacher_login_status}${c.teacher_login_device ? ` (${c.teacher_login_device})` : ""}`}
                          >
                            {c.teacher_login_status === "LOGGED_OUT" ? "Out: " : "Login: "}
                            {formatLoginShort(c.teacher_last_login_at)}
                          </span>
                        ) : (
                          <span className="text-slate-400 truncate">No login log</span>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            );
          })()}
        </div>
      )}

      {/* Minimal Search + Date + Save Bar for Teachers OR Full Toolbar for Admin */}
      {isTeacher ? (
        <div className="bg-white border border-slate-200/80 rounded-xl p-2.5 shadow-2xs space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-blue-50 border border-blue-200 text-blue-900 font-bold">
              <CalendarCheck className="w-3.5 h-3.5 text-blue-600" />
              <span>{formattedActiveDate}</span>
            </div>
            <div className="font-bold text-slate-700 px-2 py-1 rounded-lg bg-slate-100">
              {assignedLabel} · {rows.length} Students
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 flex-1 min-w-[160px]">
              {!singleAssignedClass && (
                <select
                  value={divisionId}
                  onChange={(e) => setDivisionId(e.target.value)}
                  className="px-2.5 py-1.5 border border-slate-200 rounded-lg bg-white text-xs font-bold text-slate-800"
                >
                  {(clsObj?.divisions || []).map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
                </select>
              )}
              <div className="relative flex-1">
                <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search student name..."
                  className="w-full pl-9 pr-3 py-1.5 border border-slate-200 rounded-lg bg-slate-50/70 focus:bg-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                />
              </div>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-xs font-bold text-slate-600 px-2 py-1 rounded-lg bg-slate-100 whitespace-nowrap">
                P {teacherPresentCount} · A {teacherAbsentRows.length}
                {teacherLateRows.length > 0 ? ` · L ${teacherLateRows.length}` : ""}
              </span>
              <button
                type="button"
                disabled={saving || rows.length === 0}
                onClick={handleSave}
                className="hidden sm:inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold shadow-xs"
              >
                <Save className="w-3.5 h-3.5" />
                {saving ? "Saving..." : `Confirm Absent List (${teacherAbsentRows.length})`}
              </button>
            </div>
          </div>
        </div>
      ) : (
      <div className="bg-white border border-slate-200/80 rounded-xl p-3.5 shadow-2xs space-y-3 text-sm">
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <div className="flex flex-wrap items-center gap-2 flex-1">
            {isTeacher ? (
              <span className="px-3 py-1.5 rounded-lg border border-slate-200 bg-slate-50 font-semibold text-xs text-slate-700">
                Today: {todayIso}
              </span>
            ) : (
              <input
                type="date"
                value={date}
                onChange={(e) => setDate(e.target.value)}
                className="px-3 py-1.5 border border-slate-200 rounded-lg font-medium bg-white text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              />
            )}

            {singleAssignedClass ? (
              <span className="px-3 py-1.5 rounded-lg border border-blue-200 bg-blue-50 text-blue-800 font-bold text-xs">
                {assignedLabel}
              </span>
            ) : (
              <>
                <select
                  value={classId}
                  onChange={(e) => {
                    setClassId(e.target.value);
                    setDivisionId("");
                  }}
                  className="px-3 py-1.5 border border-slate-200 rounded-lg bg-white font-semibold text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                >
                  {!isTeacher && <option value="ALL">All Classes</option>}
                  {classes.length === 0 && <option value="">No Assigned Class</option>}
                  {classes.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
                {classId !== "ALL" && (
                  <select
                    value={divisionId}
                    onChange={(e) => setDivisionId(e.target.value)}
                    className="px-3 py-1.5 border border-slate-200 rounded-lg bg-white text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                  >
                    {!isTeacher && <option value="">All Divisions</option>}
                    {(clsObj?.divisions || []).map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                )}
              </>
            )}

            <div className="relative flex-1 min-w-[170px] max-w-md">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={
                  isTeacher
                    ? "Search student name..."
                    : "Search by student name, roll no. or admission no..."
                }
                className="w-full pl-9 pr-3 py-1.5 border border-slate-200 rounded-lg bg-slate-50/70 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/30"
              />
            </div>

            {!isTeacher && (
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="px-3 py-1.5 border border-slate-200 rounded-lg bg-white text-xs font-semibold text-slate-700"
                title="Filter by Attendance Entry Status"
              >
                <option value="ALL">All Status ({summary.total})</option>
                <option value="UNMARKED">Not Entered ({summary.unmarked})</option>
                <option value="PRESENT">Present ({summary.PRESENT})</option>
                <option value="ABSENT">Absent ({summary.ABSENT})</option>
                <option value="LEAVE">Leave ({summary.LEAVE})</option>
                <option value="LATE">Late ({summary.LATE})</option>
              </select>
            )}
          </div>

          {canMark && !isTeacher && (
            <label className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-emerald-200 bg-emerald-50/70 text-xs font-semibold text-emerald-900 cursor-pointer select-none">
              <MessageCircle className="w-4 h-4 text-emerald-600" />
              <span>Auto WhatsApp Alert</span>
              <button
                type="button"
                role="switch"
                aria-checked={queueWa}
                onClick={() => setQueueWa((v) => !v)}
                className={`relative inline-flex h-5 w-9 items-center rounded-full transition-colors ${
                  queueWa ? "bg-blue-600" : "bg-slate-300"
                }`}
              >
                <span
                  className={`inline-block h-3.5 w-3.5 transform rounded-full bg-white transition-transform ${
                    queueWa ? "translate-x-4.5" : "translate-x-1"
                  }`}
                />
              </button>
            </label>
          )}
        </div>

        {/* Summary Strip & Primary Save Action */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-2.5 border-t border-slate-100">
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            <span className="font-bold text-slate-800 mr-1">Total: {summary.total}</span>
            <span className="px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-700 font-semibold border border-emerald-200/80">
              Present: {summary.PRESENT}
            </span>
            <span className="px-2.5 py-0.5 rounded-full bg-red-50 text-red-700 font-semibold border border-red-200/80">
              Absent: {summary.ABSENT}
            </span>
            {!isTeacher && (
              <>
                <span className="px-2.5 py-0.5 rounded-full bg-amber-50 text-amber-700 font-semibold border border-amber-200/80">
                  Leave: {summary.LEAVE}
                </span>
                <span className="px-2.5 py-0.5 rounded-full bg-indigo-50 text-indigo-700 font-semibold border border-indigo-200/80">
                  Late: {summary.LATE}
                </span>
                <span className="px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-700 font-semibold border border-slate-200">
                  Not Entered: {summary.unmarked}
                </span>
              </>
            )}
          </div>

          {canMark && (
            <div className="flex flex-wrap items-center gap-2">
              {!isTeacher && (
                <button
                  type="button"
                  onClick={markAllPresent}
                  disabled={rows.length === 0}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold shadow-2xs"
                >
                  <CheckCircle2 className="w-3.5 h-3.5 text-blue-600" />
                  Mark All Present
                </button>
              )}
              {userRole === "ADMIN" && !isTeacher && summary.marked > 0 && (
                <button
                  type="button"
                  disabled={clearingAtt || saving}
                  onClick={handleClearAttendance}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-800 text-xs font-semibold"
                >
                  {clearingAtt ? "Resetting..." : "Reset to Not Entered"}
                </button>
              )}
              {userRole === "ADMIN" && !isTeacher && (
                <button
                  type="button"
                  disabled={sendingWaId !== "" || summary.ABSENT === 0}
                  onClick={() => handleSendAbsentWhatsApp(null)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-xs font-semibold shadow-xs"
                >
                  <Send className="w-3.5 h-3.5" />
                  {sendingWaId === "ALL" ? "Sending..." : `Send Absent WhatsApp (${summary.ABSENT})`}
                </button>
              )}
              <button
                type="button"
                disabled={saving || summary.marked === 0}
                onClick={handleSave}
                className="hidden sm:inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-xs font-semibold shadow-xs"
              >
                <Save className="w-3.5 h-3.5" />
                {saving
                  ? "Saving..."
                  : isTeacher
                  ? `Save Attendance (${summary.marked}/${rows.length})`
                  : `Save Attendance (${summary.marked})`}
              </button>
            </div>
          )}
        </div>
      </div>
      )}

      {/* Mobile / Tablet PWA Touch Cards */}
      <div className="md:hidden space-y-2.5">
        {loading ? (
          <div className="bg-white border border-slate-200/80 p-8 text-center text-xs font-medium text-slate-600 rounded-xl shadow-2xs">
            <RefreshCw className="w-5 h-5 animate-spin text-blue-600 inline mr-2" />
            Loading student data...
          </div>
        ) : filteredRows.length === 0 ? (
          <div className="bg-white border border-slate-200/80 p-6 text-center text-xs text-slate-500 rounded-xl shadow-2xs">
            No students found in this class.
          </div>
        ) : isTeacher ? (
          filteredRows.map((r, idx) => (
            <div
              key={r.student_id}
              className="bg-white border border-slate-200/80 rounded-xl p-3.5 space-y-2.5 shadow-2xs"
            >
              <div className="text-base font-bold text-slate-900 leading-snug break-words">
                {idx + 1}. {r.full_name}
              </div>
              <div className="grid grid-cols-[1fr_1fr_auto] gap-2">
                <button
                  type="button"
                  onClick={() => setRowStatus(r.student_id, "PRESENT")}
                  className={`min-h-[46px] py-2.5 px-3 text-sm font-bold border rounded-xl inline-flex items-center justify-center gap-1.5 transition-colors ${
                    r.draftStatus === "PRESENT"
                      ? "bg-emerald-600 text-white border-emerald-600 shadow-xs"
                      : "bg-slate-50 text-slate-700 border-slate-200"
                  }`}
                >
                  {r.draftStatus === "PRESENT" && <Check className="w-4 h-4" />}
                  Present
                </button>
                <button
                  type="button"
                  onClick={() => setRowStatus(r.student_id, "ABSENT")}
                  className={`min-h-[46px] py-2.5 px-3 text-sm font-bold border rounded-xl inline-flex items-center justify-center gap-1.5 transition-colors ${
                    r.draftStatus === "ABSENT"
                      ? "bg-red-600 text-white border-red-600 shadow-xs"
                      : "bg-slate-50 text-slate-700 border-slate-200"
                  }`}
                >
                  Absent
                </button>
                <button
                  type="button"
                  onClick={() => setRowStatus(r.student_id, "LATE")}
                  className={`min-h-[46px] py-2.5 px-3 text-xs font-bold border rounded-xl inline-flex items-center justify-center gap-1 transition-colors ${
                    r.draftStatus === "LATE"
                      ? "bg-amber-500 text-white border-amber-500 shadow-xs"
                      : "bg-amber-50/70 text-amber-800 border-amber-200"
                  }`}
                >
                  <Clock className="w-3.5 h-3.5" />
                  Late
                </button>
              </div>
            </div>
          ))
        ) : (
          filteredRows.map((r, idx) => (
            <div
              key={r.student_id}
              className="bg-white border border-slate-200/80 rounded-xl p-3.5 space-y-2.5 shadow-2xs"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5 min-w-0">
                  <StudentAvatar studentId={r.student_id} hasPhoto={r.has_photo} name={r.full_name} size="md" />
                  <div className="min-w-0">
                    <div className="text-sm font-bold text-slate-900 truncate">
                      {idx + 1}. {r.full_name}
                    </div>
                    <div className="text-[11px] text-slate-500 font-mono">
                      {r.admission_number} · {formatClassDiv(r.class_name, r.division_name)}
                    </div>
                  </div>
                </div>
                {r.whatsapp_queued && (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 bg-emerald-50 border border-emerald-200 text-emerald-700 text-[10px] font-semibold rounded-full">
                    <MessageCircle className="w-3 h-3" /> Queued
                  </span>
                )}
              </div>

              <div className="grid grid-cols-4 gap-1.5">
                {[
                  { id: "PRESENT", label: "Present", activeCls: "bg-emerald-600 text-white border-emerald-600" },
                  { id: "ABSENT", label: "Absent", activeCls: "bg-red-600 text-white border-red-600" },
                  { id: "LEAVE", label: "Leave", activeCls: "bg-amber-500 text-white border-amber-500" },
                  { id: "LATE", label: "Late", activeCls: "bg-indigo-600 text-white border-indigo-600" },
                ].map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    disabled={!canMark}
                    onClick={() => setRowStatus(r.student_id, opt.id)}
                    className={`py-2 text-xs font-bold border rounded-lg ${
                      r.draftStatus === opt.id
                        ? opt.activeCls
                        : "bg-slate-50 text-slate-700 border-slate-200"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              <input
                disabled={!canMark}
                value={r.draftRemarks}
                onChange={(e) => setRowRemarks(r.student_id, e.target.value)}
                placeholder="Add remark..."
                className="w-full px-3 py-1.5 text-xs border border-slate-200 rounded-lg bg-slate-50"
              />
            </div>
          ))
        )}
      </div>

      {/* Desktop Modern ERP Table */}
      <div className="hidden md:block bg-white border border-slate-200/80 rounded-xl shadow-2xs overflow-hidden">
        {isTeacher ? (
          <table className="w-full text-sm border-collapse">
            <thead className="bg-slate-50/90 border-b border-slate-200 text-slate-600 text-xs uppercase">
              <tr>
                <th className="text-left px-4 py-3 font-semibold w-14">#</th>
                <th className="text-left px-3 py-3 font-semibold">Student Name</th>
                <th className="text-right px-4 py-3 font-semibold">Present / Absent</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={3} className="px-4 py-10 text-center text-slate-500">
                    Loading class register...
                  </td>
                </tr>
              ) : filteredRows.length === 0 ? (
                <tr>
                  <td colSpan={3} className="px-4 py-10 text-center text-slate-500">
                    No students found in this class.
                  </td>
                </tr>
              ) : (
                filteredRows.map((r, idx) => (
                  <tr key={r.student_id} className="hover:bg-blue-50/30 transition-colors">
                    <td className="px-4 py-2.5 text-slate-500 font-mono text-xs">{idx + 1}</td>
                    <td className="px-3 py-2.5 font-semibold text-slate-900">{r.full_name}</td>
                    <td className="px-4 py-2.5 text-right">
                      <div className="inline-flex gap-2">
                        {[
                          { id: "PRESENT", label: "Present", activeCls: "bg-emerald-600 text-white border-emerald-600 shadow-2xs" },
                          { id: "ABSENT", label: "Absent", activeCls: "bg-red-600 text-white border-red-600 shadow-2xs" },
                          { id: "LATE", label: "Late", activeCls: "bg-amber-500 text-white border-amber-500 shadow-2xs" },
                        ].map((st) => (
                          <button
                            key={st.id}
                            type="button"
                            onClick={() => setRowStatus(r.student_id, st.id)}
                            className={`px-3.5 py-1.5 text-xs font-semibold border rounded-lg inline-flex items-center gap-1 ${
                              r.draftStatus === st.id
                                ? st.activeCls
                                : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
                            }`}
                          >
                            {r.draftStatus === st.id && st.id === "PRESENT" && <Check className="w-3.5 h-3.5" />}
                            {st.label}
                          </button>
                        ))}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm border-collapse">
                <thead className="bg-slate-50/90 border-b border-slate-200 text-slate-600 text-xs">
                  <tr>
                    <th className="text-left px-4 py-3 font-semibold w-12">#</th>
                    <th className="text-left px-3 py-3 font-semibold">Adm. No</th>
                    <th className="text-left px-3 py-3 font-semibold">Student Name</th>
                    <th className="text-left px-3 py-3 font-semibold">Class</th>
                    <th className="text-left px-3 py-3 font-semibold">Attendance Status</th>
                    <th className="text-left px-3 py-3 font-semibold">Remarks</th>
                    <th className="text-center px-4 py-3 font-semibold">WA Alert</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {loading ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-10 text-center text-slate-600 font-medium">
                        <RefreshCw className="w-5 h-5 animate-spin text-blue-600 inline mr-2" />
                        Loading student data...
                      </td>
                    </tr>
                  ) : paginatedRows.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-10 text-center text-slate-500">
                        No students found in this class.
                      </td>
                    </tr>
                  ) : (
                    paginatedRows.map((r, idx) => (
                      <tr key={r.student_id} className="hover:bg-blue-50/30 transition-colors">
                        <td className="px-4 py-2.5 text-slate-500 font-mono text-xs">{startNum + idx}</td>
                        <td className="px-3 py-2.5 font-mono text-xs text-slate-600">{r.admission_number}</td>
                        <td className="px-3 py-2.5 font-semibold text-slate-900">
                          <div className="flex items-center gap-2.5">
                            <StudentAvatar
                              studentId={r.student_id}
                              hasPhoto={r.has_photo}
                              name={r.full_name}
                              size="sm"
                            />
                            <span className="truncate max-w-[240px]">{r.full_name}</span>
                          </div>
                        </td>
                        <td className="px-3 py-2.5 text-xs font-medium text-slate-700 whitespace-nowrap">
                          {formatClassDiv(r.class_name, r.division_name)}
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="inline-flex gap-1.5">
                            {[
                              { id: "PRESENT", label: "Present", activeCls: "bg-emerald-600 text-white border-emerald-600 shadow-2xs" },
                              { id: "ABSENT", label: "Absent", activeCls: "bg-red-600 text-white border-red-600 shadow-2xs" },
                              { id: "LEAVE", label: "Leave", activeCls: "bg-amber-500 text-white border-amber-500 shadow-2xs" },
                              { id: "LATE", label: "Late", activeCls: "bg-indigo-600 text-white border-indigo-600 shadow-2xs" },
                            ].map((st) => (
                              <button
                                key={st.id}
                                type="button"
                                disabled={!canMark}
                                onClick={() => setRowStatus(r.student_id, st.id)}
                                className={`px-2.5 py-1 text-xs font-semibold border rounded-lg inline-flex items-center gap-1 transition-colors ${
                                  r.draftStatus === st.id
                                    ? st.activeCls
                                    : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
                                }`}
                              >
                                {r.draftStatus === st.id && st.id === "PRESENT" && <Check className="w-3 h-3" />}
                                {st.label}
                              </button>
                            ))}
                          </div>
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="relative flex items-center w-44">
                            <input
                              disabled={!canMark}
                              value={r.draftRemarks}
                              onChange={(e) => setRowRemarks(r.student_id, e.target.value)}
                              placeholder="Add remark..."
                              className="w-full pl-2.5 pr-7 py-1 text-xs border border-slate-200 rounded-lg bg-slate-50/70 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                            />
                            <Pencil className="w-3 h-3 text-slate-400 absolute right-2.5 pointer-events-none" />
                          </div>
                        </td>
                        <td className="px-4 py-2.5 text-center">
                          {r.draftStatus === "ABSENT" && userRole === "ADMIN" ? (
                            <button
                              type="button"
                              disabled={sendingWaId !== ""}
                              onClick={() => handleSendAbsentWhatsApp([r.student_id])}
                              title={`Send WhatsApp to ${r.whatsapp_number || r.guardian_mobile || "Parent"}`}
                              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold border ${
                                r.whatsapp_queued
                                  ? "bg-emerald-600 border-emerald-600 text-white"
                                  : "bg-emerald-50 border-emerald-200 text-emerald-700 hover:bg-emerald-100"
                              }`}
                            >
                              <Send className="w-3 h-3" />
                              <span>{sendingWaId === r.student_id ? "..." : r.whatsapp_queued ? "Resend" : "Send"}</span>
                            </button>
                          ) : (
                            <span
                              title={r.whatsapp_number || r.guardian_mobile || "No parent phone"}
                              className={`inline-flex items-center justify-center w-7 h-7 rounded-full border ${
                                r.whatsapp_queued
                                  ? "bg-emerald-600 border-emerald-600 text-white"
                                  : "bg-emerald-50 border-emerald-200 text-emerald-600"
                              }`}
                            >
                              <MessageCircle className="w-3.5 h-3.5" />
                            </span>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {/* Pagination Footer */}
            {filteredRows.length > 0 && (
              <div className="px-4 py-3 border-t border-slate-200/80 bg-slate-50/60 flex flex-wrap items-center justify-between gap-3 text-xs text-slate-600">
                <div>
                  Showing <strong>{startNum}</strong> – <strong>{endNum}</strong> of{" "}
                  <strong>{filteredRows.length}</strong> students
                </div>
                <div className="flex items-center gap-3">
                  <select
                    value={pageSize}
                    onChange={(e) => setPageSize(Number(e.target.value))}
                    className="px-2.5 py-1 border border-slate-200 rounded-lg bg-white text-slate-700 font-medium"
                  >
                    <option value={10}>10 per page</option>
                    <option value={25}>25 per page</option>
                    <option value={50}>50 per page</option>
                    <option value={0}>Show All</option>
                  </select>
                  {pageSize > 0 && (
                    <div className="inline-flex items-center gap-1">
                      <button
                        type="button"
                        disabled={page <= 1}
                        onClick={() => setPage((p) => Math.max(1, p - 1))}
                        className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-40 font-medium"
                      >
                        Prev
                      </button>
                      <span className="px-2.5 py-1 rounded-lg bg-blue-600 text-white font-bold">
                        {page} / {totalPages}
                      </span>
                      <button
                        type="button"
                        disabled={page >= totalPages}
                        onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                        className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 disabled:opacity-40 font-medium"
                      >
                        Next
                      </button>
                    </div>
                  )}
                </div>
              </div>
            )}
          </>
        )}
      </div>

      {/* Sticky Mobile PWA Save Bar */}
      {canMark && rows.length > 0 && (
        <div
          className={`sm:hidden fixed ${
            isTeacher ? "bottom-0 pb-[calc(0.625rem+env(safe-area-inset-bottom))]" : "bottom-14 pb-2.5"
          } inset-x-0 z-20 bg-white/95 backdrop-blur-xs border-t border-slate-200 px-3.5 pt-2.5 flex items-center justify-between gap-3 shadow-lg`}
        >
          <div className="text-sm font-bold text-slate-800 whitespace-nowrap">
            P: <span className="text-emerald-700">{isTeacher ? teacherPresentCount : summary.PRESENT}</span> · A:{" "}
            <span className="text-red-700">{isTeacher ? teacherAbsentRows.length : summary.ABSENT}</span>
            {isTeacher && teacherLateRows.length > 0 && (
              <>
                {" "}· L: <span className="text-amber-600">{teacherLateRows.length}</span>
              </>
            )}
          </div>
          <button
            type="button"
            disabled={saving || (isTeacher ? rows.length === 0 : summary.marked === 0)}
            onClick={handleSave}
            className="inline-flex items-center justify-center gap-1.5 px-5 py-3 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white text-sm font-bold rounded-xl min-h-[44px] shadow-xs"
          >
            <Save className="w-4 h-4" />
            {saving
              ? "Saving..."
              : isTeacher
              ? `Confirm Absent (${teacherAbsentRows.length})`
              : `Save Attendance (${summary.marked})`}
          </button>
        </div>
      )}

      {/* Teacher Absent List Confirmation Popup Modal */}
      {isTeacher && teacherConfirmOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/55 backdrop-blur-xs flex items-end sm:items-center justify-center p-0 sm:p-4">
          <div className="bg-white w-full sm:max-w-md rounded-t-2xl sm:rounded-2xl shadow-2xl border border-slate-200 overflow-hidden">
            <div className="px-4 py-3.5 bg-slate-900 text-white flex items-center justify-between">
              <div>
                <h3 className="text-sm sm:text-base font-bold">
                  Confirm Absent List · {assignedLabel}
                </h3>
                <p className="text-[11px] text-slate-300">
                  Date: {formattedActiveDate} · Tap Confirm to save live
                </p>
              </div>
              <button
                type="button"
                onClick={() => setTeacherConfirmOpen(false)}
                className="p-1 rounded-lg text-slate-300 hover:text-white hover:bg-white/10"
                aria-label="Close"
              >
                <XCircle className="w-5 h-5" />
              </button>
            </div>

            <div className="p-4 space-y-3 max-h-[65vh] overflow-y-auto">
              <div className="grid grid-cols-4 gap-2 text-center text-xs">
                <div className="rounded-xl bg-slate-100 py-2 px-1">
                  <div className="text-slate-500">Total</div>
                  <div className="text-base font-bold text-slate-900">{rows.length}</div>
                </div>
                <div className="rounded-xl bg-emerald-50 border border-emerald-200 py-2 px-1">
                  <div className="text-emerald-700">Present</div>
                  <div className="text-base font-bold text-emerald-800">{teacherPresentCount}</div>
                </div>
                <div className="rounded-xl bg-red-50 border border-red-200 py-2 px-1">
                  <div className="text-red-700">Absent</div>
                  <div className="text-base font-bold text-red-800">{teacherAbsentRows.length}</div>
                </div>
                <div className="rounded-xl bg-amber-50 border border-amber-200 py-2 px-1">
                  <div className="text-amber-700">Late</div>
                  <div className="text-base font-bold text-amber-800">{teacherLateRows.length}</div>
                </div>
              </div>

              <div className="text-[11px] text-slate-600 bg-blue-50 border border-blue-100 rounded-lg px-3 py-2">
                Other <strong>{teacherPresentCount}</strong> student(s) will be saved as{" "}
                <strong className="text-emerald-700">Present</strong> automatically.
              </div>

              {teacherAbsentRows.length === 0 ? (
                <div className="rounded-xl border border-emerald-200 bg-emerald-50/80 px-4 py-4 text-center space-y-1">
                  <div className="text-sm font-bold text-emerald-800">No Absent Students</div>
                  <div className="text-xs text-emerald-700">
                    {teacherLateRows.length > 0
                      ? `${teacherPresentCount} Present · ${teacherLateRows.length} Late`
                      : `All ${rows.length} students in ${assignedLabel} will be saved as Present.`}
                  </div>
                </div>
              ) : (
                <div className="border border-red-200 rounded-xl overflow-hidden">
                  <div className="px-3 py-2 bg-red-50 border-b border-red-200 text-xs font-bold text-red-900">
                    Absent Students ({teacherAbsentRows.length})
                  </div>
                  <div className="max-h-52 overflow-y-auto divide-y divide-slate-100">
                    {teacherAbsentRows.map((st, i) => (
                      <div key={st.student_id} className="px-3 py-2 flex items-center justify-between gap-2">
                        <div className="text-xs sm:text-sm font-bold text-slate-900">
                          {i + 1}. {st.full_name}
                        </div>
                        <button
                          type="button"
                          onClick={() => setRowStatus(st.student_id, "PRESENT")}
                          className="px-2.5 py-1 rounded-lg bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 text-emerald-800 text-[11px] font-semibold shrink-0"
                        >
                          Make Present
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {teacherLateRows.length > 0 && (
                <div className="border border-amber-200 rounded-xl overflow-hidden">
                  <div className="px-3 py-2 bg-amber-50 border-b border-amber-200 text-xs font-bold text-amber-900">
                    Late Students ({teacherLateRows.length})
                  </div>
                  <div className="max-h-40 overflow-y-auto divide-y divide-slate-100">
                    {teacherLateRows.map((st, i) => (
                      <div key={st.student_id} className="px-3 py-2 flex items-center justify-between gap-2">
                        <div className="text-xs sm:text-sm font-bold text-slate-900">
                          {i + 1}. {st.full_name}
                        </div>
                        <button
                          type="button"
                          onClick={() => setRowStatus(st.student_id, "PRESENT")}
                          className="px-2.5 py-1 rounded-lg bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 text-emerald-800 text-[11px] font-semibold shrink-0"
                        >
                          Make Present
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="px-4 py-3 bg-slate-50 border-t border-slate-200 flex items-center gap-2.5">
              <button
                type="button"
                disabled={saving}
                onClick={() => setTeacherConfirmOpen(false)}
                className="flex-1 py-2.5 px-3 rounded-xl border border-slate-300 bg-white hover:bg-slate-100 text-slate-700 text-xs sm:text-sm font-bold"
              >
                Back / Edit
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={confirmAndSaveTeacherAttendance}
                className="flex-2 py-2.5 px-4 rounded-xl bg-emerald-600 hover:bg-emerald-700 disabled:opacity-50 text-white text-xs sm:text-sm font-bold inline-flex items-center justify-center gap-1.5 shadow-xs"
              >
                <Check className="w-4 h-4" />
                {saving ? "Saving Live..." : "Confirm & Save Live"}
              </button>
            </div>
          </div>
        </div>
      )}
        </>
      )}
    </div>
  );
}
