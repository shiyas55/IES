import React, { useEffect, useMemo, useState } from "react";
import { Check, CheckCircle2, Search, Save, Users } from "lucide-react";
import { studentsApi } from "../../api/storeClient";
import StudentAvatar from "../../components/StudentAvatar";

function formatClassDiv(clsName, divName) {
  if (!clsName) return divName || "—";
  if (!divName) return clsName;
  if (divName.toUpperCase().startsWith(clsName.toUpperCase())) return divName;
  return `${clsName} ${divName}`;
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
  const [queueWa, setQueueWa] = useState(true);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    studentsApi.classes().then((cls) => {
      const list = cls || [];
      setClasses(list);
      if (list.length && !classId) {
        setClassId(list[0].id);
        if (list[0].divisions?.length === 1) {
          setDivisionId(list[0].divisions[0].id);
        }
      }
    });
  }, []);

  const activeDate = isTeacher ? todayIso : date;

  const loadList = () => {
    if (!classId) return;
    setLoading(true);
    studentsApi
      .attendanceList({ date: activeDate, class_id: classId, division_id: divisionId })
      .then((res) =>
        setRows(
          (res.rows || []).map((r) => ({
            ...r,
            draftStatus:
              r.status === "UNMARKED"
                ? "PRESENT"
                : isTeacher && !["PRESENT", "ABSENT"].includes(r.status)
                ? "PRESENT"
                : r.status,
            draftRemarks: isTeacher ? "" : r.remarks || "",
          }))
        )
      )
      .catch(() => {})
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (classId) loadList();
  }, [activeDate, classId, divisionId]);

  const filteredRows = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter(
      (r) =>
        (r.full_name || "").toLowerCase().includes(q) ||
        (r.admission_number || "").toLowerCase().includes(q) ||
        (r.roll_number || "").toLowerCase().includes(q)
    );
  }, [rows, search]);

  const summary = useMemo(() => {
    const counts = { total: rows.length, PRESENT: 0, ABSENT: 0, LEAVE: 0, LATE: 0 };
    for (const r of rows) {
      if (counts[r.draftStatus] !== undefined) counts[r.draftStatus] += 1;
    }
    return counts;
  }, [rows]);

  const setRowStatus = (studentId, status) => {
    setRows((prev) =>
      prev.map((row) => (row.student_id === studentId ? { ...row, draftStatus: status } : row))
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

  const handleSave = async () => {
    setSaving(true);
    setMsg("");
    try {
      const res = await studentsApi.markAttendance({
        date: activeDate,
        queue_absent_whatsapp: isTeacher ? true : queueWa,
        entries: rows.map((r) => ({
          student_id: r.student_id,
          status: isTeacher && !["PRESENT", "ABSENT"].includes(r.draftStatus) ? "PRESENT" : r.draftStatus,
          remarks: isTeacher ? "" : r.draftRemarks,
        })),
      });
      setMsg(
        isTeacher
          ? `Saved attendance for ${res.saved_count} students.`
          : `Saved attendance for ${res.saved_count} students · WhatsApp absence alerts queued: ${res.whatsapp_queued_count}.`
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
    ? formatClassDiv(clsObj.name, clsObj.divisions?.find((d) => d.id === divisionId)?.name || clsObj.divisions?.[0]?.name)
    : "No Assigned Class";

  return (
    <div className="space-y-3 pb-20 sm:pb-4">
      {msg && (
        <div className="px-3 py-2 bg-emerald-50 border border-emerald-300 text-emerald-900 text-xs font-semibold flex items-center gap-2 rounded-sm">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{msg}</span>
        </div>
      )}

      {/* Compact Controls Header */}
      <div className="bg-white border border-slate-200 rounded-sm p-3 space-y-2.5 text-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2 flex-1">
            {isTeacher ? (
              <span className="px-2.5 py-1.5 border border-slate-200 bg-slate-50 rounded-sm font-semibold text-xs text-slate-800">
                Today: {todayIso}
              </span>
            ) : (
              <input
                type="date"
                value={date}
                onChange={(e) => setDate(e.target.value)}
                className="px-2.5 py-1.5 border border-slate-300 rounded-sm font-medium bg-white"
              />
            )}

            {singleAssignedClass ? (
              <span className="px-2.5 py-1.5 border border-blue-200 bg-blue-50 text-blue-900 rounded-sm font-bold text-xs">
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
                  className="px-2.5 py-1.5 border border-slate-300 rounded-sm bg-white font-semibold"
                >
                  {classes.length === 0 && <option value="">No Assigned Class</option>}
                  {classes.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
                <select
                  value={divisionId}
                  onChange={(e) => setDivisionId(e.target.value)}
                  className="px-2.5 py-1.5 border border-slate-300 rounded-sm bg-white"
                >
                  {!isTeacher && <option value="">All Divisions</option>}
                  {(clsObj?.divisions || []).map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
                </select>
              </>
            )}

            <div className="relative flex-1 min-w-[140px] max-w-xs">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={isTeacher ? "Search student name..." : "Search student / roll..."}
                className="w-full pl-8 pr-2 py-1.5 border border-slate-300 rounded-sm"
              />
            </div>
          </div>

          {canMark && (
            <div className="flex flex-wrap items-center gap-2">
              {!isTeacher && (
                <button
                  type="button"
                  onClick={markAllPresent}
                  disabled={rows.length === 0}
                  className="px-2.5 py-1.5 border border-slate-300 bg-slate-50 hover:bg-slate-100 font-semibold rounded-sm"
                >
                  Mark All Present
                </button>
              )}
              <button
                type="button"
                disabled={saving || rows.length === 0}
                onClick={handleSave}
                className="hidden sm:inline-flex items-center gap-1.5 px-3.5 py-1.5 bg-slate-900 hover:bg-slate-800 disabled:opacity-50 text-white font-semibold rounded-sm"
              >
                <Save className="w-3.5 h-3.5" />
                {saving ? "Saving..." : `Save Attendance (${rows.length})`}
              </button>
            </div>
          )}
        </div>

        {/* Live Count Strip + WhatsApp Toggle */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="inline-flex items-center gap-1 px-2 py-0.5 bg-slate-100 border border-slate-200 rounded-sm font-semibold text-slate-800">
              <Users className="w-3 h-3" /> Total: {summary.total}
            </span>
            <span className="px-2 py-0.5 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-sm font-semibold">
              Present: {summary.PRESENT}
            </span>
            <span className="px-2 py-0.5 bg-red-50 border border-red-200 text-red-800 rounded-sm font-semibold">
              Absent: {summary.ABSENT}
            </span>
            {!isTeacher && (
              <>
                <span className="px-2 py-0.5 bg-amber-50 border border-amber-200 text-amber-800 rounded-sm font-semibold">
                  Leave: {summary.LEAVE}
                </span>
                <span className="px-2 py-0.5 bg-blue-50 border border-blue-200 text-blue-800 rounded-sm font-semibold">
                  Late: {summary.LATE}
                </span>
              </>
            )}
          </div>

          {canMark && !isTeacher && (
            <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-700 font-medium">
              <input
                type="checkbox"
                checked={queueWa}
                onChange={(e) => setQueueWa(e.target.checked)}
              />
              Auto-queue WhatsApp Absence Alerts to Guardian Mobile
            </label>
          )}
        </div>
      </div>

      {/* Mobile / Tablet PWA Touch Cards */}
      <div className="md:hidden space-y-2">
        {loading ? (
          <div className="bg-white border border-slate-200 p-6 text-center text-xs text-slate-500 rounded-sm">
            Loading class register...
          </div>
        ) : filteredRows.length === 0 ? (
          <div className="bg-white border border-slate-200 p-6 text-center text-xs text-slate-500 rounded-sm">
            No students found in this class.
          </div>
        ) : isTeacher ? (
          filteredRows.map((r, idx) => (
            <div
              key={r.student_id}
              className="bg-white border border-slate-200 rounded-md p-3.5 space-y-2.5 shadow-xs"
            >
              <div className="text-base font-bold text-slate-900 leading-snug break-words">
                {idx + 1}. {r.full_name}
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                <button
                  type="button"
                  onClick={() => setRowStatus(r.student_id, "PRESENT")}
                  className={`min-h-[46px] py-2.5 px-3 text-sm font-bold border rounded-md transition-colors ${
                    r.draftStatus === "PRESENT"
                      ? "bg-emerald-700 text-white border-emerald-700 shadow-xs"
                      : "bg-slate-50 text-slate-700 border-slate-300"
                  }`}
                >
                  Present
                </button>
                <button
                  type="button"
                  onClick={() => setRowStatus(r.student_id, "ABSENT")}
                  className={`min-h-[46px] py-2.5 px-3 text-sm font-bold border rounded-md transition-colors ${
                    r.draftStatus === "ABSENT"
                      ? "bg-red-700 text-white border-red-700 shadow-xs"
                      : "bg-slate-50 text-slate-700 border-slate-300"
                  }`}
                >
                  Absent
                </button>
              </div>
            </div>
          ))
        ) : (
          filteredRows.map((r) => (
            <div key={r.student_id} className="bg-white border border-slate-200 rounded-sm p-3 space-y-2">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5 min-w-0">
                  <StudentAvatar studentId={r.student_id} hasPhoto={r.has_photo} name={r.full_name} size="md" />
                  <div className="min-w-0">
                    <div className="text-sm font-bold text-slate-900 truncate">{r.full_name}</div>
                    <div className="text-[11px] text-slate-500 font-mono">
                      Adm: {r.admission_number} · Roll: {r.roll_number || "—"} ·{" "}
                      {formatClassDiv(r.class_name, r.division_name)}
                    </div>
                  </div>
                </div>
                {r.whatsapp_queued && (
                  <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 bg-emerald-50 border border-emerald-200 text-emerald-700 text-[10px] font-semibold rounded-sm">
                    <Check className="w-3 h-3" /> WA Queued
                  </span>
                )}
              </div>

              <div className="grid grid-cols-4 gap-1.5">
                {[
                  { id: "PRESENT", label: "Present", activeCls: "bg-emerald-700 text-white border-emerald-700" },
                  { id: "ABSENT", label: "Absent", activeCls: "bg-red-700 text-white border-red-700" },
                  { id: "LEAVE", label: "Leave", activeCls: "bg-amber-600 text-white border-amber-600" },
                  { id: "LATE", label: "Late", activeCls: "bg-blue-700 text-white border-blue-700" },
                ].map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    disabled={!canMark}
                    onClick={() => setRowStatus(r.student_id, opt.id)}
                    className={`py-2 text-xs font-bold border rounded-sm ${
                      r.draftStatus === opt.id
                        ? opt.activeCls
                        : "bg-slate-50 text-slate-700 border-slate-300"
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
                placeholder="Optional note / reason..."
                className="w-full px-2.5 py-1.5 text-xs border border-slate-300 rounded-sm bg-slate-50"
              />
            </div>
          ))
        )}
      </div>

      {/* Desktop Compact ERP Table */}
      <div className="hidden md:block bg-white border border-slate-200 rounded-sm overflow-x-auto">
        {isTeacher ? (
          <table className="w-full text-sm border-collapse">
            <thead className="bg-slate-100 border-b border-slate-200 text-slate-700">
              <tr>
                <th className="text-left px-3 py-2 font-semibold">Student Name</th>
                <th className="text-right px-3 py-2 font-semibold">Present / Absent</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={2} className="px-3 py-8 text-center text-slate-500">
                    Loading class register...
                  </td>
                </tr>
              ) : filteredRows.length === 0 ? (
                <tr>
                  <td colSpan={2} className="px-3 py-8 text-center text-slate-500">
                    No students found in this class.
                  </td>
                </tr>
              ) : (
                filteredRows.map((r) => (
                  <tr key={r.student_id} className="hover:bg-slate-50">
                    <td className="px-3 py-2 font-semibold text-slate-900">{r.full_name}</td>
                    <td className="px-3 py-2 text-right">
                      <div className="inline-flex gap-1.5">
                        {[
                          { id: "PRESENT", label: "Present", activeCls: "bg-emerald-700 text-white border-emerald-700" },
                          { id: "ABSENT", label: "Absent", activeCls: "bg-red-700 text-white border-red-700" },
                        ].map((st) => (
                          <button
                            key={st.id}
                            type="button"
                            onClick={() => setRowStatus(r.student_id, st.id)}
                            className={`px-3 py-1 text-xs font-semibold border rounded-sm ${
                              r.draftStatus === st.id
                                ? st.activeCls
                                : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
                            }`}
                          >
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
          <table className="w-full text-sm border-collapse">
            <thead className="bg-slate-100 border-b border-slate-200 text-slate-700">
              <tr>
                <th className="text-left px-3 py-2 font-semibold">Roll</th>
                <th className="text-left px-2 py-2 font-semibold">Adm No</th>
                <th className="text-left px-2 py-2 font-semibold">Student Name</th>
                <th className="text-left px-2 py-2 font-semibold">Class</th>
                <th className="text-left px-2 py-2 font-semibold">Attendance Status</th>
                <th className="text-left px-2 py-2 font-semibold">Remarks</th>
                <th className="text-left px-3 py-2 font-semibold">WA Alert</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-3 py-8 text-center text-slate-500">
                    Loading class register...
                  </td>
                </tr>
              ) : filteredRows.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-3 py-8 text-center text-slate-500">
                    No students found in this class.
                  </td>
                </tr>
              ) : (
                filteredRows.map((r) => (
                  <tr key={r.student_id} className="hover:bg-slate-50">
                    <td className="px-3 py-1.5 font-mono">{r.roll_number || "—"}</td>
                    <td className="px-2 py-1.5 font-mono">{r.admission_number}</td>
                    <td className="px-2 py-1.5 font-semibold text-slate-900">
                      <div className="flex items-center gap-2">
                        <StudentAvatar studentId={r.student_id} hasPhoto={r.has_photo} name={r.full_name} size="sm" />
                        <span>{r.full_name}</span>
                      </div>
                    </td>
                    <td className="px-2 py-1.5">{formatClassDiv(r.class_name, r.division_name)}</td>
                    <td className="px-2 py-1.5">
                      <div className="inline-flex gap-1">
                        {[
                          { id: "PRESENT", activeCls: "bg-emerald-700 text-white border-emerald-700" },
                          { id: "ABSENT", activeCls: "bg-red-700 text-white border-red-700" },
                          { id: "LEAVE", activeCls: "bg-amber-600 text-white border-amber-600" },
                          { id: "LATE", activeCls: "bg-blue-700 text-white border-blue-700" },
                        ].map((st) => (
                          <button
                            key={st.id}
                            type="button"
                            disabled={!canMark}
                            onClick={() => setRowStatus(r.student_id, st.id)}
                            className={`px-2 py-0.5 text-[11px] font-semibold border rounded-sm ${
                              r.draftStatus === st.id
                                ? st.activeCls
                                : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
                            }`}
                          >
                            {st.id}
                          </button>
                        ))}
                      </div>
                    </td>
                    <td className="px-2 py-1.5">
                      <input
                        disabled={!canMark}
                        value={r.draftRemarks}
                        onChange={(e) => setRowRemarks(r.student_id, e.target.value)}
                        placeholder="Note..."
                        className="px-2 py-0.5 border border-slate-300 rounded-sm w-44"
                      />
                    </td>
                    <td className="px-3 py-1.5 text-[11px]">
                      {r.whatsapp_queued ? (
                        <span className="inline-flex items-center gap-0.5 text-emerald-700 font-semibold">
                          <Check className="w-3 h-3" /> Queued
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        )}
      </div>

      {/* Sticky Mobile PWA Save Bar */}
      {canMark && rows.length > 0 && (
        <div
          className={`sm:hidden fixed ${
            isTeacher ? "bottom-0" : "bottom-12"
          } inset-x-0 z-20 bg-white border-t border-slate-300 px-3 py-2.5 flex items-center justify-between gap-3 shadow-lg`}
        >
          <div className="text-sm font-bold text-slate-800">
            P: <span className="text-emerald-700">{summary.PRESENT}</span> · A:{" "}
            <span className="text-red-700">{summary.ABSENT}</span>
          </div>
          <button
            type="button"
            disabled={saving}
            onClick={handleSave}
            className="inline-flex items-center justify-center gap-1.5 px-5 py-3 bg-slate-900 text-white text-sm font-bold rounded-md min-h-[44px]"
          >
            <Save className="w-4 h-4" />
            {saving ? "Saving..." : `Save Attendance (${rows.length})`}
          </button>
        </div>
      )}
    </div>
  );
}
