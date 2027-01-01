import React, { useCallback, useEffect, useState } from "react";
import { Bell, Building2, LayoutGrid, Plus, Save, Trash2 } from "lucide-react";
import { campusApi } from "../../api/storeClient";

export default function SchoolTimetablePage({ userRole, onOpen3D }) {
  const isAdmin = userRole === "ADMIN";
  const [tab, setTab] = useState("matrix"); // matrix | bells | rooms
  const [dayOfWeek, setDayOfWeek] = useState("ALL");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [msg, setMsg] = useState("");
  const [savingKey, setSavingKey] = useState("");

  // New Period form
  const [newPeriod, setNewPeriod] = useState({
    name: "",
    order_index: 11,
    start_time: "15:00",
    end_time: "15:45",
    is_break: false,
  });

  // New Room form
  const [newRoom, setNewRoom] = useState({
    name: "",
    room_type: "LAB",
    building: "Lab & Admin Wing",
    floor: 1,
    pos_x: -18,
    pos_z: 11,
    phone_ext: "",
    in_charge_employee_id: "",
  });

  const loadMatrix = useCallback(async () => {
    setLoading(true);
    try {
      const res = await campusApi.timetable(dayOfWeek);
      setData(res);
    } catch (err) {
      alert(err.message || "Failed to load timetable.");
    } finally {
      setLoading(false);
    }
  }, [dayOfWeek]);

  useEffect(() => {
    loadMatrix();
  }, [loadMatrix]);

  const handleCellChange = async (roomId, periodId, teacherId, subject) => {
    const key = `${roomId}:${periodId}`;
    setSavingKey(key);
    setMsg("");
    try {
      await campusApi.upsertSlot({
        room_id: roomId,
        period_id: periodId,
        day_of_week: dayOfWeek,
        teacher_id: teacherId || null,
        subject: subject || "",
      });
      await loadMatrix();
      setMsg("Saved timetable slot.");
    } catch (err) {
      alert(err.message || "Save failed.");
    } finally {
      setSavingKey("");
    }
  };

  const handleSavePeriod = async (p) => {
    try {
      await campusApi.savePeriod(p);
      setNewPeriod({ name: "", order_index: (data?.periods?.length || 10) + 1, start_time: "15:00", end_time: "15:45", is_break: false });
      await loadMatrix();
      setMsg("Bell period saved.");
    } catch (err) {
      alert(err.message || "Failed to save bell period.");
    }
  };

  const handleDeletePeriod = async (id) => {
    if (!window.confirm("Delete this bell period?")) return;
    await campusApi.savePeriod({ action: "delete", id });
    await loadMatrix();
  };

  const handleSaveRoom = async (r) => {
    try {
      await campusApi.saveRoom(r);
      setNewRoom({
        name: "",
        room_type: "LAB",
        building: "Lab & Admin Wing",
        floor: 1,
        pos_x: -18,
        pos_z: 11,
        phone_ext: "",
        in_charge_employee_id: "",
      });
      await loadMatrix();
      setMsg("Campus room saved.");
    } catch (err) {
      alert(err.message || "Failed to save room.");
    }
  };

  const handleDeleteRoom = async (id) => {
    if (!window.confirm("Remove this room from the 3D school plan?")) return;
    await campusApi.saveRoom({ action: "delete", id });
    await loadMatrix();
  };

  const periods = data?.periods || [];
  const teachingPeriods = periods.filter((p) => !p.is_break);
  const rooms = data?.rooms || [];
  const employees = data?.employees || [];
  const slotMap = {};
  for (const s of data?.slots || []) {
    slotMap[`${s.room_id}:${s.period_id}`] = s;
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 bg-white border border-slate-200 rounded-xl p-4 shadow-2xs">
        <div>
          <h2 className="text-base sm:text-lg font-bold text-slate-900">
            School Bell Schedule, Rooms &amp; Teacher Timetable (Local PC)
          </h2>
          <p className="text-xs text-slate-500">
            Assign which teacher &amp; subject is in each classroom or lab at every bell period, or add/edit Labs, Office &amp; Store rooms.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-50">
            {[
              { id: "matrix", label: "Timetable Matrix" },
              { id: "bells", label: "Bell Schedule" },
              { id: "rooms", label: "Rooms / Labs / Office" },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`px-3 py-1 rounded-md font-semibold ${
                  tab === t.id ? "bg-white text-slate-900 shadow-2xs" : "text-slate-600"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
          {onOpen3D && (
            <button
              type="button"
              onClick={onOpen3D}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-semibold"
            >
              <LayoutGrid className="w-3.5 h-3.5" /> Open Class &amp; Sub Duty
            </button>
          )}
        </div>
      </div>

      {msg && (
        <div className="p-2.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-semibold">
          {msg}
        </div>
      )}

      {tab === "matrix" && (
        <div className="bg-white border border-slate-200 rounded-xl p-3 shadow-2xs space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-2">
              <span className="font-semibold text-slate-700">Schedule Day:</span>
              <select
                value={dayOfWeek}
                onChange={(e) => setDayOfWeek(e.target.value)}
                className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white font-semibold"
              >
                <option value="ALL">Default (All Days)</option>
                <option value="MON">Monday Override</option>
                <option value="TUE">Tuesday Override</option>
                <option value="WED">Wednesday Override</option>
                <option value="THU">Thursday Override</option>
                <option value="FRI">Friday Override</option>
                <option value="SAT">Saturday Override</option>
              </select>
            </div>
            {loading && <span className="text-slate-500">Loading timetable...</span>}
          </div>

          <div className="overflow-x-auto border border-slate-200 rounded-xl max-h-[68vh] overflow-y-auto">
            <table className="w-full text-xs border-collapse">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-700 sticky top-0 z-10">
                <tr>
                  <th className="text-left px-3 py-2 font-semibold sticky left-0 bg-slate-50 min-w-[155px]">
                    Room / Class
                  </th>
                  {teachingPeriods.map((p) => (
                    <th key={p.id} className="text-left px-2 py-2 font-semibold min-w-[165px]">
                      <div>{p.name}</div>
                      <div className="text-[10px] font-normal text-slate-500">
                        {p.start_time}–{p.end_time}
                      </div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rooms
                  .filter((r) => ["CLASSROOM", "LAB", "LIBRARY"].includes(r.room_type))
                  .map((r) => (
                    <tr key={r.id} className="hover:bg-slate-50">
                      <td className="px-3 py-2 font-bold text-slate-900 sticky left-0 bg-white border-r border-slate-100">
                        <div>{r.name}</div>
                        <div className="text-[10px] font-normal text-slate-500">
                          Floor {r.floor} · {r.room_type}
                        </div>
                      </td>
                      {teachingPeriods.map((p) => {
                        const slot = slotMap[`${r.id}:${p.id}`];
                        const isBusy = savingKey === `${r.id}:${p.id}`;
                        return (
                          <td key={p.id} className="px-2 py-1.5 align-top">
                            <select
                              disabled={!isAdmin || isBusy}
                              value={slot?.teacher_id || ""}
                              onChange={(e) =>
                                handleCellChange(r.id, p.id, e.target.value, slot?.subject || "")
                              }
                              className={`w-full px-1.5 py-1 rounded border text-[11px] ${
                                slot?.teacher_id
                                  ? "border-emerald-200 bg-emerald-50/40 text-slate-900 font-medium"
                                  : "border-slate-200 bg-white text-slate-500"
                              }`}
                            >
                              <option value="">— Free / None —</option>
                              {employees.map((emp) => (
                                <option key={emp.id} value={emp.id}>
                                  {emp.full_name}
                                </option>
                              ))}
                            </select>
                            <input
                              disabled={!isAdmin || isBusy}
                              type="text"
                              defaultValue={slot?.subject || ""}
                              key={`${r.id}:${p.id}:${slot?.subject || ""}`}
                              onBlur={(e) => {
                                if (e.target.value !== (slot?.subject || "")) {
                                  handleCellChange(r.id, p.id, slot?.teacher_id || "", e.target.value);
                                }
                              }}
                              placeholder="Subject..."
                              className="mt-1 w-full px-1.5 py-0.5 rounded border border-slate-200 text-[10px]"
                            />
                          </td>
                        );
                      })}
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === "bells" && (
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-2xs space-y-3 text-xs">
          <div className="font-bold text-sm text-slate-900 flex items-center gap-1.5">
            <Bell className="w-4 h-4 text-amber-600" /> School Bell Times
          </div>

          {isAdmin && (
            <div className="grid grid-cols-2 sm:grid-cols-6 gap-2 bg-slate-50 p-3 rounded-xl border border-slate-200">
              <input
                type="text"
                placeholder="Period Name (e.g. Period 8)"
                value={newPeriod.name}
                onChange={(e) => setNewPeriod({ ...newPeriod, name: e.target.value })}
                className="col-span-2 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white"
              />
              <input
                type="time"
                value={newPeriod.start_time}
                onChange={(e) => setNewPeriod({ ...newPeriod, start_time: e.target.value })}
                className="px-2 py-1.5 rounded-lg border border-slate-200 bg-white"
              />
              <input
                type="time"
                value={newPeriod.end_time}
                onChange={(e) => setNewPeriod({ ...newPeriod, end_time: e.target.value })}
                className="px-2 py-1.5 rounded-lg border border-slate-200 bg-white"
              />
              <label className="inline-flex items-center gap-1.5 px-2 font-semibold text-slate-700">
                <input
                  type="checkbox"
                  checked={newPeriod.is_break}
                  onChange={(e) => setNewPeriod({ ...newPeriod, is_break: e.target.checked })}
                />
                Break / Assembly
              </label>
              <button
                type="button"
                onClick={() => handleSavePeriod(newPeriod)}
                className="inline-flex items-center justify-center gap-1 px-3 py-1.5 rounded-lg bg-slate-900 text-white font-semibold"
              >
                <Plus className="w-3.5 h-3.5" /> Add Bell
              </button>
            </div>
          )}

          <div className="divide-y divide-slate-100 border border-slate-200 rounded-xl overflow-hidden">
            {periods.map((p) => (
              <div key={p.id} className="px-3 py-2 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="w-6 h-6 rounded-full bg-slate-100 text-slate-700 font-bold flex items-center justify-center">
                    {p.order_index}
                  </span>
                  <span className="font-bold text-slate-900">{p.name}</span>
                  <span className="font-mono text-slate-600">
                    {p.start_time} – {p.end_time}
                  </span>
                  {p.is_break && (
                    <span className="px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 font-semibold text-[10px]">
                      Break / Assembly
                    </span>
                  )}
                </div>
                {isAdmin && (
                  <button
                    type="button"
                    onClick={() => handleDeletePeriod(p.id)}
                    className="p-1 text-red-600 hover:bg-red-50 rounded"
                    title="Delete period"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "rooms" && (
        <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-2xs space-y-3 text-xs">
          <div className="font-bold text-sm text-slate-900 flex items-center gap-1.5">
            <Building2 className="w-4 h-4 text-blue-600" /> Campus Rooms, Labs, Office &amp; Store (3D Layout)
          </div>

          {isAdmin && (
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2 bg-slate-50 p-3 rounded-xl border border-slate-200">
              <input
                type="text"
                placeholder="Room Name (e.g. Physics Lab)"
                value={newRoom.name}
                onChange={(e) => setNewRoom({ ...newRoom, name: e.target.value })}
                className="col-span-2 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white"
              />
              <select
                value={newRoom.room_type}
                onChange={(e) => setNewRoom({ ...newRoom, room_type: e.target.value })}
                className="px-2 py-1.5 rounded-lg border border-slate-200 bg-white"
              >
                <option value="LAB">Lab</option>
                <option value="OFFICE">Office / Official Staff</option>
                <option value="PRINCIPAL">Principal Room</option>
                <option value="STORE">Store</option>
                <option value="STAFF_ROOM">Staff Room</option>
                <option value="LIBRARY">Library</option>
                <option value="HALL">Auditorium / Hall</option>
                <option value="CLASSROOM">Classroom</option>
              </select>
              <select
                value={newRoom.floor}
                onChange={(e) => setNewRoom({ ...newRoom, floor: Number(e.target.value) })}
                className="px-2 py-1.5 rounded-lg border border-slate-200 bg-white"
              >
                <option value={0}>Ground Floor</option>
                <option value={1}>1st Floor</option>
                <option value={2}>2nd Floor</option>
              </select>
              <input
                type="number"
                placeholder="X"
                value={newRoom.pos_x}
                onChange={(e) => setNewRoom({ ...newRoom, pos_x: Number(e.target.value) })}
                className="px-2 py-1.5 rounded-lg border border-slate-200 bg-white"
                title="3D X Position"
              />
              <input
                type="number"
                placeholder="Z"
                value={newRoom.pos_z}
                onChange={(e) => setNewRoom({ ...newRoom, pos_z: Number(e.target.value) })}
                className="px-2 py-1.5 rounded-lg border border-slate-200 bg-white"
                title="3D Z Position"
              />
              <input
                type="text"
                placeholder="Phone Ext"
                value={newRoom.phone_ext}
                onChange={(e) => setNewRoom({ ...newRoom, phone_ext: e.target.value })}
                className="px-2 py-1.5 rounded-lg border border-slate-200 bg-white"
              />
              <button
                type="button"
                onClick={() => handleSaveRoom(newRoom)}
                className="inline-flex items-center justify-center gap-1 px-3 py-1.5 rounded-lg bg-slate-900 text-white font-semibold"
              >
                <Save className="w-3.5 h-3.5" /> Add Room
              </button>
            </div>
          )}

          <div className="overflow-x-auto border border-slate-200 rounded-xl max-h-96 overflow-y-auto">
            <table className="w-full text-xs border-collapse">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 sticky top-0">
                <tr>
                  <th className="text-left px-3 py-2 font-semibold">Room</th>
                  <th className="text-left px-3 py-2 font-semibold">Type</th>
                  <th className="text-left px-3 py-2 font-semibold">Floor</th>
                  <th className="text-left px-3 py-2 font-semibold">3D Coords (X, Z)</th>
                  <th className="text-left px-3 py-2 font-semibold">In Charge</th>
                  <th className="text-left px-3 py-2 font-semibold">Phone</th>
                  <th className="text-right px-3 py-2 font-semibold">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rooms.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50">
                    <td className="px-3 py-2 font-bold text-slate-900">{r.name}</td>
                    <td className="px-3 py-2">{r.room_type}</td>
                    <td className="px-3 py-2">Floor {r.floor}</td>
                    <td className="px-3 py-2 font-mono text-slate-600">
                      ({r.pos_x}, {r.pos_z})
                    </td>
                    <td className="px-3 py-2">{r.in_charge_employee_name || "—"}</td>
                    <td className="px-3 py-2 font-mono">{r.phone_ext || "—"}</td>
                    <td className="px-3 py-2 text-right">
                      {isAdmin && !String(r.code).startsWith("DIV_") && (
                        <button
                          type="button"
                          onClick={() => handleDeleteRoom(r.id)}
                          className="p-1 text-red-600 hover:bg-red-50 rounded"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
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
  );
}
