import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Bell,
  Building2,
  Calendar,
  Camera,
  Compass,
  Download,
  Eye,
  Layers,
  Map as MapIcon,
  MessageCircle,
  Phone,
  Play,
  Pause,
  RefreshCw,
  ShieldAlert,
  Square,
  UserCheck,
  UserMinus,
  Users,
  Video,
} from "lucide-react";
import { campusApi } from "../../api/storeClient";
import School3DCampus from "../../components/School3DCampus";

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

export default function School3DPlanPage({ userRole, onOpenTimetable }) {
  const isAdmin = userRole === "ADMIN";
  const todayIso = new Date().toLocaleDateString("en-CA");
  const [date, setDate] = useState(todayIso);
  const [selectedPeriodId, setSelectedPeriodId] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const [selectedRoomId, setSelectedRoomId] = useState("");
  const [floorFilter, setFloorFilter] = useState("ALL");
  const [exploded, setExploded] = useState(false);
  const [autoRoam, setAutoRoam] = useState(false);
  const [droneTour, setDroneTour] = useState(false);
  const [recordingPct, setRecordingPct] = useState(0);
  const [isRecording, setIsRecording] = useState(false);
  const [showPlanGuide, setShowPlanGuide] = useState(false);
  const [showLabels, setShowLabels] = useState(true);
  const [viewMode, setViewMode] = useState("3d"); // 3d | grid
  const [cameraPreset, setCameraPreset] = useState({ type: "ISO", ts: 0 });
  const [countdown, setCountdown] = useState(0);
  const campusRef = useRef(null);

  // Quick room actions state
  const [subTeacherId, setSubTeacherId] = useState("");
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
      setError(err.message || "Unable to load Local School 3D Plan.");
    } finally {
      setLoading(false);
    }
  }, [date, selectedPeriodId, selectedRoomId]);

  useEffect(() => {
    loadLiveState();
  }, [loadLiveState]);

  // Live bell countdown + 30s auto-refresh
  useEffect(() => {
    const tick = setInterval(() => {
      setCountdown((c) => (c > 0 ? c - 1 : 0));
    }, 1000);
    const poll = setInterval(() => {
      if (document.visibilityState === "visible") {
        loadLiveState();
      }
    }, 30000);
    return () => {
      clearInterval(tick);
      clearInterval(poll);
    };
  }, [loadLiveState]);

  const rooms = data?.rooms || [];
  const selectedRoom = useMemo(
    () => rooms.find((r) => r.id === selectedRoomId) || rooms[0] || null,
    [rooms, selectedRoomId]
  );

  useEffect(() => {
    if (!selectedRoom) return;
    setSubTeacherId(selectedRoom.substitute_teacher?.id ? String(selectedRoom.substitute_teacher.id) : "");
    setSlotTeacherId(selectedRoom.scheduled_teacher?.id ? String(selectedRoom.scheduled_teacher.id) : "");
    setSlotSubject(selectedRoom.subject || "");
  }, [selectedRoom?.id, selectedRoom?.scheduled_teacher?.id, selectedRoom?.substitute_teacher?.id, selectedRoom?.subject]);

  const freeFirstTeachers = useMemo(() => {
    const list = [...(data?.teachers_directory || [])];
    return list.sort((a, b) => {
      const aFree = !a.is_absent_or_leave && !a.busy_room ? 0 : !a.is_absent_or_leave ? 1 : 2;
      const bFree = !b.is_absent_or_leave && !b.busy_room ? 0 : !b.is_absent_or_leave ? 1 : 2;
      if (aFree !== bFree) return aFree - bFree;
      return (a.full_name || "").localeCompare(b.full_name || "");
    });
  }, [data?.teachers_directory]);

  const focusRoom = (roomObj) => {
    if (!roomObj) return;
    setSelectedRoomId(roomObj.id);
    setAutoRoam(false);
    setCameraPreset({ type: "FOCUS", room: roomObj, ts: Date.now() });
  };

  const handleAssignSubstitute = async (teacherIdToSet) => {
    if (!selectedRoom || !data?.active_period) return;
    setBusyAction(true);
    setMsg("");
    try {
      await campusApi.assignSubstitute({
        date,
        room_id: selectedRoom.id,
        period_id: data.active_period.id,
        original_teacher_id: selectedRoom.scheduled_teacher?.id || null,
        substitute_teacher_id: teacherIdToSet || null,
        reason: "3D School Plan Substitution",
      });
      setMsg(teacherIdToSet ? `Substitute teacher assigned for ${selectedRoom.name}.` : "Substitute cleared.");
      await loadLiveState();
    } catch (err) {
      alert(err.message || "Failed to assign substitute.");
    } finally {
      setBusyAction(false);
    }
  };

  const handleSaveSlot = async () => {
    if (!selectedRoom || !data?.active_period) return;
    setBusyAction(true);
    setMsg("");
    try {
      await campusApi.upsertSlot({
        room_id: selectedRoom.id,
        period_id: data.active_period.id,
        day_of_week: "ALL",
        teacher_id: slotTeacherId || null,
        subject: slotSubject,
      });
      setMsg(`Saved timetable slot for ${selectedRoom.name} (${data.active_period.name}).`);
      await loadLiveState();
    } catch (err) {
      alert(err.message || "Failed to update timetable slot.");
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
        reason: `Marked ${label} in 3D School Plan`,
      });
      setMsg(`${res.teacher_name} marked ${label} for ${date}.`);
      await loadLiveState();
    } catch (err) {
      alert(err.message || "Failed to update teacher leave status.");
    } finally {
      setBusyAction(false);
    }
  };

  const counts = data?.counts || {};
  const alerts = data?.no_teacher_alerts || [];

  return (
    <div className="space-y-4">
      {/* Live Bell & Local PC Banner */}
      <div className="rounded-2xl bg-gradient-to-r from-[#0a235a] via-[#102d6e] to-[#0c1a3d] text-white p-4 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-500/20 border border-emerald-400/40 text-emerald-200 text-[11px] font-bold">
              <Building2 className="w-3.5 h-3.5" /> Local PC Only · 3D School Live Plan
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
            Irshad English School — Interactive 3D Campus &amp; Live Classrooms
          </h2>
          <p className="text-xs text-blue-100/80">
            See which teacher is inside every class at the current bell time, spot No-Teacher / Leave alerts instantly, view Labs &amp; Official Staff, and assign substitutes.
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
            onChange={(e) => setSelectedPeriodId(e.target.value)}
            className="px-2.5 py-1.5 rounded-xl bg-white text-slate-900 font-semibold border border-white/30"
            title="Select Bell Period to view"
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
          <div className="text-slate-500 font-medium">All Campus Rooms</div>
          <div className="text-xl font-bold text-slate-900 mt-0.5">{counts.total_rooms || 0}</div>
        </div>
        <div className="rounded-xl bg-emerald-50/60 border border-emerald-200 p-3 shadow-2xs">
          <div className="text-emerald-700 font-medium">Teacher In Class</div>
          <div className="text-xl font-bold text-emerald-800 mt-0.5">{counts.teacher_in_class || 0}</div>
        </div>
        <div className="rounded-xl bg-cyan-50/60 border border-cyan-200 p-3 shadow-2xs">
          <div className="text-cyan-700 font-medium">Substitute Active</div>
          <div className="text-xl font-bold text-cyan-800 mt-0.5">{counts.substitute_active || 0}</div>
        </div>
        <div className="rounded-xl bg-red-50 border border-red-200 p-3 shadow-2xs">
          <div className="text-red-700 font-semibold">No Teacher (Leave/Absent)</div>
          <div className="text-xl font-bold text-red-700 mt-0.5">{counts.no_teacher_absent || 0}</div>
        </div>
        <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 shadow-2xs col-span-2 sm:col-span-1">
          <div className="text-amber-700 font-medium">Unassigned Period</div>
          <div className="text-xl font-bold text-amber-800 mt-0.5">{counts.no_teacher_unassigned || 0}</div>
        </div>
      </div>

      {/* Red No-Teacher Alert Chips */}
      {alerts.length > 0 && (
        <div className="bg-red-50/80 border border-red-200 rounded-xl p-3 space-y-2">
          <div className="flex items-center gap-1.5 text-xs font-bold text-red-800">
            <ShieldAlert className="w-4 h-4 text-red-600" />
            Classes Without Teacher Right Now ({alerts.length}) — Click to Fly 3D Camera &amp; Assign Cover
          </div>
          <div className="flex flex-wrap gap-1.5">
            {alerts.map((a) => (
              <button
                key={a.id}
                type="button"
                onClick={() => focusRoom(a)}
                className={`px-2.5 py-1 rounded-lg text-xs font-semibold border transition-colors ${
                  a.alert_state === "NO_TEACHER_ABSENT"
                    ? "bg-red-600 text-white border-red-700 hover:bg-red-700"
                    : "bg-amber-100 text-amber-900 border-amber-300 hover:bg-amber-200"
                }`}
              >
                {a.name}
                {a.scheduled_teacher?.full_name ? ` · ${a.scheduled_teacher.full_name} (${a.scheduled_teacher.attendance_status})` : " · Unassigned"}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* 3D Toolbar Controls */}
      <div className="bg-white border border-slate-200 rounded-xl p-2.5 shadow-2xs flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-1.5">
          {[
            { id: "ALL", label: "All Floors" },
            { id: 0, label: "Ground (KG / Office / Store)" },
            { id: 1, label: "1st Floor (Primary & Comp Lab)" },
            { id: 2, label: "2nd Floor (High & Sci Lab)" },
          ].map((fl) => (
            <button
              key={String(fl.id)}
              type="button"
              onClick={() => setFloorFilter(fl.id)}
              className={`px-2.5 py-1 rounded-lg font-semibold border ${
                String(floorFilter) === String(fl.id)
                  ? "bg-slate-900 text-white border-slate-900"
                  : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
              }`}
            >
              {fl.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => setViewMode((v) => (v === "3d" ? "grid" : "3d"))}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-200 bg-slate-50 hover:bg-slate-100 font-semibold text-slate-800"
          >
            <Layers className="w-3.5 h-3.5" />
            {viewMode === "3d" ? "Floor Cards View" : "3D School View"}
          </button>

          {viewMode === "3d" && (
            <>
              <button
                type="button"
                onClick={() => {
                  setAutoRoam(false);
                  setDroneTour((v) => !v);
                }}
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg font-semibold border ${
                  droneTour
                    ? "bg-sky-600 text-white border-sky-600"
                    : "bg-sky-50 text-sky-900 border-sky-200 hover:bg-sky-100"
                }`}
              >
                <Video className="w-3.5 h-3.5" />
                {droneTour ? "Stop Drone Tour" : "Drone Tour"}
              </button>

              {!isRecording ? (
                <button
                  type="button"
                  onClick={() => {
                    try {
                      setAutoRoam(false);
                      setDroneTour(true);
                      setIsRecording(true);
                      setRecordingPct(1);
                      campusRef.current?.startDroneVideoRecording({ durationSec: 14 });
                    } catch (err) {
                      setIsRecording(false);
                      setRecordingPct(0);
                      alert(err.message || "Could not start video recording.");
                    }
                  }}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg font-semibold bg-emerald-600 hover:bg-emerald-700 text-white shadow-2xs"
                  title="Fly Drone Tour around the entire 3D school and download WebM video"
                >
                  <Download className="w-3.5 h-3.5" />
                  Download Drone Video
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => {
                    campusRef.current?.stopDroneVideoRecording();
                  }}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg font-semibold bg-red-600 hover:bg-red-700 text-white animate-pulse"
                >
                  <Square className="w-3 h-3" />
                  Recording {recordingPct}% · Save Now
                </button>
              )}

              <button
                type="button"
                onClick={() => campusRef.current?.downloadSnapshot()}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 font-semibold text-slate-700"
                title="Save 3D School Plan PNG Image"
              >
                <Camera className="w-3.5 h-3.5" />
                Photo
              </button>

              <button
                type="button"
                onClick={() => {
                  setDroneTour(false);
                  setAutoRoam((v) => !v);
                }}
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg font-semibold border ${
                  autoRoam
                    ? "bg-blue-600 text-white border-blue-600"
                    : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
                }`}
              >
                {autoRoam ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                Auto-Roam
              </button>
              <button
                type="button"
                onClick={() => setExploded((v) => !v)}
                className={`px-2.5 py-1 rounded-lg font-semibold border ${
                  exploded
                    ? "bg-indigo-600 text-white border-indigo-600"
                    : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
                }`}
              >
                Split Floors
              </button>
              <button
                type="button"
                onClick={() => setShowLabels((v) => !v)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 font-semibold text-slate-700"
              >
                <Eye className="w-3.5 h-3.5" />
                {showLabels ? "Hide Labels" : "Show Labels"}
              </button>
              <button
                type="button"
                onClick={() => {
                  setAutoRoam(false);
                  setDroneTour(false);
                  setCameraPreset({ type: "ISO", ts: Date.now() });
                }}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 font-semibold text-slate-700"
              >
                <Compass className="w-3.5 h-3.5" /> 3D Iso
              </button>
              <button
                type="button"
                onClick={() => {
                  setAutoRoam(false);
                  setDroneTour(false);
                  setCameraPreset({ type: "TOP", ts: Date.now() });
                }}
                className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 font-semibold text-slate-700"
              >
                Top Plan
              </button>
              <button
                type="button"
                onClick={() => {
                  setAutoRoam(false);
                  setDroneTour(false);
                  setCameraPreset({ type: "GATE", ts: Date.now() });
                }}
                className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 font-semibold text-slate-700"
              >
                Front Gate
              </button>
              <button
                type="button"
                onClick={() => setShowPlanGuide((v) => !v)}
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border font-semibold ${
                  showPlanGuide
                    ? "bg-amber-50 border-amber-300 text-amber-900"
                    : "bg-white border-slate-200 text-slate-700 hover:bg-slate-50"
                }`}
              >
                <MapIcon className="w-3.5 h-3.5" /> School Plan Idea
              </button>
            </>
          )}
        </div>
      </div>

      {showPlanGuide && (
        <div className="bg-blue-50/70 border border-blue-200 rounded-xl p-3 text-xs text-slate-800 grid grid-cols-1 sm:grid-cols-4 gap-2.5">
          <div className="bg-white rounded-lg p-2.5 border border-blue-100">
            <div className="font-bold text-blue-900">1. Admin &amp; Lab Wing (West)</div>
            <div className="text-[11px] text-slate-600 mt-0.5">
              Ground: Principal Room, Official Staff Office, School Store, Teachers Staff Room · 1st: Computer Lab &amp; Library · 2nd: Science Lab.
            </div>
          </div>
          <div className="bg-white rounded-lg p-2.5 border border-blue-100">
            <div className="font-bold text-blue-900">2. Courtyard &amp; Gate (Center)</div>
            <div className="text-[11px] text-slate-600 mt-0.5">
              Main Irshad English School Archway, Assembly Stage &amp; Flagpole, Yellow School Bus bay, and 3-Floor Staircase Tower.
            </div>
          </div>
          <div className="bg-white rounded-lg p-2.5 border border-blue-100">
            <div className="font-bold text-blue-900">3. Academic Block (Center-East)</div>
            <div className="text-[11px] text-slate-600 mt-0.5">
              Ground: LKG &amp; UKG · 1st Floor: Primary (Classes 1–4) · 2nd Floor: Upper Primary &amp; High School (Classes 5–10) + Live Teacher Status.
            </div>
          </div>
          <div className="bg-white rounded-lg p-2.5 border border-blue-100">
            <div className="font-bold text-blue-900">4. Sports Turf &amp; Drone Video</div>
            <div className="text-[11px] text-slate-600 mt-0.5">
              East Playground Turf. Click <strong>Download Drone Video</strong> to record a 14-sec 3D flyover (.webm) with live bell &amp; room counts!
            </div>
          </div>
        </div>
      )}

      {/* Main 3D / Grid + Inspector Split */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <div className="lg:col-span-8">
          {viewMode === "3d" ? (
            <School3DCampus
              ref={campusRef}
              rooms={rooms}
              selectedRoomId={selectedRoom?.id || ""}
              onSelectRoom={(id) => {
                setDroneTour(false);
                const found = rooms.find((r) => r.id === id);
                focusRoom(found);
              }}
              floorFilter={floorFilter}
              exploded={exploded}
              autoRoam={autoRoam}
              droneTour={droneTour}
              cameraPreset={cameraPreset}
              showLabels={showLabels}
              hudMeta={{
                date,
                bellLabel: data?.bell_status_label || "",
                counts,
              }}
              onRecordingProgress={(pct) => setRecordingPct(pct)}
              onRecordingComplete={() => {
                setIsRecording(false);
                setDroneTour(false);
                setMsg("Drone 3D School Tour video downloaded (.webm)!");
              }}
            />
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-2.5">
              {rooms
                .filter((r) => floorFilter === "ALL" || Number(r.floor) === Number(floorFilter))
                .map((r) => {
                  const isAlert = r.alert_state === "NO_TEACHER_ABSENT";
                  const isUn = r.alert_state === "NO_TEACHER_UNASSIGNED";
                  const isSub = r.alert_state === "SUBSTITUTE_ACTIVE";
                  const isSel = r.id === selectedRoom?.id;
                  return (
                    <button
                      key={r.id}
                      type="button"
                      onClick={() => setSelectedRoomId(r.id)}
                      className={`text-left rounded-xl border p-3 transition-all space-y-1.5 ${
                        isSel
                          ? "ring-2 ring-blue-500 border-blue-400 bg-blue-50/40"
                          : isAlert
                          ? "border-red-300 bg-red-50/80"
                          : isUn
                          ? "border-amber-300 bg-amber-50/60"
                          : isSub
                          ? "border-cyan-300 bg-cyan-50/50"
                          : "border-emerald-200 bg-white hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-1">
                        <span className="font-bold text-sm text-slate-900 truncate">{r.name}</span>
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 font-semibold">
                          Floor {r.floor}
                        </span>
                      </div>
                      <div className="text-xs text-slate-700">
                        {isAlert
                          ? `NO TEACHER (${r.scheduled_teacher?.full_name || "Leave"})`
                          : isSub
                          ? `Sub: ${r.substitute_teacher?.full_name}`
                          : r.effective_teacher?.full_name || r.subject}
                      </div>
                      {r.student_stats?.total > 0 && (
                        <div className="text-[11px] font-semibold flex gap-2">
                          <span className="text-emerald-700">P:{r.student_stats.present}</span>
                          <span className="text-red-700">A:{r.student_stats.absent}</span>
                          <span className="text-slate-500">Total:{r.student_stats.total}</span>
                        </div>
                      )}
                    </button>
                  );
                })}
            </div>
          )}
        </div>

        {/* Right Side Room & Official Staff Inspector */}
        <div className="lg:col-span-4 space-y-3">
          {selectedRoom ? (
            <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-2xs space-y-3 text-xs">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="text-[10px] uppercase tracking-wider font-bold text-blue-700">
                    {selectedRoom.building} · Floor {selectedRoom.floor} · {selectedRoom.room_type}
                  </span>
                  <h3 className="text-base font-bold text-slate-900 mt-0.5">{selectedRoom.name}</h3>
                </div>
                <span
                  className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                    selectedRoom.alert_state === "NO_TEACHER_ABSENT"
                      ? "bg-red-100 text-red-800 border-red-300"
                      : selectedRoom.alert_state === "NO_TEACHER_UNASSIGNED"
                      ? "bg-amber-100 text-amber-800 border-amber-300"
                      : selectedRoom.alert_state === "SUBSTITUTE_ACTIVE"
                      ? "bg-cyan-100 text-cyan-800 border-cyan-300"
                      : "bg-emerald-100 text-emerald-800 border-emerald-300"
                  }`}
                >
                  {selectedRoom.alert_state.replace(/_/g, " ")}
                </span>
              </div>

              {/* Current / Scheduled Teacher & Phone Actions */}
              {selectedRoom.effective_teacher || selectedRoom.scheduled_teacher ? (
                <div className="rounded-xl bg-slate-50 border border-slate-200 p-3 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <div className="text-[10px] font-semibold text-slate-500">
                        {selectedRoom.substitute_teacher ? "ACTIVE SUBSTITUTE" : "IN CLASS / SCHEDULED"}
                      </div>
                      <div className="text-sm font-bold text-slate-900">
                        {(selectedRoom.effective_teacher || selectedRoom.scheduled_teacher).full_name}
                      </div>
                      <div className="text-[11px] text-slate-600">
                        {selectedRoom.subject} · Attendance:{" "}
                        <span className="font-bold">
                          {(selectedRoom.effective_teacher || selectedRoom.scheduled_teacher).attendance_status}
                        </span>
                        {(selectedRoom.effective_teacher || selectedRoom.scheduled_teacher).actual_in &&
                          ` (In ${(selectedRoom.effective_teacher || selectedRoom.scheduled_teacher).actual_in})`}
                      </div>
                    </div>
                  </div>

                  {selectedRoom.substitute_teacher && selectedRoom.scheduled_teacher && (
                    <div className="text-[11px] text-red-700 bg-red-50 border border-red-200 rounded-lg px-2 py-1">
                      Scheduled Teacher: <strong>{selectedRoom.scheduled_teacher.full_name}</strong> (
                      {selectedRoom.scheduled_teacher.attendance_status})
                    </div>
                  )}

                  {/* Phone Call / WhatsApp + Mark Leave Buttons */}
                  <div className="flex flex-wrap items-center gap-1.5 pt-1">
                    {(selectedRoom.effective_teacher?.phone_number || selectedRoom.phone_ext) && (
                      <>
                        <a
                          href={`tel:${selectedRoom.effective_teacher?.phone_number || selectedRoom.phone_ext}`}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-900 text-white font-semibold"
                        >
                          <Phone className="w-3 h-3" />
                          {selectedRoom.effective_teacher?.phone_number || selectedRoom.phone_ext}
                        </a>
                        <a
                          href={waUrl(selectedRoom.effective_teacher?.phone_number || selectedRoom.phone_ext)}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-600 text-white font-semibold"
                        >
                          <MessageCircle className="w-3 h-3" /> WhatsApp
                        </a>
                      </>
                    )}
                    {isAdmin && selectedRoom.scheduled_teacher && (
                      <>
                        {selectedRoom.scheduled_teacher.is_absent_or_leave ? (
                          <button
                            type="button"
                            disabled={busyAction}
                            onClick={() => handleMarkLeave(selectedRoom.scheduled_teacher.id, "P")}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-100 hover:bg-emerald-200 text-emerald-900 font-semibold"
                          >
                            <UserCheck className="w-3 h-3" /> Mark Present
                          </button>
                        ) : (
                          <button
                            type="button"
                            disabled={busyAction}
                            onClick={() => handleMarkLeave(selectedRoom.scheduled_teacher.id, "L")}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-red-100 hover:bg-red-200 text-red-800 font-semibold"
                          >
                            <UserMinus className="w-3 h-3" /> Make Leave
                          </button>
                        )}
                      </>
                    )}
                  </div>
                </div>
              ) : (
                <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 text-amber-900 font-medium flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  No teacher assigned for {data?.active_period?.name || "this period"} yet.
                </div>
              )}

              {/* Student Attendance Live Box */}
              {selectedRoom.student_stats?.total > 0 && (
                <div className="rounded-xl border border-slate-200 p-2.5 space-y-1">
                  <div className="font-bold text-slate-700 flex items-center justify-between">
                    <span>Student Attendance ({date})</span>
                    <span>
                      Class Tr: {selectedRoom.class_teacher_name || "—"}{" "}
                      {selectedRoom.class_teacher_phone && `(${selectedRoom.class_teacher_phone})`}
                    </span>
                  </div>
                  <div className="grid grid-cols-4 gap-1.5 text-center pt-1">
                    <div className="rounded-lg bg-slate-100 p-1.5">
                      <div className="text-[10px] text-slate-500">Total</div>
                      <div className="font-bold text-slate-900">{selectedRoom.student_stats.total}</div>
                    </div>
                    <div className="rounded-lg bg-emerald-50 p-1.5">
                      <div className="text-[10px] text-emerald-700">Present</div>
                      <div className="font-bold text-emerald-800">{selectedRoom.student_stats.present}</div>
                    </div>
                    <div className="rounded-lg bg-red-50 p-1.5">
                      <div className="text-[10px] text-red-700">Absent</div>
                      <div className="font-bold text-red-800">{selectedRoom.student_stats.absent}</div>
                    </div>
                    <div className="rounded-lg bg-amber-50 p-1.5">
                      <div className="text-[10px] text-amber-700">Late</div>
                      <div className="font-bold text-amber-800">{selectedRoom.student_stats.late}</div>
                    </div>
                  </div>
                </div>
              )}

              {/* Substitute Teacher Assignment (when Absent/Leave/Unassigned or Admin wants cover) */}
              {isAdmin && data?.active_period && (
                <div className="rounded-xl border border-blue-100 bg-blue-50/40 p-3 space-y-2">
                  <div className="font-bold text-slate-800">
                    Assign Substitute Cover ({data.active_period.name})
                  </div>
                  <div className="flex gap-1.5">
                    <select
                      value={subTeacherId}
                      onChange={(e) => setSubTeacherId(e.target.value)}
                      className="flex-1 min-w-0 px-2 py-1.5 rounded-lg border border-slate-300 bg-white"
                    >
                      <option value="">Select Free Teacher...</option>
                      {freeFirstTeachers.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.full_name} — {t.is_absent_or_leave ? `⚠ ${t.attendance_status}` : t.busy_room ? `In ${t.busy_room}` : `FREE (${t.attendance_status})`}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      disabled={busyAction}
                      onClick={() => handleAssignSubstitute(subTeacherId)}
                      className="px-3 py-1.5 rounded-lg bg-cyan-700 hover:bg-cyan-800 text-white font-semibold shrink-0"
                    >
                      Assign Sub
                    </button>
                  </div>
                </div>
              )}

              {/* Quick Edit Period Timetable Slot */}
              {isAdmin && data?.active_period && (
                <div className="rounded-xl border border-slate-200 p-3 space-y-2">
                  <div className="font-bold text-slate-800">
                    Permanent Timetable ({data.active_period.name})
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                    <select
                      value={slotTeacherId}
                      onChange={(e) => setSlotTeacherId(e.target.value)}
                      className="px-2 py-1.5 rounded-lg border border-slate-300 bg-white"
                    >
                      <option value="">Unassigned</option>
                      {(data?.teachers_directory || []).map((t) => (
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
                    Save Period Teacher
                  </button>
                </div>
              )}

              {/* Official Staff / Office List when inspecting Office / Store / Principal */}
              {selectedRoom.staff_list?.length > 0 && (
                <div className="rounded-xl border border-slate-200 p-3 space-y-2">
                  <div className="font-bold text-slate-800 flex items-center gap-1.5">
                    <Users className="w-3.5 h-3.5 text-blue-600" />
                    Official &amp; Office Staff ({selectedRoom.staff_list.length})
                  </div>
                  <div className="divide-y divide-slate-100 max-h-56 overflow-y-auto">
                    {selectedRoom.staff_list.map((st) => (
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
                              className="px-2 py-0.5 rounded bg-slate-100 hover:bg-slate-200 text-slate-800 font-mono text-[10px]"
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
              Click any classroom, lab, office, or store in the 3D school plan to inspect details.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
