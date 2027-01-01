import React, { useEffect, useState } from "react";
import { Database, Download, Eye, FileSpreadsheet, FolderOpen, Plus, RefreshCw, Search, Upload, Users, X } from "lucide-react";
import { formatINRCompact, storeApi, studentsApi } from "../../api/storeClient";
import ReceiptPrintModal from "../../components/ReceiptPrintModal";
import StudentAvatar from "../../components/StudentAvatar";

function formatClassDiv(clsName, divName) {
  if (!clsName) return divName || "—";
  if (!divName) return clsName;
  if (divName.toUpperCase().startsWith(clsName.toUpperCase())) return divName;
  return `${clsName} ${divName}`;
}

export default function StudentsDirectoryPage({ userRole, isSuperAdmin = false, onOpenNewBill }) {
  const isAdmin = Boolean(isSuperAdmin);
  const canQuickReg = Boolean(isSuperAdmin);
  const isTeacher = userRole === "TEACHER";

  const [students, setStudents] = useState([]);
  const [total, setTotal] = useState(0);
  const [classes, setClasses] = useState([]);
  const [years, setYears] = useState([]);
  const [q, setQ] = useState("");
  const [classId, setClassId] = useState("");
  const [divisionId, setDivisionId] = useState("");
  const [statusFilter, setStatusFilter] = useState("ACTIVE");
  const [selectedIds, setSelectedIds] = useState([]);

  // Modals: Profile / Import / Quick Register / Promote
  const [profileId, setProfileId] = useState(null);
  const [profileData, setProfileData] = useState(null);
  const [profileTab, setProfileTab] = useState("basic");
  const [printSale, setPrintSale] = useState(null);

  const [showImport, setShowImport] = useState(false);
  const [importFile, setImportFile] = useState(null);
  const [importYear, setImportYear] = useState("2026-27");
  const [updateExisting, setUpdateExisting] = useState(true);
  const [previewRes, setPreviewRes] = useState(null);
  const [importBusy, setImportBusy] = useState(false);
  const [importLogs, setImportLogs] = useState([]);

  const [showReg, setShowReg] = useState(false);
  const [regForm, setRegForm] = useState({
    admission_number: "",
    full_name: "",
    gender: "Boys",
    class_id: "",
    division_id: "",
    roll_number: "",
    parent_name: "",
    mobile_number: "",
    whatsapp_number: "",
    whatsapp_consent: false,
  });

  const [showPromote, setShowPromote] = useState(false);
  const [promoteForm, setPromoteForm] = useState({
    target_class_id: "",
    target_division_id: "",
    target_academic_year_id: "",
    status: "ACTIVE",
  });
  const [showPhotoCfg, setShowPhotoCfg] = useState(false);
  const [photoCfg, setPhotoCfg] = useState({ folder_path: "", resolved_path: "", available: true });
  const [photoTick, setPhotoTick] = useState(0);
  const [showGjModal, setShowGjModal] = useState(false);
  const [gjCfg, setGjCfg] = useState({
    enabled: false,
    server: "192.168.1.140,49721",
    database: "SCHOOL2627",
    user: "",
    password: "",
    has_password: false,
    photos_dir: "\\\\Office2\\d\\GJSOFTWARES\\GJSCHOOL\\DATA\\linkedFiles",
    interval_minutes: 10,
    last_import: null,
  });
  const [gjTestRes, setGjTestRes] = useState(null);
  const [gjBusy, setGjBusy] = useState(false);
  const [cloudSyncing, setCloudSyncing] = useState(false);
  const [loadingStudents, setLoadingStudents] = useState(true);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);
  const [banner, setBanner] = useState("");

  const loadMeta = async () => {
    const [cls, yrs] = await Promise.all([studentsApi.classes(), studentsApi.academicYears()]);
    setClasses(cls || []);
    setYears(yrs || []);
  };

  const loadStudents = async (targetPage = page, targetSize = pageSize) => {
    setLoadingStudents(true);
    try {
      const res = await studentsApi.list({
        q,
        class_id: classId,
        division_id: divisionId,
        status: statusFilter,
        limit: targetSize,
        offset: Math.max(0, (targetPage - 1) * targetSize),
      });
      setStudents(res.results || []);
      setTotal(res.total || 0);
    } catch (err) {
      setBanner(err?.message || "Failed to load students.");
    } finally {
      setLoadingStudents(false);
    }
  };

  const handleSyncCloudNow = async () => {
    setCloudSyncing(true);
    try {
      const res = await studentsApi.syncAttendanceCloud();
      await Promise.all([loadMeta(), loadStudents(page, pageSize)]);
      if (res?.skipped) {
        setBanner("Refreshed students & classes from database.");
      } else {
        setBanner(
          `Supabase sync complete: students pulled ${res?.students_pulled || 0}, pushed ${res?.students_pushed || 0}; attendance pulled ${res?.pulled || 0}, pushed ${res?.pushed || 0}.`
        );
      }
    } catch (err) {
      alert(err.message);
    } finally {
      setCloudSyncing(false);
    }
  };

  useEffect(() => {
    loadMeta();
  }, []);

  useEffect(() => {
    setPage(1);
  }, [q, classId, divisionId, statusFilter, pageSize]);

  useEffect(() => {
    const t = setTimeout(() => loadStudents(page, pageSize), 120);
    return () => clearTimeout(t);
  }, [q, classId, divisionId, statusFilter, page, pageSize]);

  const openProfile = async (id) => {
    setProfileId(id);
    setProfileTab("basic");
    setProfileData(null);
    const data = await studentsApi.detail(id);
    setProfileData(data);
  };

  const handleSaveWhatsAppConsent = async () => {
    if (!profileData) return;
    await studentsApi.update(profileId, {
      whatsapp_number: profileData.basic.whatsapp_number,
      whatsapp_consent: profileData.basic.whatsapp_consent,
    });
    setBanner("Updated WhatsApp contact & consent.");
    loadStudents();
  };

  const handleCsvPreview = async () => {
    if (!importFile) return;
    setImportBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", importFile);
      fd.append("academic_year", importYear);
      const res = await studentsApi.previewCsv(fd);
      setPreviewRes(res);
    } catch (err) {
      alert(err.message);
    } finally {
      setImportBusy(false);
    }
  };

  const handleCsvCommit = async () => {
    if (!importFile) return;
    setImportBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", importFile);
      fd.append("academic_year", importYear);
      fd.append("update_existing", updateExisting ? "true" : "false");
      const res = await studentsApi.commitCsv(fd);
      const photoNote = res.photos_matched ? `, Photos Linked ${res.photos_matched}` : "";
      setBanner(
        `Import Complete: Created ${res.created_count}, Updated ${res.updated_count}, Skipped ${res.skipped_count}, Errors ${res.error_count}${photoNote}.`
      );
      setShowImport(false);
      setPreviewRes(null);
      setImportFile(null);
      await loadMeta();
      await loadStudents();
    } catch (err) {
      alert(err.message);
    } finally {
      setImportBusy(false);
    }
  };

  const handleRegSubmit = async (e) => {
    e.preventDefault();
    try {
      await studentsApi.quickRegister(regForm);
      setShowReg(false);
      setBanner(`Registered student ${regForm.admission_number} - ${regForm.full_name}.`);
      loadStudents();
    } catch (err) {
      alert(err.message);
    }
  };

  const handlePromoteSubmit = async (e) => {
    e.preventDefault();
    try {
      const res = await studentsApi.promote({
        student_ids: selectedIds,
        ...promoteForm,
      });
      setBanner(`Updated ${res.updated_count} students.`);
      setShowPromote(false);
      setSelectedIds([]);
      loadStudents();
    } catch (err) {
      alert(err.message);
    }
  };

  const selectedClassObj = classes.find((c) => c.id === classId);
  const regClassObj = classes.find((c) => c.id === regForm.class_id);
  const promoteClassObj = classes.find((c) => c.id === promoteForm.target_class_id);

  return (
    <div className="space-y-3">
      {banner && (
        <div className="px-3 py-2 bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs font-medium flex justify-between rounded-sm">
          <span>{banner}</span>
          <button type="button" onClick={() => setBanner("")}>
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Search & Action Bar */}
      <div className="bg-white border border-slate-200 rounded-sm p-3 flex flex-wrap items-center justify-between gap-2 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
            <input
              type="text"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search name, adm no, mobile..."
              className="pl-8 pr-2.5 py-1.5 border border-slate-300 rounded-sm w-56"
            />
          </div>
          <select
            value={classId}
            onChange={(e) => {
              setClassId(e.target.value);
              setDivisionId("");
            }}
            className="px-2 py-1.5 border border-slate-300 rounded-sm bg-white"
          >
            <option value="">All Classes</option>
            {classes.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <select
            value={divisionId}
            onChange={(e) => setDivisionId(e.target.value)}
            className="px-2 py-1.5 border border-slate-300 rounded-sm bg-white"
          >
            <option value="">All Divisions</option>
            {(selectedClassObj?.divisions || []).map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-2 py-1.5 border border-slate-300 rounded-sm bg-white"
          >
            <option value="">All Status</option>
            <option value="ACTIVE">Active</option>
            <option value="INACTIVE">Inactive</option>
            <option value="TRANSFERRED">Transferred</option>
          </select>
          <span className="text-slate-500 inline-flex items-center gap-1.5">
            {loadingStudents && <RefreshCw className="w-3.5 h-3.5 animate-spin text-blue-600" />}
            Total: {total}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {isAdmin && selectedIds.length > 0 && (
            <button
              type="button"
              onClick={() => setShowPromote(true)}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 bg-blue-700 text-white font-semibold rounded-sm"
            >
              <Users className="w-3.5 h-3.5" />
              Promote / Status ({selectedIds.length})
            </button>
          )}
          {isAdmin && (
            <>
              <button
                type="button"
                disabled={cloudSyncing}
                onClick={handleSyncCloudNow}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 border border-emerald-300 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 font-semibold rounded-sm"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${cloudSyncing ? "animate-spin" : ""}`} />
                {cloudSyncing ? "Syncing..." : "Sync Supabase"}
              </button>
              <button
                type="button"
                onClick={() => {
                  setShowGjModal(true);
                  setGjTestRes(null);
                  studentsApi
                    .gjschoolConfig()
                    .then((c) => setGjCfg((prev) => ({ ...prev, ...c, password: "" })))
                    .catch(() => {});
                }}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 border border-blue-300 bg-blue-50 hover:bg-blue-100 text-blue-800 font-semibold rounded-sm"
              >
                <Database className="w-3.5 h-3.5" />
                e-School Live Sync
              </button>
              <button
                type="button"
                onClick={() => {
                  setShowPhotoCfg(true);
                  studentsApi.photoConfig().then(setPhotoCfg).catch(() => {});
                }}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 border border-slate-300 bg-white hover:bg-slate-50 font-semibold rounded-sm"
              >
                <FolderOpen className="w-3.5 h-3.5" />
                Photo Folder (Local)
              </button>
              <button
                type="button"
                onClick={() => {
                  setShowImport(true);
                  studentsApi.importLogs().then(setImportLogs).catch(() => {});
                }}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 border border-slate-300 bg-white hover:bg-slate-50 font-semibold rounded-sm"
              >
                <Upload className="w-3.5 h-3.5" />
                Import CSV (41 Cols)
              </button>
              <button
                type="button"
                onClick={() => studentsApi.exportCsv(classId)}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 border border-slate-300 bg-white hover:bg-slate-50 font-semibold rounded-sm"
              >
                <Download className="w-3.5 h-3.5" />
                Export CSV
              </button>
            </>
          )}
          {canQuickReg && (
            <button
              type="button"
              onClick={() => setShowReg(true)}
              className="inline-flex items-center gap-1 px-3 py-1.5 bg-slate-900 text-white font-semibold rounded-sm"
            >
              <Plus className="w-3.5 h-3.5" />
              Add Student
            </button>
          )}
        </div>
      </div>

      {/* Students Table */}
      <div className="bg-white border border-slate-200 rounded-sm overflow-x-auto">
        <table className="w-full text-sm border-collapse">
          <thead className="bg-slate-100 border-b border-slate-200">
            <tr>
              {isAdmin && (
                <th className="px-2 py-2 text-center w-8">
                  <input
                    type="checkbox"
                    checked={students.length > 0 && selectedIds.length === students.length}
                    onChange={(e) =>
                      setSelectedIds(e.target.checked ? students.map((s) => s.id) : [])
                    }
                  />
                </th>
              )}
              <th className="text-left px-2.5 py-2">Adm No</th>
              <th className="text-left px-2 py-2">Student Name</th>
              <th className="text-left px-2 py-2">Class / Div</th>
              <th className="text-left px-2 py-2">Roll</th>
              <th className="text-left px-2 py-2">Parent Name</th>
              <th className="text-left px-2 py-2">Guardian Mobile</th>
              <th className="text-left px-2 py-2">WhatsApp</th>
              <th className="text-left px-2 py-2">Status</th>
              <th className="text-right px-3 py-2">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loadingStudents && students.length === 0 ? (
              <tr>
                <td colSpan={isAdmin ? 10 : 9} className="px-3 py-10 text-center text-slate-600 font-medium">
                  <RefreshCw className="w-5 h-5 animate-spin text-blue-600 inline mr-2" />
                  Loading students data...
                </td>
              </tr>
            ) : students.length === 0 ? (
              <tr>
                <td colSpan={isAdmin ? 10 : 9} className="px-3 py-8 text-center text-slate-500">
                  No students found. Import your school student CSV or register a student.
                </td>
              </tr>
            ) : (
              students.map((s) => (
                <tr key={s.id} className="hover:bg-slate-50">
                  {isAdmin && (
                    <td className="px-2 py-1.5 text-center">
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(s.id)}
                        onChange={(e) =>
                          setSelectedIds((prev) =>
                            e.target.checked ? [...prev, s.id] : prev.filter((id) => id !== s.id)
                          )
                        }
                      />
                    </td>
                  )}
                  <td className="px-2.5 py-1.5 font-mono font-semibold">{s.admission_number}</td>
                  <td className="px-2 py-1.5 font-semibold text-slate-900">
                    <div className="flex items-center gap-2">
                      <StudentAvatar
                        studentId={s.id}
                        hasPhoto={s.has_photo}
                        name={s.full_name}
                        size="sm"
                        refreshTick={photoTick}
                      />
                      <span>{s.full_name}</span>
                    </div>
                  </td>
                  <td className="px-2 py-2">
                    {formatClassDiv(s.class_name, s.division_name)}
                  </td>
                  <td className="px-2 py-1.5 font-mono">{s.roll_number || "—"}</td>
                  <td className="px-2 py-1.5">{s.parent_name || "—"}</td>
                  <td className="px-2 py-1.5 font-mono">{s.mobile_number || "—"}</td>
                  <td className="px-2 py-1.5 font-mono">
                    {s.whatsapp_number ? (
                      <span className={s.whatsapp_consent ? "text-emerald-700" : "text-slate-600"}>
                        {s.whatsapp_number} {s.whatsapp_consent ? "✓" : ""}
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="px-2 py-1.5">{s.status}</td>
                  <td className="px-3 py-1.5 text-right space-x-1 whitespace-nowrap">
                    <button
                      type="button"
                      onClick={() => openProfile(s.id)}
                      className="inline-flex items-center gap-1 px-2 py-0.5 border border-slate-300 bg-white hover:bg-slate-100 rounded-sm"
                    >
                      <Eye className="w-3 h-3" />
                      Profile
                    </button>
                    {onOpenNewBill && (
                      <button
                        type="button"
                        onClick={() => onOpenNewBill(s)}
                        className="px-2 py-0.5 bg-slate-900 text-white rounded-sm"
                      >
                        Bill
                      </button>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
        {total > 0 && (
          <div className="px-3 py-2 border-t border-slate-200 bg-slate-50 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
            <div className="flex items-center gap-2">
              {loadingStudents && <RefreshCw className="w-3.5 h-3.5 animate-spin text-blue-600" />}
              <span>
                Showing <strong>{Math.min(total, (page - 1) * pageSize + 1)}</strong> –{" "}
                <strong>{Math.min(total, (page - 1) * pageSize + students.length)}</strong> of{" "}
                <strong>{total}</strong> students
              </span>
            </div>
            <div className="flex items-center gap-2">
              <select
                value={pageSize}
                onChange={(e) => setPageSize(Number(e.target.value))}
                className="px-2 py-1 border border-slate-300 rounded-sm bg-white font-medium"
              >
                <option value={50}>50 / page (Fast)</option>
                <option value={100}>100 / page</option>
                <option value={250}>250 / page</option>
                <option value={1000}>Show All (1000)</option>
              </select>
              <button
                type="button"
                disabled={page <= 1 || loadingStudents}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="px-2.5 py-1 border border-slate-300 rounded-sm bg-white hover:bg-slate-100 disabled:opacity-40 font-semibold"
              >
                Prev
              </button>
              <span className="font-mono font-bold px-1.5">
                {page} / {Math.max(1, Math.ceil(total / pageSize))}
              </span>
              <button
                type="button"
                disabled={page >= Math.ceil(total / pageSize) || loadingStudents}
                onClick={() => setPage((p) => p + 1)}
                className="px-2.5 py-1 border border-slate-300 rounded-sm bg-white hover:bg-slate-100 disabled:opacity-40 font-semibold"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Student 8-Tab Profile Modal */}
      {profileId && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <div className="bg-white border border-slate-300 rounded-sm w-full max-w-4xl max-h-[92vh] flex flex-col">
            <div className="px-4 py-2.5 border-b border-slate-200 flex justify-between items-center bg-slate-50">
              <div className="text-sm font-bold text-slate-900">
                {profileData
                  ? `${profileData.basic.full_name} (Adm No: ${profileData.basic.admission_number})`
                  : "Loading Student Profile..."}
              </div>
              <button type="button" onClick={() => setProfileId(null)}>
                <X className="w-4 h-4 text-slate-500" />
              </button>
            </div>

            {profileData && (
              <>
                <div className="px-3 pt-2 border-b border-slate-200 flex flex-wrap gap-1 bg-slate-50 text-xs">
                  {[
                    { id: "basic", label: "Basic Information" },
                    ...(!isTeacher ? [{ id: "guardian", label: "Parent & Guardian" }] : []),
                    { id: "academic", label: "Academic Info" },
                    ...(!isTeacher ? [{ id: "transport", label: "Transport" }] : []),
                    { id: "attendance", label: "Attendance History" },
                    { id: "purchases", label: "Purchase History" },
                    { id: "pending", label: "Pending Payments" },
                    ...(profileData.additional ? [{ id: "additional", label: "Additional Info" }] : []),
                  ].map((t) => (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => setProfileTab(t.id)}
                      className={`px-2.5 py-1.5 font-semibold border-b-2 ${
                        profileTab === t.id
                          ? "border-slate-900 text-slate-900 bg-white"
                          : "border-transparent text-slate-500 hover:text-slate-800"
                      }`}
                    >
                      {t.label}
                    </button>
                  ))}
                </div>

                <div className="p-4 overflow-y-auto text-xs space-y-3">
                  {profileTab === "basic" && (
                    <div className="space-y-3">
                      <div className="flex flex-wrap items-center gap-3 pb-2 border-b border-slate-100">
                        <StudentAvatar
                          studentId={profileId}
                          hasPhoto={profileData.basic.has_photo}
                          name={profileData.basic.full_name}
                          size="lg"
                          refreshTick={photoTick}
                        />
                        {isAdmin && (
                          <label className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-slate-300 bg-slate-50 hover:bg-slate-100 rounded-sm cursor-pointer text-xs font-semibold">
                            <Upload className="w-3.5 h-3.5" />
                            Upload Local Photo
                            <input
                              type="file"
                              accept="image/jpeg,image/png,image/webp"
                              className="hidden"
                              onChange={async (e) => {
                                const file = e.target.files?.[0];
                                if (!file) return;
                                const fd = new FormData();
                                fd.append("photo", file);
                                try {
                                  await studentsApi.uploadPhoto(profileId, fd);
                                  setPhotoTick((t) => t + 1);
                                  openProfile(profileId);
                                  loadStudents();
                                } catch (err) {
                                  alert(err.message);
                                }
                              }}
                            />
                          </label>
                        )}
                        <div className="text-[11px] text-slate-500">
                          Local-only photo storage (never uploaded to Supabase).
                        </div>
                      </div>
                      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                        <div><span className="text-slate-500">Admission No:</span> <strong className="font-mono">{profileData.basic.admission_number}</strong></div>
                        <div><span className="text-slate-500">Admission Date:</span> <strong>{profileData.basic.admission_date || "—"}</strong></div>
                        <div><span className="text-slate-500">Gender:</span> <strong>{profileData.basic.gender || "—"}</strong></div>
                        <div><span className="text-slate-500">Class / Div:</span> <strong>{profileData.basic.class_name} {profileData.basic.division_name}</strong></div>
                        <div><span className="text-slate-500">Roll No:</span> <strong>{profileData.basic.roll_number || "—"}</strong></div>
                        <div><span className="text-slate-500">Academic Year:</span> <strong>{profileData.basic.academic_year_name}</strong></div>
                        <div><span className="text-slate-500">DOB:</span> <strong>{profileData.basic.dob || "—"}</strong></div>
                        <div><span className="text-slate-500">Status:</span> <strong>{profileData.basic.status}</strong></div>
                      </div>
                      {isAdmin && (
                        <div className="border-t border-slate-200 pt-2 flex flex-wrap items-center gap-3">
                          <div>
                            <label className="block font-semibold mb-0.5">Editable WhatsApp Number</label>
                            <input
                              value={profileData.basic.whatsapp_number || ""}
                              onChange={(e) =>
                                setProfileData({
                                  ...profileData,
                                  basic: { ...profileData.basic, whatsapp_number: e.target.value },
                                })
                              }
                              className="px-2 py-1 border border-slate-300 rounded-sm w-44 font-mono"
                            />
                          </div>
                          <label className="inline-flex items-center gap-1.5 mt-4">
                            <input
                              type="checkbox"
                              checked={Boolean(profileData.basic.whatsapp_consent)}
                              onChange={(e) =>
                                setProfileData({
                                  ...profileData,
                                  basic: { ...profileData.basic, whatsapp_consent: e.target.checked },
                                })
                              }
                            />
                            Parent WhatsApp Consent
                          </label>
                          <button
                            type="button"
                            onClick={handleSaveWhatsAppConsent}
                            className="mt-4 px-3 py-1 bg-slate-900 text-white font-semibold rounded-sm"
                          >
                            Save WhatsApp Settings
                          </button>
                        </div>
                      )}
                    </div>
                  )}

                  {profileTab === "guardian" && (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                      {Object.entries(profileData.guardian || {}).map(([k, v]) => (
                        <div key={k} className="border border-slate-100 p-2 rounded-sm">
                          <div className="text-[10px] uppercase text-slate-400">{k.replace(/_/g, " ")}</div>
                          <div className="font-medium text-slate-900">{v || "—"}</div>
                        </div>
                      ))}
                    </div>
                  )}

                  {profileTab === "academic" && (
                    <table className="w-full border border-slate-200">
                      <thead className="bg-slate-100">
                        <tr>
                          <th className="p-2 text-left">Academic Year</th>
                          <th className="p-2 text-left">Class</th>
                          <th className="p-2 text-left">Division</th>
                          <th className="p-2 text-left">Roll No</th>
                          <th className="p-2 text-left">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {(profileData.enrollments || []).map((en) => (
                          <tr key={en.id}>
                            <td className="p-2">{en.academic_year_name}</td>
                            <td className="p-2">{en.class_name}</td>
                            <td className="p-2">{en.division_name || "—"}</td>
                            <td className="p-2">{en.roll_number || "—"}</td>
                            <td className="p-2">{en.status}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}

                  {profileTab === "transport" && (
                    <div className="grid grid-cols-3 gap-2.5">
                      <div className="border border-slate-200 p-2">Bus: <strong>{profileData.transport?.bus || "—"}</strong></div>
                      <div className="border border-slate-200 p-2">Route: <strong>{profileData.transport?.bus_route || "—"}</strong></div>
                      <div className="border border-slate-200 p-2">Stop: <strong>{profileData.transport?.bus_stop || "—"}</strong></div>
                    </div>
                  )}

                  {profileTab === "attendance" && (
                    <table className="w-full border border-slate-200">
                      <thead className="bg-slate-100">
                        <tr>
                          <th className="p-2 text-left">Date</th>
                          <th className="p-2 text-left">Status</th>
                          <th className="p-2 text-left">Remarks</th>
                          <th className="p-2 text-left">Marked By</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {(profileData.attendance_history || []).map((att) => (
                          <tr key={att.id}>
                            <td className="p-2">{att.attendance_date}</td>
                            <td className="p-2 font-semibold">{att.status}</td>
                            <td className="p-2">{att.remarks || "—"}</td>
                            <td className="p-2">{att.marked_by_username}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}

                  {profileTab === "purchases" && (
                    <div className="space-y-3">
                      <div className="grid grid-cols-3 gap-2">
                        <div className="bg-slate-50 border border-slate-200 p-2">
                          Total Purchases: <strong className="font-mono">{formatINRCompact(profileData.store_summary.total_purchase_amount)}</strong>
                        </div>
                        <div className="bg-slate-50 border border-slate-200 p-2">
                          Total Paid: <strong className="font-mono text-emerald-700">{formatINRCompact(profileData.store_summary.total_paid_amount)}</strong>
                        </div>
                        <div className="bg-slate-50 border border-slate-200 p-2">
                          Outstanding: <strong className="font-mono text-amber-700">{formatINRCompact(profileData.store_summary.outstanding_balance)}</strong>
                        </div>
                      </div>
                      {(profileData.store_summary.purchase_history || []).map((s) => (
                        <div key={s.id} className="border border-slate-200 rounded-sm p-2.5 space-y-1">
                          <div className="flex justify-between font-semibold">
                            <span>{s.bill_number} · {new Date(s.bill_date).toLocaleDateString("en-GB")} ({s.payment_status})</span>
                            <div className="space-x-2">
                              <span className="font-mono">{formatINRCompact(s.total_amount)}</span>
                              <button
                                type="button"
                                onClick={async () => {
                                  const full = await storeApi.saleDetail(s.id);
                                  setPrintSale(full);
                                }}
                                className="px-2 py-0.5 border border-slate-300 rounded-sm"
                              >
                                Receipt
                              </button>
                            </div>
                          </div>
                          <div className="text-slate-600">
                            {(s.items || []).map((it) => `${it.product_name}${it.variant_label ? ` (${it.variant_label})` : ""} x${it.quantity}`).join(", ")}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {profileTab === "pending" && (
                    <div className="space-y-2">
                      {(profileData.store_summary.purchase_history || [])
                        .filter((s) => Number(s.pending_amount) > 0 && s.status !== "CANCELLED")
                        .map((s) => (
                          <div key={s.id} className="flex justify-between border border-amber-200 bg-amber-50 p-2 rounded-sm">
                            <span>
                              <strong>{s.bill_number}</strong> ({new Date(s.bill_date).toLocaleDateString("en-GB")})
                            </span>
                            <span className="font-mono font-bold text-amber-800">
                              Pending: {formatINRCompact(s.pending_amount)} / {formatINRCompact(s.total_amount)}
                            </span>
                          </div>
                        ))}
                    </div>
                  )}

                  {profileTab === "additional" && profileData.additional && (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                      {Object.entries(profileData.additional).map(([k, v]) => (
                        <div key={k} className="border border-slate-100 p-2 rounded-sm">
                          <div className="text-[10px] uppercase text-slate-400">{k.replace(/_/g, " ")}</div>
                          <div className="font-medium text-slate-900">{v || "—"}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* CSV Import Modal */}
      {showImport && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <div className="bg-white border border-slate-300 rounded-sm w-full max-w-4xl max-h-[92vh] flex flex-col">
            <div className="px-4 py-2.5 border-b border-slate-200 flex justify-between items-center bg-slate-50">
              <div className="text-sm font-bold flex items-center gap-2">
                <FileSpreadsheet className="w-4 h-4" />
                Central Student Database — 41-Column CSV Import
              </div>
              <button type="button" onClick={() => setShowImport(false)}>
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-4 overflow-y-auto space-y-3 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-4 gap-2 items-end bg-slate-50 p-3 border border-slate-200 rounded-sm">
                <div className="sm:col-span-2">
                  <label className="block font-semibold mb-0.5">Student CSV or Excel File (.csv / .xlsx / .xls)</label>
                  <input
                    type="file"
                    accept=".csv,.xlsx,.xls"
                    onChange={(e) => {
                      setImportFile(e.target.files?.[0] || null);
                      setPreviewRes(null);
                    }}
                    className="w-full"
                  />
                </div>
                <div>
                  <label className="block font-semibold mb-0.5">Academic Year</label>
                  <input
                    value={importYear}
                    onChange={(e) => setImportYear(e.target.value)}
                    className="w-full px-2 py-1 border border-slate-300 rounded-sm bg-white"
                  />
                </div>
                <div>
                  <button
                    type="button"
                    disabled={!importFile || importBusy}
                    onClick={handleCsvPreview}
                    className="w-full py-1.5 px-3 bg-slate-900 disabled:opacity-50 text-white font-semibold rounded-sm"
                  >
                    {importBusy ? "Validating..." : "Preview & Validate"}
                  </button>
                </div>
              </div>

              {previewRes && (
                <div className="space-y-2 border border-slate-200 p-3 rounded-sm">
                  <div className="flex flex-wrap gap-4 font-semibold">
                    <span>Total Rows: {previewRes.total_rows}</span>
                    <span className="text-emerald-700">New: {previewRes.create_count}</span>
                    <span className="text-blue-700">Updates: {previewRes.update_count}</span>
                    <span className="text-red-700">Errors: {previewRes.error_count}</span>
                    <span>Classes: {(previewRes.classes_detected || []).join(", ")}</span>
                  </div>

                  {previewRes.error_count > 0 && (
                    <button
                      type="button"
                      onClick={() => studentsApi.downloadErrorsCsv(previewRes.errors)}
                      className="px-2.5 py-1 border border-red-300 text-red-700 rounded-sm"
                    >
                      Download Import Error CSV
                    </button>
                  )}

                  <div className="max-h-56 overflow-y-auto border border-slate-200">
                    <table className="w-full text-[11px]">
                      <thead className="bg-slate-100">
                        <tr>
                          <th className="p-1.5 text-left">Action</th>
                          <th className="p-1.5 text-left">Adm No</th>
                          <th className="p-1.5 text-left">Name</th>
                          <th className="p-1.5 text-left">Course → Normalized</th>
                          <th className="p-1.5 text-left">Div</th>
                          <th className="p-1.5 text-left">Guardian Mobile</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {(previewRes.preview_rows || []).map((r) => (
                          <tr key={r.row}>
                            <td className="p-1.5 font-mono">{r.action}</td>
                            <td className="p-1.5 font-mono">{r.admission_number}</td>
                            <td className="p-1.5">{r.name}</td>
                            <td className="p-1.5">{r.course_raw} → <strong>{r.normalized_class}</strong></td>
                            <td className="p-1.5">{r.division}</td>
                            <td className="p-1.5 font-mono">{r.guardian_mobile_no || "—"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  <div className="flex items-center justify-between pt-2">
                    <label className="inline-flex items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={updateExisting}
                        onChange={(e) => setUpdateExisting(e.target.checked)}
                      />
                      Update existing student records matched by Admission Number
                    </label>
                    <button
                      type="button"
                      disabled={importBusy || previewRes.valid_count === 0}
                      onClick={handleCsvCommit}
                      className="px-4 py-1.5 bg-emerald-700 text-white font-semibold rounded-sm"
                    >
                      Confirm & Import {previewRes.valid_count} Students
                    </button>
                  </div>
                </div>
              )}

              {importLogs.length > 0 && (
                <div className="border-t border-slate-200 pt-2">
                  <div className="font-bold text-slate-600 mb-1">Recent CSV Imports</div>
                  {importLogs.slice(0, 5).map((l) => (
                    <div key={l.id} className="text-[11px] text-slate-600">
                      {new Date(l.created_at).toLocaleString("en-GB")} · {l.file_name} · Created {l.created_count}, Updated {l.updated_count}, Errors {l.error_count}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Quick Student Add Modal */}
      {showReg && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <form onSubmit={handleRegSubmit} className="bg-white border border-slate-300 rounded-sm w-full max-w-lg p-4 space-y-3 text-xs">
            <div className="flex justify-between items-center border-b border-slate-200 pb-2">
              <h3 className="text-sm font-bold">Register Student</h3>
              <button type="button" onClick={() => setShowReg(false)}><X className="w-4 h-4" /></button>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block font-semibold mb-0.5">Admission No *</label>
                <input required value={regForm.admission_number} onChange={(e) => setRegForm({ ...regForm, admission_number: e.target.value })} className="w-full px-2 py-1.5 border border-slate-300 rounded-sm" />
              </div>
              <div>
                <label className="block font-semibold mb-0.5">Full Name *</label>
                <input required value={regForm.full_name} onChange={(e) => setRegForm({ ...regForm, full_name: e.target.value })} className="w-full px-2 py-1.5 border border-slate-300 rounded-sm" />
              </div>
              <div>
                <label className="block font-semibold mb-0.5">Class</label>
                <select value={regForm.class_id} onChange={(e) => setRegForm({ ...regForm, class_id: e.target.value, division_id: "" })} className="w-full px-2 py-1.5 border border-slate-300 rounded-sm bg-white">
                  <option value="">Select Class</option>
                  {classes.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>
              </div>
              <div>
                <label className="block font-semibold mb-0.5">Division</label>
                <select value={regForm.division_id} onChange={(e) => setRegForm({ ...regForm, division_id: e.target.value })} className="w-full px-2 py-1.5 border border-slate-300 rounded-sm bg-white">
                  <option value="">Select Division</option>
                  {(regClassObj?.divisions || []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                </select>
              </div>
              <div>
                <label className="block font-semibold mb-0.5">Parent Name</label>
                <input value={regForm.parent_name} onChange={(e) => setRegForm({ ...regForm, parent_name: e.target.value })} className="w-full px-2 py-1.5 border border-slate-300 rounded-sm" />
              </div>
              <div>
                <label className="block font-semibold mb-0.5">Guardian Mobile</label>
                <input value={regForm.mobile_number} onChange={(e) => setRegForm({ ...regForm, mobile_number: e.target.value })} className="w-full px-2 py-1.5 border border-slate-300 rounded-sm" />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
              <button type="button" onClick={() => setShowReg(false)} className="px-3 py-1.5 border border-slate-300 rounded-sm">Cancel</button>
              <button type="submit" className="px-4 py-1.5 bg-slate-900 text-white font-semibold rounded-sm">Register Student</button>
            </div>
          </form>
        </div>
      )}

      {/* Promote / Transfer Modal */}
      {showPromote && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <form onSubmit={handlePromoteSubmit} className="bg-white border border-slate-300 rounded-sm w-full max-w-md p-4 space-y-3 text-xs">
            <div className="flex justify-between items-center border-b border-slate-200 pb-2">
              <h3 className="text-sm font-bold">Promote / Update {selectedIds.length} Students</h3>
              <button type="button" onClick={() => setShowPromote(false)}><X className="w-4 h-4" /></button>
            </div>
            <div className="space-y-2">
              <div>
                <label className="block font-semibold mb-0.5">Target Class</label>
                <select value={promoteForm.target_class_id} onChange={(e) => setPromoteForm({ ...promoteForm, target_class_id: e.target.value, target_division_id: "" })} className="w-full px-2 py-1.5 border border-slate-300 rounded-sm bg-white">
                  <option value="">Keep Current Class</option>
                  {classes.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>
              </div>
              <div>
                <label className="block font-semibold mb-0.5">Target Division</label>
                <select value={promoteForm.target_division_id} onChange={(e) => setPromoteForm({ ...promoteForm, target_division_id: e.target.value })} className="w-full px-2 py-1.5 border border-slate-300 rounded-sm bg-white">
                  <option value="">Keep / None</option>
                  {(promoteClassObj?.divisions || []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                </select>
              </div>
              <div>
                <label className="block font-semibold mb-0.5">Academic Year</label>
                <select value={promoteForm.target_academic_year_id} onChange={(e) => setPromoteForm({ ...promoteForm, target_academic_year_id: e.target.value })} className="w-full px-2 py-1.5 border border-slate-300 rounded-sm bg-white">
                  <option value="">Current Year</option>
                  {years.map((y) => <option key={y.id} value={y.id}>{y.name}</option>)}
                </select>
              </div>
              <div>
                <label className="block font-semibold mb-0.5">Student Status</label>
                <select value={promoteForm.status} onChange={(e) => setPromoteForm({ ...promoteForm, status: e.target.value })} className="w-full px-2 py-1.5 border border-slate-300 rounded-sm bg-white">
                  <option value="ACTIVE">Active</option>
                  <option value="INACTIVE">Inactive</option>
                  <option value="TRANSFERRED">Transferred</option>
                  <option value="PASSED_OUT">Passed Out</option>
                </select>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
              <button type="button" onClick={() => setShowPromote(false)} className="px-3 py-1.5 border border-slate-300 rounded-sm">Cancel</button>
              <button type="submit" className="px-4 py-1.5 bg-slate-900 text-white font-semibold rounded-sm">Apply Changes</button>
            </div>
          </form>
        </div>
      )}

      {/* Local Photo Folder Config Modal */}
      {showPhotoCfg && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <div className="bg-white border border-slate-300 rounded-sm w-full max-w-lg p-5 space-y-4 text-sm">
            <div className="flex justify-between items-center border-b border-slate-200 pb-2">
              <h3 className="text-base font-bold flex items-center gap-2">
                <FolderOpen className="w-4 h-4" />
                Local Student Photo Folder (Local-Only)
              </h3>
              <button type="button" onClick={() => setShowPhotoCfg(false)}>
                <X className="w-4 h-4" />
              </button>
            </div>
            {!photoCfg.available ? (
              <div className="p-3 bg-amber-50 border border-amber-200 text-amber-900 rounded-sm">
                Student photos are stored strictly on your local school LAN server and are not uploaded to Supabase cloud.
              </div>
            ) : (
              <>
                <p className="text-xs text-slate-600">
                  Choose a folder on your computer or enter its local path. Photos named by{" "}
                  <strong>Student Name</strong> (e.g. <code className="bg-slate-100 px-1">ESHAL OP.jpg</code>) or{" "}
                  <strong>Admission Number</strong> (e.g. <code className="bg-slate-100 px-1">KG1837.jpg</code>,{" "}
                  <code className="bg-slate-100 px-1">1025.png</code>) are auto-matched locally. Leave blank for
                  default <code className="bg-slate-100 px-1">student_photos/</code>.
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={async () => {
                      try {
                        const res = await studentsApi.browsePhotoFolder();
                        if (res.supported && !res.cancelled && res.folder_path) {
                          setPhotoCfg((prev) => ({
                            ...prev,
                            folder_path: res.folder_path,
                            resolved_path: res.folder_path,
                          }));
                        } else if (!res.supported) {
                          alert("Native folder dialog is unavailable on this host; use 'Import Folder from Device' or type the path below.");
                        }
                      } catch (err) {
                        alert(err.message);
                      }
                    }}
                    className="inline-flex items-center justify-center gap-1.5 px-3 py-2 border border-slate-300 bg-slate-50 hover:bg-slate-100 font-semibold rounded-sm text-xs"
                  >
                    <FolderOpen className="w-4 h-4" />
                    Browse Folder on Server PC
                  </button>

                  <label className="inline-flex items-center justify-center gap-1.5 px-3 py-2 border border-blue-700 bg-blue-50 hover:bg-blue-100 text-blue-900 font-semibold rounded-sm cursor-pointer text-xs">
                    <Upload className="w-4 h-4" />
                    Select Folder from This Device
                    <input
                      type="file"
                      multiple
                      webkitdirectory=""
                      directory=""
                      accept="image/jpeg,image/png,image/webp"
                      className="hidden"
                      onChange={async (e) => {
                        const files = Array.from(e.target.files || []);
                        if (!files.length) return;
                        const fd = new FormData();
                        files.forEach((f) => fd.append("photos", f));
                        try {
                          const res = await studentsApi.uploadPhotoFolder(fd);
                          setPhotoTick((t) => t + 1);
                          setBanner(
                            `Imported & matched ${res.matched_students} student photos into ${res.folder_path}.`
                          );
                          setShowPhotoCfg(false);
                          loadStudents();
                        } catch (err) {
                          alert(err.message);
                        } finally {
                          e.target.value = "";
                        }
                      }}
                    />
                  </label>
                </div>

                <div>
                  <label className="block font-semibold mb-1 text-xs">Local Folder Path</label>
                  <input
                    type="text"
                    value={photoCfg.folder_path || ""}
                    onChange={(e) => setPhotoCfg({ ...photoCfg, folder_path: e.target.value })}
                    placeholder={photoCfg.resolved_path || "/Users/.../student_photos"}
                    className="w-full px-3 py-2 border border-slate-300 rounded-sm font-mono text-xs"
                  />
                  {photoCfg.resolved_path && (
                    <div className="text-xs text-slate-500 mt-1">
                      Current folder: <span className="font-mono">{photoCfg.resolved_path}</span>
                    </div>
                  )}
                </div>
                <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
                  <button
                    type="button"
                    onClick={() => setShowPhotoCfg(false)}
                    className="px-3 py-2 border border-slate-300 rounded-sm text-xs font-semibold"
                  >
                    Close
                  </button>
                  <button
                    type="button"
                    onClick={async () => {
                      try {
                        const saved = await studentsApi.savePhotoConfig(photoCfg.folder_path || "");
                        setPhotoCfg(saved);
                        const res = await studentsApi.scanPhotoFolder(photoCfg.folder_path || "");
                        setPhotoTick((t) => t + 1);
                        setBanner(
                          `Photo folder set (${res.folder_path}): matched ${res.matched_students} of ${res.total_image_files} image(s).`
                        );
                        setShowPhotoCfg(false);
                        loadStudents();
                      } catch (err) {
                        alert(err.message);
                      }
                    }}
                    className="px-4 py-2 bg-slate-900 text-white font-semibold rounded-sm text-xs"
                  >
                    Save Folder & Scan Photos
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {showGjModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <div className="bg-white border border-slate-300 rounded-sm w-full max-w-lg p-4 space-y-3">
            <div className="flex justify-between items-center border-b border-slate-200 pb-2">
              <div className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                <Database className="w-4 h-4 text-blue-700" /> e-School Live Sync (OFFICE2\GJ — Read Only)
              </div>
              <button type="button" onClick={() => setShowGjModal(false)}>
                <X className="w-4 h-4" />
              </button>
            </div>

            <p className="text-xs text-slate-600">
              Reads <b>strictly read-only</b> from <code className="bg-slate-100 px-1">SCHOOL2627</code> on Office2 into your local PC database &amp; lightweight Supabase sync without changing anything in e-School or Attendance. Requires a <b>SQL Server Username &amp; Password</b> (Windows Auth across workgroup PCs fails with SSPI).
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
              <div>
                <label className="block font-semibold mb-1">SQL Server Host / Port</label>
                <input
                  type="text"
                  value={gjCfg.server}
                  onChange={(e) => setGjCfg({ ...gjCfg, server: e.target.value })}
                  className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm font-mono"
                />
              </div>
              <div>
                <label className="block font-semibold mb-1">Database Name</label>
                <input
                  type="text"
                  value={gjCfg.database}
                  onChange={(e) => setGjCfg({ ...gjCfg, database: e.target.value })}
                  className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm font-mono"
                />
              </div>
              <div>
                <label className="block font-semibold mb-1">SQL Username</label>
                <input
                  type="text"
                  value={gjCfg.user}
                  onChange={(e) => setGjCfg({ ...gjCfg, user: e.target.value })}
                  placeholder="e.g. ies_reader or sa"
                  className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm font-mono"
                />
              </div>
              <div>
                <label className="block font-semibold mb-1">
                  SQL Password {gjCfg.has_password ? "(Saved ✓)" : ""}
                </label>
                <input
                  type="password"
                  value={gjCfg.password}
                  onChange={(e) => setGjCfg({ ...gjCfg, password: e.target.value })}
                  placeholder={gjCfg.has_password ? "•••• (blank to keep)" : "Enter SQL password"}
                  className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm font-mono"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block font-semibold mb-1">Photos Source Folder (linkedFiles)</label>
                <input
                  type="text"
                  value={gjCfg.photos_dir}
                  onChange={(e) => setGjCfg({ ...gjCfg, photos_dir: e.target.value })}
                  className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm font-mono"
                />
              </div>
              <div className="flex items-center gap-2 pt-1">
                <input
                  id="gjEnabled"
                  type="checkbox"
                  checked={Boolean(gjCfg.enabled)}
                  onChange={(e) => setGjCfg({ ...gjCfg, enabled: e.target.checked })}
                />
                <label htmlFor="gjEnabled" className="font-semibold">
                  Auto Live Sync in Background
                </label>
              </div>
              <div>
                <label className="block font-semibold mb-1">Interval (minutes)</label>
                <input
                  type="number"
                  min={1}
                  max={1440}
                  value={gjCfg.interval_minutes}
                  onChange={(e) => setGjCfg({ ...gjCfg, interval_minutes: Number(e.target.value) })}
                  className="w-full px-2.5 py-1.5 border border-slate-300 rounded-sm"
                />
              </div>
            </div>

            {gjCfg.last_import && (
              <div className="text-[11px] text-slate-600 bg-slate-50 border border-slate-200 rounded-sm px-2.5 py-1.5">
                Last sync: <b>{new Date(gjCfg.last_import.created_at).toLocaleString()}</b> — Created{" "}
                {gjCfg.last_import.created_count}, Updated {gjCfg.last_import.updated_count}
              </div>
            )}

            {gjTestRes && (
              <div
                className={`text-xs p-2.5 rounded-sm border ${
                  gjTestRes.ok
                    ? "bg-emerald-50 border-emerald-200 text-emerald-900"
                    : "bg-red-50 border-red-200 text-red-800"
                }`}
              >
                {gjTestRes.ok
                  ? `Connected! Detected table ${gjTestRes.student_table || "—"} (${gjTestRes.student_row_count} rows).`
                  : `Connection failed: ${gjTestRes.error}`}
              </div>
            )}

            <div className="flex flex-wrap justify-end gap-2 pt-2 border-t border-slate-200">
              <button
                type="button"
                disabled={gjBusy}
                onClick={async () => {
                  setGjBusy(true);
                  try {
                    const res = await studentsApi.testGjschool(gjCfg);
                    setGjTestRes(res);
                  } catch (err) {
                    setGjTestRes({ ok: false, error: err.message });
                  } finally {
                    setGjBusy(false);
                  }
                }}
                className="px-3 py-1.5 border border-slate-300 rounded-sm text-xs font-semibold hover:bg-slate-50"
              >
                Test Connection
              </button>
              <button
                type="button"
                disabled={gjBusy}
                onClick={async () => {
                  setGjBusy(true);
                  try {
                    await studentsApi.saveGjschoolConfig(gjCfg);
                    setBanner("Saved e-School SQL live sync settings.");
                    setGjTestRes({ ok: true, student_table: "Settings saved", student_row_count: "ready" });
                  } catch (err) {
                    alert(err.message);
                  } finally {
                    setGjBusy(false);
                  }
                }}
                className="px-3 py-1.5 bg-slate-800 text-white rounded-sm text-xs font-semibold"
              >
                Save Settings
              </button>
              <button
                type="button"
                disabled={gjBusy}
                onClick={async () => {
                  setGjBusy(true);
                  try {
                    await studentsApi.saveGjschoolConfig(gjCfg);
                    const res = await studentsApi.syncGjschoolNow({
                      academic_year: importYear,
                      ...gjCfg,
                    });
                    setPhotoTick((t) => t + 1);
                    setBanner(
                      `e-School sync complete (${res.student_table}): fetched ${res.total_fetched}, created ${res.created_count}, updated ${res.updated_count}, photos ${res.photos_synced}.`
                    );
                    setShowGjModal(false);
                    loadMeta();
                    loadStudents();
                  } catch (err) {
                    setGjTestRes({ ok: false, error: err.message });
                  } finally {
                    setGjBusy(false);
                  }
                }}
                className="inline-flex items-center gap-1 px-3 py-1.5 bg-blue-700 hover:bg-blue-800 text-white rounded-sm text-xs font-semibold"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${gjBusy ? "animate-spin" : ""}`} />
                {gjBusy ? "Syncing..." : "Save & Sync Now"}
              </button>
            </div>
          </div>
        </div>
      )}

      {printSale && <ReceiptPrintModal sale={printSale} onClose={() => setPrintSale(null)} />}
    </div>
  );
}
