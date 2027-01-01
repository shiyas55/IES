import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Bell,
  BookOpen,
  Building2,
  Calendar,
  CheckCircle2,
  LayoutGrid,
  MessageCircle,
  Phone,
  RefreshCw,
  Search,
  ShieldAlert,
  Table as TableIcon,
  UserCheck,
  UserMinus,
  Users,
} from "lucide-react";
import { campusApi } from "../../api/storeClient";

function formatCountdown(secs) {
  const s = Math.max(0, Number(secs || 0));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(m).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
}

function waUrl(phone) {
  const digits = String(phone || "").replace(/\D+/g, "");
  if (!digits) return "";
  const full = digits.length === 10 ? `91${digits}` : digits;
  return `https://wa.me/${full}`;
}

const ALERT_BADGE = {
  TEACHER_IN_CLASS: {
    label: "Tr Duty Active",
    pill: "bg-emerald-50 text-emerald-700 border-emerald-200",
    card: "border-emerald-200 bg-white hover:border-emerald-300",
  },
  SUBSTITUTE_ACTIVE: {
    label: "Sub Duty Assigned",
    pill: "bg-cyan-50 text-cyan-800 border-cyan-200",
    card: "border-cyan-200 bg-cyan-50/30 hover:border-cyan-400",
  },
  NO_TEACHER_ABSENT: {
    label: "No Teacher (Leave/Absent)",
    pill: "bg-red-100 text-red-800 border-red-300",
    card: "border-red-300 bg-red-50/60 hover:border-red-400",
  },
  NO_TEACHER_UNASSIGNED: {
    label: "No Tr Duty Set",
    pill: "bg-amber-100 text-amber-800 border-amber-300",
    card: "border-amber-200 bg-amber-50/40 hover:border-amber-400",
  },
  BREAK_TIME: {
    label: "Break / Assembly",
    pill: "bg-indigo-50 text-indigo-700 border-indigo-200",
    card: "border-indigo-200 bg-indigo-50/25",
  },
  FACILITY_OPEN: {
    label: "Facility / Office",
    pill: "bg-blue-50 text-blue-700 border-blue-200",
    card: "border-slate-200 bg-white hover:border-blue-300",
  },
};

export default function School3DPlanPage({ userRole, onOpenTimetable }) {
  const isAdmin = userRole === "ADMIN";
  const todayIso = new Date().toLocaleDateString("en-CA");
  const [date, setDate] = useState(todayIso);
  const [selectedPeriodId, setSelectedPeriodId] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [countdown, setCountdown] = useState(0);

  // Main board views: cards | table | leave_duties | free_teachers
  const [viewMode, setViewMode] = useState("cards");
  const [roomFilter, setRoomFilter] = useState("ALL"); // ALL | CLASSROOM | FACILITY | ALERTS | SUB
  const [floorFilter, setFloorFilter] = useState("ALL");
  const [search, setSearch] = useState("");

  // Selected room / duty inspector (acts as Check Free Teachers panel!)
  const [selectedRoomId, setSelectedRoomId] = useState("");
  const [selectedDutyKey, setSelectedDutyKey] = useState("");
  const [freeCheckFilter, setFreeCheckFilter] = useState("FREE_ONLY"); // FREE_ONLY | MATCH_ONLY | ALL
  const [freeSearch, setFreeSearch] = useState("");

  // Quick Mark Teacher Leave controls
  const [quickLeaveTeacherId, setQuickLeaveTeacherId] = useState("");
  const [slotTeacherId, setSlotTeacherId] = useState("");
  const [slotSubject, setSlotSubject] = useState("");
  const [busyAction, setBusyAction] = useState(false);

  const loadLiveState = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await campusApi.liveState({
        date,
        period_id: selectedPeriodId || undefined,
      });
      setData(res);
      setCountdown(res.next_bell_in_seconds || 0);
      if (!selectedRoomId && res.rooms?.length) {
        const firstAlert = res.no_teacher_alerts?.[0] || res.rooms[0];
        setSelectedRoomId(firstAlert.id);
      }
    } catch (err) {
      setError(err.message || "Unable to load School Plan & Duty status.");
    } finally {
      setLoading(false);
    }
  }, [date, selectedPeriodId, selectedRoomId]);

  useEffect(() => {
    loadLiveState();
  }, [loadLiveState]);

  useEffect(() => {
    const tick = setInterval(() => {
      setCountdown((c) => (c > 0 ? c - 1 : 0));
    }, 1000);
    const poll = setInterval(() => {
      if (document.visibilityState === "visible") loadLiveState();
    }, 30000);
    return () => {
      clearInterval(tick);
      clearInterval(poll);
    };
  }, [loadLiveState]);

  const rooms = data?.rooms || [];
  const leaveDuties = data?.leave_duties || [];
  const teachersDir = data?.teachers_directory || [];

  const selectedRoom = useMemo(
    () => rooms.find((r) => r.id === selectedRoomId) || rooms[0] || null,
    [rooms, selectedRoomId]
  );

  const selectedLeaveDuty = useMemo(
    () => leaveDuties.find((d) => d.slot_key === selectedDutyKey) || null,
    [leaveDuties, selectedDutyKey]
  );

  useEffect(() => {
    if (!selectedRoom) return;
    setSlotTeacherId(selectedRoom.scheduled_teacher?.id ? String(selectedRoom.scheduled_teacher.id) : "");
    setSlotSubject(selectedRoom.subject || "");
  }, [selectedRoom?.id, selectedRoom?.scheduled_teacher?.id, selectedRoom?.subject]);

  // Filtered rooms for Cards / Class Table
  const filteredRooms = useMemo(() => {
    const q = search.trim().toLowerCase();
    return rooms.filter((r) => {
      if (floorFilter !== "ALL" && Number(r.floor) !== Number(floorFilter)) return false;
      if (roomFilter === "CLASSROOM" && r.room_type !== "CLASSROOM") return false;
      if (roomFilter === "FACILITY" && r.room_type === "CLASSROOM") return false;
      if (roomFilter === "ALERTS" && !["NO_TEACHER_ABSENT", "NO_TEACHER_UNASSIGNED"].includes(r.alert_state)) return false;
      if (roomFilter === "SUB" && r.alert_state !== "SUBSTITUTE_ACTIVE") return false;
      if (q) {
        const hay = `${r.name} ${r.subject} ${r.scheduled_teacher?.full_name || ""} ${r.substitute_teacher?.full_name || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [rooms, floorFilter, roomFilter, search]);

  // Active target for the "Check Free Teachers & Sub Duty" side panel
  const inspectorTarget = useMemo(() => {
    if (selectedLeaveDuty) {
      return {
        mode: "LEAVE_DUTY",
        roomId: selectedLeaveDuty.room_id,
        roomName: selectedLeaveDuty.room_name,
        floor: selectedLeaveDuty.floor,
        periodId: selectedLeaveDuty.period_id,
        periodName: `${selectedLeaveDuty.period_name} (${selectedLeaveDuty.start_time}–${selectedLeaveDuty.end_time})`,
        subject: selectedLeaveDuty.subject,
        scheduledTeacher: selectedLeaveDuty.leave_teacher,
        substituteTeacher: selectedLeaveDuty.substitute_teacher,
        candidates: selectedLeaveDuty.free_candidates || [],
        roomObj: rooms.find((r) => r.id === selectedLeaveDuty.room_id) || null,
      };
    }
    if (!selectedRoom) return null;
    const periodObj = data?.active_period;
    const subjLow = (selectedRoom.subject || "").trim().toLowerCase();
    const cands = teachersDir
      .filter((t) => !t.is_official && !t.is_absent_or_leave)
      .map((t) => {
        const teachesCls = (t.teaches_room_ids || []).includes(selectedRoom.id);
        const sameSubj = Boolean(
          subjLow &&
            subjLow !== "class teacher hour" &&
            subjLow !== "classroom" &&
            (t.subjects || []).some((s) => subjLow.includes(s.toLowerCase()) || s.toLowerCase().includes(subjLow))
        );
        return {
          ...t,
          is_free: t.is_free_now,
          busy_in_period: t.busy_room || "",
          teaches_this_class: teachesCls,
          same_subject: sameSubj,
        };
      })
      .sort((a, b) => {
        if (a.is_free !== b.is_free) return a.is_free ? -1 : 1;
        const aScore = (a.teaches_this_class ? 2 : 0) + (a.same_subject ? 3 : 0);
        const bScore = (b.teaches_this_class ? 2 : 0) + (b.same_subject ? 3 : 0);
        if (aScore !== bScore) return bScore - aScore;
        if ((a.duties_today_count || 0) !== (b.duties_today_count || 0)) {
          return (a.duties_today_count || 0) - (b.duties_today_count || 0);
        }
        return (a.full_name || "").localeCompare(b.full_name || "");
      });

    return {
      mode: "ROOM",
      roomId: selectedRoom.id,
      roomName: selectedRoom.name,
      floor: selectedRoom.floor,
      periodId: periodObj?.id || "",
      periodName: periodObj ? `${periodObj.name} (${periodObj.start_time}–${periodObj.end_time})` : "Selected Period",
      subject: selectedRoom.subject,
      scheduledTeacher: selectedRoom.scheduled_teacher,
      substituteTeacher: selectedRoom.substitute_teacher,
      candidates: cands,
      roomObj: selectedRoom,
    };
  }, [selectedLeaveDuty, selectedRoom, rooms, data?.active_period, teachersDir]);

  const filteredCandidates = useMemo(() => {
    const list = inspectorTarget?.candidates || [];
    const q = freeSearch.trim().toLowerCase();
    return list.filter((t) => {
      if (freeCheckFilter === "FREE_ONLY" && !t.is_free) return false;
      if (freeCheckFilter === "MATCH_ONLY" && (!t.is_free || (!t.same_subject && !t.teaches_this_class))) return false;
      if (q) {
        const hay = `${t.full_name} ${(t.subjects || []).join(" ")} ${t.department_name}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [inspectorTarget, freeCheckFilter, freeSearch]);

  const handleAssignSubstitute = async (roomId, periodId, origTeacherId, subTeacherId) => {
    if (!roomId || !periodId) return;
    setBusyAction(true);
    setMsg("");
    try {
      await campusApi.assignSubstitute({
        date,
        room_id: roomId,
        period_id: periodId,
        original_teacher_id: origTeacherId || null,
        substitute_teacher_id: subTeacherId || null,
        reason: "Sub Duty Assigned",
      });
      setMsg(subTeacherId ? "Sub Duty assigned successfully." : "Sub Duty cleared.");
      await loadLiveState();
    } catch (err) {
      alert(err.message || "Failed to assign Sub Duty.");
    } finally {
      setBusyAction(false);
    }
  };

  const handleSaveSlot = async () => {
    if (!inspectorTarget?.roomId || !inspectorTarget?.periodId) return;
    setBusyAction(true);
    setMsg("");
    try {
      await campusApi.upsertSlot({
        room_id: inspectorTarget.roomId,
        period_id: inspectorTarget.periodId,
        day_of_week: "ALL",
        teacher_id: slotTeacherId || null,
        subject: slotSubject,
      });
      setMsg(`Saved Tr Duty for ${inspectorTarget.roomName}.`);
      await loadLiveState();
    } catch (err) {
      alert(err.message || "Failed to update Tr Duty.");
    } finally {
      setBusyAction(false);
    }
  };

  const handleMarkLeave = async (teacherId, statusCode) => {
    if (!teacherId) return;
    const label = statusCode === "L" ? "ON LEAVE" : statusCode === "A" ? "ABSENT" : "PRESENT";
    setBusyAction(true);
    setMsg("");
    try {
      const res = await campusApi.markTeacherLeave({
        date,
        teacher_id: teacherId,
        status: statusCode,
        reason: `Marked ${label} in Class & Sub Duty Plan`,
      });
      setMsg(`${res.teacher_name} marked ${label} for ${date}.`);
      setQuickLeaveTeacherId("");
      await loadLiveState();
    } catch (err) {
      alert(err.message || "Failed to update teacher leave status.");
    } finally {
      setBusyAction(false);
    }
  };

  const counts = data?.counts || {};
  const alerts = data?.no_teacher_alerts || [];
  const leaveTeachersToday = data?.leave_teachers_today || [];

  return (
    <div className="space-y-4">
      {/* Header Banner */}
      <div className="rounded-2xl bg-gradient-to-r from-[#0a235a] via-[#102d6e] to-[#0c1a3d] text-white p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-500/20 border border-emerald-400/40 text-emerald-200 text-[11px] font-bold">
              <Building2 className="w-3.5 h-3.5" /> Local PC Only · Class &amp; Sub Duty Plan
            </span>
            {data?.active_period && (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-amber-400/20 border border-amber-300/40 text-amber-200 text-[11px] font-bold">
                <Bell className="w-3.5 h-3.5" />
                {data.bell_status_label}
                {countdown > 0 && ` · Next bell in ${formatCountdown(countdown)}`}
              </span>
            )}
          </div>
          <h2 className="text-lg sm:text-xl font-bold tracking-tight">
            School Class Plan · Teacher Duty, Leave &amp; Sub Duty Checker
          </h2>
          <p className="text-xs text-blue-100/80">
            View every Class, Lab &amp; Office in Cards/Table, spot Leave Teachers&apos; duties by Bell Time, and check which Present teachers are FREE (same class or other subject) for Sub Duty.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <div className="flex items-center gap-1 bg-white/10 border border-white/15 rounded-xl px-2.5 py-1.5">
            <Calendar className="w-3.5 h-3.5 text-blue-200" />
            <input
              type="date"
              value={date}
              onChange={(e) => setDate(e.target.value)}
              className="bg-transparent text-white font-semibold outline-none"
            />
          </div>

          <select
            value={selectedPeriodId}
            onChange={(e) => {
              setSelectedPeriodId(e.target.value);
              setSelectedDutyKey("");
            }}
            className="px-2.5 py-1.5 rounded-xl bg-white text-slate-900 font-semibold border border-white/30"
          >
            <option value="">Live Bell Now ({data?.now_display || "Now"})</option>
            {(data?.all_periods || []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.start_time}–{p.end_time}){p.is_live ? " ★ LIVE" : ""}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={loadLiveState}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-500 font-semibold"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
          {onOpenTimetable && (
            <button
              type="button"
              onClick={onOpenTimetable}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-white/15 hover:bg-white/25 font-semibold"
            >
              <Bell className="w-3.5 h-3.5" />
              Edit Timetable
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm font-medium">
          {error}
        </div>
      )}
      {msg && (
        <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-semibold">
          {msg}
        </div>
      )}

      {/* KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 text-xs">
        <div className="rounded-xl bg-white border border-slate-200 p-3 shadow-2xs">
          <div className="text-slate-500 font-medium">All Classes / Rooms</div>
          <div className="text-xl font-bold text-slate-900 mt-0.5">{counts.total_rooms || 0}</div>
        </div>
        <div className="rounded-xl bg-emerald-50/60 border border-emerald-200 p-3 shadow-2xs">
          <div className="text-emerald-700 font-medium">Tr Duty Active</div>
          <div className="text-xl font-bold text-emerald-800 mt-0.5">{counts.teacher_in_class || 0}</div>
        </div>
        <div className="rounded-xl bg-cyan-50/60 border border-cyan-200 p-3 shadow-2xs">
          <div className="text-cyan-700 font-medium">Sub Duty Assigned</div>
          <div className="text-xl font-bold text-cyan-800 mt-0.5">{counts.substitute_active || 0}</div>
        </div>
        <div className="rounded-xl bg-red-50 border border-red-200 p-3 shadow-2xs">
          <div className="text-red-700 font-semibold">Leave Duties Pending Sub</div>
          <div className="text-xl font-bold text-red-700 mt-0.5">
            {counts.leave_duties_pending || 0}
            {counts.leave_duties_total > 0 && (
              <span className="text-xs font-normal text-red-600"> / {counts.leave_duties_total} today</span>
            )}
          </div>
        </div>
        <div className="rounded-xl bg-blue-50 border border-blue-200 p-3 shadow-2xs col-span-2 sm:col-span-1">
          <div className="text-blue-700 font-medium">Free Present Teachers</div>
          <div className="text-xl font-bold text-blue-900 mt-0.5">{counts.free_teachers_now || 0}</div>
        </div>
      </div>

      {/* Quick Mark Leave + Urgent Alert Strip */}
      <div className="bg-white border border-slate-200 rounded-xl p-3 shadow-2xs flex flex-wrap items-center justify-between gap-2 text-xs">
        {isAdmin && (
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-bold text-slate-700">Quick Mark Teacher Leave:</span>
            <select
              value={quickLeaveTeacherId}
              onChange={(e) => setQuickLeaveTeacherId(e.target.value)}
              className="px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white min-w-[180px]"
            >
              <option value="">Select Teacher...</option>
              {teachersDir.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.full_name} ({t.attendance_status})
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={!quickLeaveTeacherId || busyAction}
              onClick={() => handleMarkLeave(quickLeaveTeacherId, "L")}
              className="px-2.5 py-1.5 rounded-lg bg-red-600 hover:bg-red-700 disabled:opacity-40 text-white font-semibold"
            >
              Make Leave
            </button>
            <button
              type="button"
              disabled={!quickLeaveTeacherId || busyAction}
              onClick={() => handleMarkLeave(quickLeaveTeacherId, "P")}
              className="px-2.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 text-white font-semibold"
            >
              Mark Present
            </button>
          </div>
        )}

        {leaveTeachersToday.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="font-bold text-red-700 flex items-center gap-1">
              <ShieldAlert className="w-3.5 h-3.5" /> On Leave / Absent ({leaveTeachersToday.length}):
            </span>
            {leaveTeachersToday.map((lt) => (
              <button
                key={lt.id}
                type="button"
                onClick={() => setViewMode("leave_duties")}
                className="px-2 py-0.5 rounded-full bg-red-50 border border-red-200 text-red-800 font-semibold hover:bg-red-100"
              >
                {lt.full_name} ({lt.attendance_status})
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Mode Switcher & Filters Toolbar */}
      <div className="bg-white border border-slate-200 rounded-xl p-2.5 shadow-2xs flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="inline-flex flex-wrap border border-slate-200 rounded-lg p-0.5 bg-slate-50 gap-0.5">
          {[
            { id: "cards", label: "Class Cards", icon: LayoutGrid },
            { id: "table", label: "Class Table", icon: TableIcon },
            { id: "leave_duties", label: `Leave & Sub Duties (${counts.leave_duties_total || 0})`, icon: ShieldAlert },
            { id: "free_teachers", label: `Free Teachers Check (${counts.free_teachers_now || 0})`, icon: Users },
          ].map((t) => {
            const Icon = t.icon;
            const active = viewMode === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setViewMode(t.id)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md font-semibold ${
                  active ? "bg-slate-900 text-white shadow-2xs" : "text-slate-700 hover:bg-white"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {t.label}
              </button>
            );
          })}
        </div>

        {(viewMode === "cards" || viewMode === "table") && (
          <div className="flex flex-wrap items-center gap-1.5">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search class, teacher, subject..."
                className="pl-7 pr-2.5 py-1 rounded-lg border border-slate-200 bg-slate-50 focus:bg-white w-48"
              />
            </div>
            <select
              value={roomFilter}
              onChange={(e) => setRoomFilter(e.target.value)}
              className="px-2 py-1 rounded-lg border border-slate-200 bg-white font-semibold"
            >
              <option value="ALL">All Rooms ({rooms.length})</option>
              <option value="CLASSROOM">Classrooms Only</option>
              <option value="FACILITY">Labs / Office / Store</option>
              <option value="ALERTS">No-Teacher Alerts ({alerts.length})</option>
              <option value="SUB">Sub Duty Active</option>
            </select>
            <select
              value={floorFilter}
              onChange={(e) => setFloorFilter(e.target.value)}
              className="px-2 py-1 rounded-lg border border-slate-200 bg-white font-semibold"
            >
              <option value="ALL">All Floors</option>
              <option value="0">Ground (KG / Office / Store)</option>
              <option value="1">1st Floor (Primary &amp; Comp Lab)</option>
              <option value="2">2nd Floor (High &amp; Sci Lab)</option>
            </select>
          </div>
        )}
      </div>

      {/* Main Content Grid: Left Board + Right Free-Teacher & Duty Checker */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <div className="lg:col-span-7 xl:col-span-8 space-y-3">
          {/* 1) CLASS CARDS VIEW */}
          {viewMode === "cards" && (
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-2.5">
              {filteredRooms.map((r) => {
                const style = ALERT_BADGE[r.alert_state] || ALERT_BADGE.FACILITY_OPEN;
                const isSel = selectedRoom?.id === r.id && !selectedLeaveDuty;
                const eff = r.effective_teacher || r.scheduled_teacher;
                return (
                  <div
                    key={r.id}
                    onClick={() => {
                      setSelectedLeaveDuty(null);
                      setSelectedDutyKey("");
                      setSelectedRoomId(r.id);
                    }}
                    className={`cursor-pointer rounded-xl border p-3 transition-all space-y-2 ${
                      isSel ? "ring-2 ring-blue-600 border-blue-400 bg-blue-50/40" : style.card
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="font-bold text-sm text-slate-900">{r.name}</div>
                        <div className="text-[10px] text-slate-500">
                          Floor {r.floor} · {r.subject}
                        </div>
                      </div>
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border shrink-0 ${style.pill}`}>
                        {style.label}
                      </span>
                    </div>

                    <div className="rounded-lg bg-slate-50/90 border border-slate-200/70 p-2 text-xs space-y-1">
                      <div className="flex items-center justify-between gap-1">
                        <span className="text-[10px] font-semibold text-slate-500">Tr Duty:</span>
                        <span className="font-bold text-slate-800 truncate">
                          {r.scheduled_teacher ? r.scheduled_teacher.full_name : "Unassigned"}
                        </span>
                      </div>
                      {r.scheduled_teacher && (
                        <div className="flex items-center justify-between text-[10px]">
                          <span className="text-slate-500">Attendance:</span>
                          <span
                            className={`font-bold ${
                              r.scheduled_teacher.is_absent_or_leave ? "text-red-700" : "text-emerald-700"
                            }`}
                          >
                            {r.scheduled_teacher.attendance_status}
                            {r.scheduled_teacher.actual_in ? ` (${r.scheduled_teacher.actual_in})` : ""}
                          </span>
                        </div>
                      )}
                      {r.substitute_teacher && (
                        <div className="flex items-center justify-between text-[10px] pt-0.5 border-t border-cyan-200 text-cyan-800 font-bold">
                          <span>Sub Duty:</span>
                          <span>{r.substitute_teacher.full_name}</span>
                        </div>
                      )}
                    </div>

                    <div className="flex items-center justify-between gap-2 text-[11px]">
                      {r.student_stats?.total > 0 ? (
                        <div className="flex gap-1.5 font-semibold">
                          <span className="text-emerald-700">P:{r.student_stats.present}</span>
                          <span className="text-red-700">A:{r.student_stats.absent}</span>
                          <span className="text-slate-500">/ {r.student_stats.total}</span>
                        </div>
                      ) : (
                        <span className="text-[10px] text-slate-400">{r.building}</span>
                      )}

                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedDutyKey("");
                          setSelectedRoomId(r.id);
                        }}
                        className="px-2 py-0.5 rounded bg-slate-900 hover:bg-slate-800 text-white text-[10px] font-semibold"
                      >
                        {r.alert_state === "NO_TEACHER_ABSENT" || r.alert_state === "NO_TEACHER_UNASSIGNED"
                          ? "Check Free Tr / Sub"
                          : eff?.phone_number
                          ? `Inspect · ${eff.phone_number}`
                          : "Inspect"}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* 2) CLASS TABLE VIEW */}
          {viewMode === "table" && (
            <div className="bg-white border border-slate-200 rounded-xl overflow-hidden shadow-2xs">
              <div className="overflow-x-auto max-h-[68vh] overflow-y-auto">
                <table className="w-full text-xs border-collapse">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 sticky top-0">
                    <tr>
                      <th className="text-left px-3 py-2 font-semibold">Class / Room</th>
                      <th className="text-left px-2.5 py-2 font-semibold">Subject</th>
                      <th className="text-left px-2.5 py-2 font-semibold">Tr Duty (Scheduled)</th>
                      <th className="text-left px-2.5 py-2 font-semibold">Sub Duty</th>
                      <th className="text-left px-2.5 py-2 font-semibold">Status</th>
                      <th className="text-center px-2 py-2 font-semibold">Students</th>
                      <th className="text-right px-3 py-2 font-semibold">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredRooms.map((r) => {
                      const style = ALERT_BADGE[r.alert_state] || ALERT_BADGE.FACILITY_OPEN;
                      const isSel = selectedRoom?.id === r.id && !selectedLeaveDuty;
                      return (
                        <tr
                          key={r.id}
                          onClick={() => {
                            setSelectedDutyKey("");
                            setSelectedRoomId(r.id);
                          }}
                          className={`cursor-pointer ${isSel ? "bg-blue-50/70" : "hover:bg-slate-50"}`}
                        >
                          <td className="px-3 py-2 font-bold text-slate-900 whitespace-nowrap">
                            <div>{r.name}</div>
                            <div className="text-[10px] font-normal text-slate-500">Floor {r.floor}</div>
                          </td>
                          <td className="px-2.5 py-2 text-slate-700">{r.subject}</td>
                          <td className="px-2.5 py-2">
                            {r.scheduled_teacher ? (
                              <div>
                                <span className="font-semibold text-slate-900">{r.scheduled_teacher.full_name}</span>
                                <span
                                  className={`ml-1 text-[10px] font-bold ${
                                    r.scheduled_teacher.is_absent_or_leave ? "text-red-600" : "text-emerald-700"
                                  }`}
                                >
                                  ({r.scheduled_teacher.attendance_status})
                                </span>
                              </div>
                            ) : (
                              <span className="text-slate-400">Unassigned</span>
                            )}
                          </td>
                          <td className="px-2.5 py-2">
                            {r.substitute_teacher ? (
                              <span className="font-bold text-cyan-800">{r.substitute_teacher.full_name}</span>
                            ) : (
                              <span className="text-slate-400">—</span>
                            )}
                          </td>
                          <td className="px-2.5 py-2 whitespace-nowrap">
                            <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${style.pill}`}>
                              {style.label}
                            </span>
                          </td>
                          <td className="px-2 py-2 text-center whitespace-nowrap">
                            {r.student_stats?.total > 0 ? (
                              <span className="font-semibold">
                                <span className="text-emerald-700">{r.student_stats.present}</span>/
                                <span className="text-red-700">{r.student_stats.absent}</span>
                              </span>
                            ) : (
                              "—"
                            )}
                          </td>
                          <td className="px-3 py-2 text-right whitespace-nowrap">
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                setSelectedDutyKey("");
                                setSelectedRoomId(r.id);
                              }}
                              className="px-2.5 py-1 rounded bg-slate-900 hover:bg-slate-800 text-white text-[10px] font-semibold"
                            >
                              Check Free Tr
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* 3) LEAVE TEACHERS & ALL THEIR DUTIES ACROSS BELL PERIODS */}
          {viewMode === "leave_duties" && (
            <div className="bg-white border border-slate-200 rounded-xl p-3.5 shadow-2xs space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">
                    Leave / Absent Teachers&apos; Duties Today ({date})
                  </h3>
                  <p className="text-[11px] text-slate-500">
                    Every class &amp; period assigned to teachers on Leave/Absent today. Click &ldquo;Check Free Tr&rdquo; to find a free teacher for that exact time &amp; subject.
                  </p>
                </div>
              </div>

              {leaveDuties.length === 0 ? (
                <div className="py-8 text-center text-xs text-slate-500 border border-slate-100 rounded-xl">
                  No scheduled class duties belong to Leave / Absent teachers for {date}.
                </div>
              ) : (
                <div className="overflow-x-auto border border-slate-200 rounded-xl">
                  <table className="w-full text-xs border-collapse">
                    <thead className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <tr>
                        <th className="text-left px-3 py-2 font-semibold">Bell Period</th>
                        <th className="text-left px-2.5 py-2 font-semibold">Class</th>
                        <th className="text-left px-2.5 py-2 font-semibold">Subject</th>
                        <th className="text-left px-2.5 py-2 font-semibold">Leave Teacher</th>
                        <th className="text-left px-2.5 py-2 font-semibold">Sub Duty</th>
                        <th className="text-right px-3 py-2 font-semibold">Check Free Tr</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {leaveDuties.map((d) => {
                        const isSel = selectedDutyKey === d.slot_key;
                        const freeCnt = (d.free_candidates || []).filter((c) => c.is_free).length;
                        return (
                          <tr
                            key={d.slot_key}
                            onClick={() => setSelectedDutyKey(d.slot_key)}
                            className={`cursor-pointer ${isSel ? "bg-blue-50/70" : "hover:bg-slate-50"}`}
                          >
                            <td className="px-3 py-2 whitespace-nowrap">
                              <div className="font-bold text-slate-900">{d.period_name}</div>
                              <div className="text-[10px] font-mono text-slate-500">
                                {d.start_time}–{d.end_time}
                              </div>
                            </td>
                            <td className="px-2.5 py-2 font-bold text-slate-900">{d.room_name}</td>
                            <td className="px-2.5 py-2 text-slate-700">{d.subject}</td>
                            <td className="px-2.5 py-2">
                              <span className="font-semibold text-red-700">{d.leave_teacher?.full_name}</span>
                              <span className="ml-1 text-[10px] px-1.5 py-0.5 rounded bg-red-50 text-red-700 font-bold">
                                {d.leave_teacher?.attendance_status}
                              </span>
                            </td>
                            <td className="px-2.5 py-2">
                              {d.substitute_teacher ? (
                                <span className="px-2 py-0.5 rounded-full bg-cyan-50 border border-cyan-200 text-cyan-800 font-bold">
                                  {d.substitute_teacher.full_name}
                                </span>
                              ) : (
                                <span className="px-2 py-0.5 rounded-full bg-red-100 text-red-800 font-bold text-[10px]">
                                  Needs Sub Duty
                                </span>
                              )}
                            </td>
                            <td className="px-3 py-2 text-right whitespace-nowrap">
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setSelectedDutyKey(d.slot_key);
                                }}
                                className="px-2.5 py-1 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-[10px] font-semibold"
                              >
                                {freeCnt} Free Tr
                              </button>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* 4) ALL FREE TEACHERS NOW TABLE */}
          {viewMode === "free_teachers" && (
            <div className="bg-white border border-slate-200 rounded-xl overflow-hidden shadow-2xs">
              <div className="px-3.5 py-2.5 border-b border-slate-200 flex items-center justify-between text-xs">
                <span className="font-bold text-slate-900">
                  All Teaching Staff Availability — {data?.active_period?.name || "Selected Period"}
                </span>
                <span className="text-slate-500">
                  Sorted by Free First
                </span>
              </div>
              <div className="overflow-x-auto max-h-[66vh] overflow-y-auto">
                <table className="w-full text-xs border-collapse">
                  <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 sticky top-0">
                    <tr>
                      <th className="text-left px-3 py-2 font-semibold">Teacher</th>
                      <th className="text-left px-2.5 py-2 font-semibold">Attendance</th>
                      <th className="text-left px-2.5 py-2 font-semibold">Availability Now</th>
                      <th className="text-left px-2.5 py-2 font-semibold">Subjects Taught</th>
                      <th className="text-center px-2 py-2 font-semibold">Duties Today</th>
                      <th className="text-right px-3 py-2 font-semibold">Leave / Phone</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {[...teachersDir]
                      .filter((t) => !t.is_official)
                      .sort((a, b) => (a.is_free_now === b.is_free_now ? (a.duties_today_count || 0) - (b.duties_today_count || 0) : a.is_free_now ? -1 : 1))
                      .map((t) => (
                        <tr key={t.id} className="hover:bg-slate-50">
                          <td className="px-3 py-2 font-bold text-slate-900">{t.full_name}</td>
                          <td className="px-2.5 py-2">
                            <span
                              className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                                t.is_absent_or_leave
                                  ? "bg-red-50 text-red-700 border-red-200"
                                  : "bg-emerald-50 text-emerald-700 border-emerald-200"
                              }`}
                            >
                              {t.attendance_status}
                              {t.actual_in ? ` · ${t.actual_in}` : ""}
                            </span>
                          </td>
                          <td className="px-2.5 py-2">
                            {t.is_absent_or_leave ? (
                              <span className="text-red-600 font-semibold">Absent / On Leave</span>
                            ) : t.busy_room ? (
                              <span className="text-amber-700 font-medium">
                                Busy: {t.busy_room} {t.busy_subject ? `(${t.busy_subject})` : ""}
                              </span>
                            ) : (
                              <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-bold text-[10px]">
                                FREE NOW
                              </span>
                            )}
                          </td>
                          <td className="px-2.5 py-2 text-slate-600">
                            {(t.subjects || []).length ? t.subjects.join(", ") : "—"}
                          </td>
                          <td className="px-2 py-2 text-center font-bold text-slate-700">
                            {t.duties_today_count || 0}
                          </td>
                          <td className="px-3 py-2 text-right whitespace-nowrap space-x-1">
                            {t.phone_number && (
                              <a
                                href={`tel:${t.phone_number}`}
                                className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-mono text-[10px]"
                              >
                                {t.phone_number}
                              </a>
                            )}
                            {isAdmin && (
                              <button
                                type="button"
                                onClick={() => handleMarkLeave(t.id, t.is_absent_or_leave ? "P" : "L")}
                                className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                                  t.is_absent_or_leave
                                    ? "bg-emerald-100 text-emerald-800"
                                    : "bg-red-100 text-red-700"
                                }`}
                              >
                                {t.is_absent_or_leave ? "Mark Present" : "Make Leave"}
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>

        {/* Right Panel: Free Teachers & Sub Duty Checker + Room Details */}
        <div className="lg:col-span-5 xl:col-span-4 space-y-3">
          {inspectorTarget ? (
            <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-2xs space-y-3 text-xs">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="text-[10px] uppercase tracking-wider font-bold text-blue-700">
                    {inspectorTarget.mode === "LEAVE_DUTY" ? "Leave Duty Cover Check" : `Floor ${inspectorTarget.floor} · ${inspectorTarget.periodName}`}
                  </span>
                  <h3 className="text-base font-bold text-slate-900 mt-0.5">
                    {inspectorTarget.roomName}
                  </h3>
                  <div className="text-[11px] text-slate-600 flex items-center gap-1">
                    <BookOpen className="w-3 h-3 text-slate-400" />
                    Subject: <strong>{inspectorTarget.subject}</strong> · {inspectorTarget.periodName}
                  </div>
                </div>
                {inspectorTarget.mode === "LEAVE_DUTY" && (
                  <button
                    type="button"
                    onClick={() => setSelectedDutyKey("")}
                    className="px-2 py-1 rounded border border-slate-200 text-[10px] font-semibold text-slate-600 hover:bg-slate-50"
                  >
                    Room View
                  </button>
                )}
              </div>

              {/* Scheduled Tr Duty Card */}
              {inspectorTarget.scheduledTeacher ? (
                <div className="rounded-xl bg-slate-50 border border-slate-200 p-3 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <div className="text-[10px] font-semibold text-slate-500">SCHEDULED TR DUTY</div>
                      <div className="text-sm font-bold text-slate-900">
                        {inspectorTarget.scheduledTeacher.full_name}
                      </div>
                      <div className="text-[11px] text-slate-600">
                        Attendance:{" "}
                        <span
                          className={`font-bold ${
                            inspectorTarget.scheduledTeacher.is_absent_or_leave ? "text-red-700" : "text-emerald-700"
                          }`}
                        >
                          {inspectorTarget.scheduledTeacher.attendance_status}
                        </span>
                        {inspectorTarget.scheduledTeacher.actual_in && ` (In ${inspectorTarget.scheduledTeacher.actual_in})`}
                      </div>
                    </div>

                    {isAdmin && (
                      <button
                        type="button"
                        disabled={busyAction}
                        onClick={() =>
                          handleMarkLeave(
                            inspectorTarget.scheduledTeacher.id,
                            inspectorTarget.scheduledTeacher.is_absent_or_leave ? "P" : "L"
                          )
                        }
                        className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg font-semibold ${
                          inspectorTarget.scheduledTeacher.is_absent_or_leave
                            ? "bg-emerald-100 hover:bg-emerald-200 text-emerald-900"
                            : "bg-red-100 hover:bg-red-200 text-red-800"
                        }`}
                      >
                        {inspectorTarget.scheduledTeacher.is_absent_or_leave ? (
                          <>
                            <UserCheck className="w-3 h-3" /> Mark Present
                          </>
                        ) : (
                          <>
                            <UserMinus className="w-3 h-3" /> Make Leave
                          </>
                        )}
                      </button>
                    )}
                  </div>

                  {inspectorTarget.scheduledTeacher.phone_number && (
                    <div className="flex gap-1.5">
                      <a
                        href={`tel:${inspectorTarget.scheduledTeacher.phone_number}`}
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-900 text-white font-mono text-[10px]"
                      >
                        <Phone className="w-3 h-3" /> {inspectorTarget.scheduledTeacher.phone_number}
                      </a>
                      <a
                        href={waUrl(inspectorTarget.scheduledTeacher.phone_number)}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-emerald-600 text-white text-[10px] font-semibold"
                      >
                        <MessageCircle className="w-3 h-3" /> WhatsApp
                      </a>
                    </div>
                  )}

                  {inspectorTarget.substituteTeacher && (
                    <div className="flex items-center justify-between gap-2 pt-2 border-t border-cyan-200 text-cyan-900">
                      <div>
                        <span className="text-[10px] font-bold uppercase text-cyan-700">Assigned Sub Duty:</span>
                        <div className="font-bold">{inspectorTarget.substituteTeacher.full_name}</div>
                      </div>
                      {isAdmin && (
                        <button
                          type="button"
                          disabled={busyAction}
                          onClick={() =>
                            handleAssignSubstitute(
                              inspectorTarget.roomId,
                              inspectorTarget.periodId,
                              inspectorTarget.scheduledTeacher?.id,
                              null
                            )
                          }
                          className="px-2 py-1 rounded bg-white border border-cyan-300 text-cyan-800 text-[10px] font-semibold hover:bg-cyan-50"
                        >
                          Clear Sub
                        </button>
                      )}
                    </div>
                  )}
                </div>
              ) : (
                <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 text-amber-900 font-medium flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  No Tr Duty scheduled for this period yet.
                </div>
              )}

              {/* FREE TEACHERS CHECK FOR THIS CLASS / SUBJECT / PERIOD */}
              {inspectorTarget.periodId && (
                <div className="rounded-xl border border-blue-200 bg-blue-50/30 p-3 space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <div className="font-bold text-slate-900 flex items-center gap-1.5">
                      <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                      Check Free Teachers ({inspectorTarget.periodName})
                    </div>
                    <span className="text-[10px] font-semibold text-blue-800">
                      {(inspectorTarget.candidates || []).filter((c) => c.is_free).length} Free
                    </span>
                  </div>

                  <div className="flex flex-wrap gap-1">
                    {[
                      { id: "FREE_ONLY", label: "All Free" },
                      { id: "MATCH_ONLY", label: "Same Class / Subject" },
                      { id: "ALL", label: "Include Busy" },
                    ].map((f) => (
                      <button
                        key={f.id}
                        type="button"
                        onClick={() => setFreeCheckFilter(f.id)}
                        className={`px-2 py-1 rounded-md text-[10px] font-semibold border ${
                          freeCheckFilter === f.id
                            ? "bg-blue-700 text-white border-blue-700"
                            : "bg-white text-slate-700 border-slate-200"
                        }`}
                      >
                        {f.label}
                      </button>
                    ))}
                    <input
                      type="text"
                      value={freeSearch}
                      onChange={(e) => setFreeSearch(e.target.value)}
                      placeholder="Filter name / subject..."
                      className="flex-1 min-w-[110px] px-2 py-1 rounded-md border border-slate-200 bg-white text-[11px]"
                    />
                  </div>

                  <div className="divide-y divide-slate-200/70 max-h-72 overflow-y-auto bg-white rounded-lg border border-slate-200">
                    {filteredCandidates.length === 0 ? (
                      <div className="p-3 text-center text-[11px] text-slate-500">
                        No matching teachers for this filter. Try &ldquo;All Free&rdquo;.
                      </div>
                    ) : (
                      filteredCandidates.map((cand) => (
                        <div key={cand.id} className="p-2 flex items-center justify-between gap-2">
                          <div className="min-w-0 space-y-0.5">
                            <div className="flex flex-wrap items-center gap-1">
                              <span className="font-bold text-slate-900 truncate">{cand.full_name}</span>
                              {cand.is_free ? (
                                <span className="px-1.5 py-0.2 rounded bg-emerald-100 text-emerald-800 text-[9px] font-bold">
                                  FREE
                                </span>
                              ) : (
                                <span className="px-1.5 py-0.2 rounded bg-amber-100 text-amber-800 text-[9px] font-bold">
                                  Busy: {cand.busy_in_period}
                                </span>
                              )}
                              {cand.same_subject && (
                                <span className="px-1.5 py-0.2 rounded bg-blue-100 text-blue-800 text-[9px] font-bold">
                                  ★ Same Subject
                                </span>
                              )}
                              {cand.teaches_this_class && (
                                <span className="px-1.5 py-0.2 rounded bg-purple-100 text-purple-800 text-[9px] font-bold">
                                  ★ Teaches Class
                                </span>
                              )}
                            </div>
                            <div className="text-[10px] text-slate-500 truncate">
                              {(cand.subjects || []).length ? `Subj: ${cand.subjects.join(", ")}` : "Other subjects"} ·{" "}
                              {cand.duties_today_count || 0} duties today
                            </div>
                          </div>

                          {isAdmin && (
                            <button
                              type="button"
                              disabled={busyAction}
                              onClick={() =>
                                handleAssignSubstitute(
                                  inspectorTarget.roomId,
                                  inspectorTarget.periodId,
                                  inspectorTarget.scheduledTeacher?.id,
                                  cand.id
                                )
                              }
                              className={`px-2 py-1 rounded-lg text-[10px] font-bold shrink-0 ${
                                inspectorTarget.substituteTeacher?.id === cand.id
                                  ? "bg-cyan-700 text-white"
                                  : "bg-slate-900 hover:bg-slate-800 text-white"
                              }`}
                            >
                              {inspectorTarget.substituteTeacher?.id === cand.id ? "Assigned" : "Assign Sub"}
                            </button>
                          )}
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}

              {/* Student Attendance Box (for Classrooms) */}
              {inspectorTarget.roomObj?.student_stats?.total > 0 && (
                <div className="rounded-xl border border-slate-200 p-2.5 space-y-1">
                  <div className="font-bold text-slate-700 flex items-center justify-between text-[11px]">
                    <span>Students Today ({date})</span>
                    <span>
                      Class Tr: {inspectorTarget.roomObj.class_teacher_name || "—"}{" "}
                      {inspectorTarget.roomObj.class_teacher_phone && `(${inspectorTarget.roomObj.class_teacher_phone})`}
                    </span>
                  </div>
                  <div className="grid grid-cols-4 gap-1.5 text-center pt-1">
                    <div className="rounded-lg bg-slate-100 p-1.5">
                      <div className="text-[10px] text-slate-500">Total</div>
                      <div className="font-bold text-slate-900">{inspectorTarget.roomObj.student_stats.total}</div>
                    </div>
                    <div className="rounded-lg bg-emerald-50 p-1.5">
                      <div className="text-[10px] text-emerald-700">Present</div>
                      <div className="font-bold text-emerald-800">{inspectorTarget.roomObj.student_stats.present}</div>
                    </div>
                    <div className="rounded-lg bg-red-50 p-1.5">
                      <div className="text-[10px] text-red-700">Absent</div>
                      <div className="font-bold text-red-800">{inspectorTarget.roomObj.student_stats.absent}</div>
                    </div>
                    <div className="rounded-lg bg-amber-50 p-1.5">
                      <div className="text-[10px] text-amber-700">Late</div>
                      <div className="font-bold text-amber-800">{inspectorTarget.roomObj.student_stats.late}</div>
                    </div>
                  </div>
                </div>
              )}

              {/* Permanent Tr Duty Quick Edit */}
              {isAdmin && inspectorTarget.periodId && (
                <div className="rounded-xl border border-slate-200 p-3 space-y-2">
                  <div className="font-bold text-slate-800">
                    Set Permanent Tr Duty ({inspectorTarget.periodName})
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                    <select
                      value={slotTeacherId}
                      onChange={(e) => setSlotTeacherId(e.target.value)}
                      className="px-2 py-1.5 rounded-lg border border-slate-300 bg-white"
                    >
                      <option value="">Unassigned</option>
                      {teachersDir.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.full_name} ({t.department_name})
                        </option>
                      ))}
                    </select>
                    <input
                      type="text"
                      value={slotSubject}
                      onChange={(e) => setSlotSubject(e.target.value)}
                      placeholder="Subject (e.g. Maths)"
                      className="px-2 py-1.5 rounded-lg border border-slate-300"
                    />
                  </div>
                  <button
                    type="button"
                    disabled={busyAction}
                    onClick={handleSaveSlot}
                    className="w-full py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-semibold"
                  >
                    Save Tr Duty
                  </button>
                </div>
              )}

              {/* Official Staff List for Office / Store / Principal */}
              {inspectorTarget.roomObj?.staff_list?.length > 0 && (
                <div className="rounded-xl border border-slate-200 p-3 space-y-2">
                  <div className="font-bold text-slate-800 flex items-center gap-1.5">
                    <Users className="w-3.5 h-3.5 text-blue-600" />
                    Official &amp; Office Staff ({inspectorTarget.roomObj.staff_list.length})
                  </div>
                  <div className="divide-y divide-slate-100 max-h-48 overflow-y-auto">
                    {inspectorTarget.roomObj.staff_list.map((st) => (
                      <div key={st.id} className="py-1.5 flex items-center justify-between gap-2">
                        <div className="min-w-0">
                          <div className="font-semibold text-slate-900 truncate">{st.full_name}</div>
                          <div className="text-[10px] text-slate-500">
                            {st.designation || st.department_name} ·{" "}
                            <span className={st.is_absent_or_leave ? "text-red-600 font-bold" : "text-emerald-700 font-bold"}>
                              {st.attendance_status}
                            </span>
                            {st.actual_in ? ` (${st.actual_in})` : ""}
                          </div>
                        </div>
                        <div className="flex items-center gap-1 shrink-0">
                          {st.phone_number && (
                            <a
                              href={`tel:${st.phone_number}`}
                              className="px-2 py-0.5 rounded bg-slate-100 text-slate-800 font-mono text-[10px]"
                            >
                              {st.phone_number}
                            </a>
                          )}
                          {isAdmin && (
                            <button
                              type="button"
                              onClick={() => handleMarkLeave(st.id, st.is_absent_or_leave ? "P" : "L")}
                              className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                                st.is_absent_or_leave
                                  ? "bg-emerald-100 text-emerald-800"
                                  : "bg-red-100 text-red-700"
                              }`}
                            >
                              {st.is_absent_or_leave ? "Present" : "Leave"}
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="bg-white border border-slate-200 rounded-xl p-6 text-center text-xs text-slate-500">
              Select any Class Card, Row, or Leave Duty to check Free Teachers and assign Sub Duty.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
