import React, { useEffect, useState } from "react";
import { FileDown, FileSpreadsheet, FileText, Share2, Upload } from "lucide-react";
import { apiRequest, downloadAuthorizedFile, downloadReportFile, formatClockTime, formatMinutes } from "../api/client";
import StatusBadge from "../components/StatusBadge";

const REPORT_TYPES = [
  { id: "daily", label: "Daily Teacher Attendance Report" },
  { id: "monthly_register", label: "Monthly Attendance Register (Full Grid)" },
  { id: "absent", label: "Absent Teacher Report" },
  { id: "late", label: "Late Arrival Report" },
  { id: "early", label: "Early Departure Report" },
  { id: "department", label: "Department-Wise Attendance Report" },
  { id: "individual", label: "Individual Teacher Report" },
  { id: "monthly", label: "Monthly Attendance Detailed Report" },
];

const IMPORT_TYPES = [
  { id: "EMPLOYEES", label: "Employees" },
  { id: "BIOMETRIC_MAP", label: "Biometric ID Mapping" },
  { id: "ATTENDANCE", label: "Historical Attendance" },
  { id: "HOLIDAYS", label: "Holidays" },
  { id: "SHIFTS", label: "Shifts" },
  { id: "LEAVES", label: "Leave Records" },
];

export default function ReportsPage({ selectedDate, userRole }) {
  const todayIso = new Date().toLocaleDateString("en-CA");
  const [reportType, setReportType] = useState("daily");
  const [startDate, setStartDate] = useState(selectedDate || todayIso);
  const [endDate, setEndDate] = useState(selectedDate || todayIso);
  const [monthParam, setMonthParam] = useState((selectedDate || todayIso).slice(0, 7));
  const [department, setDepartment] = useState("");
  const [employee, setEmployee] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [colorMode, setColorMode] = useState("STATUS_CELL");
  const [orientation, setOrientation] = useState("landscape");
  const [timeFormat, setTimeFormat] = useState("12h");

  // Import Wizard state
  const [importType, setImportType] = useState("EMPLOYEES");
  const [importFile, setImportFile] = useState(null);
  const [overwriteExisting, setOverwriteExisting] = useState(false);
  const [columnMapping, setColumnMapping] = useState({});
  const [wizardPreview, setWizardPreview] = useState(null);
  const [wizardCommit, setWizardCommit] = useState(null);
  const [wizardBusy, setWizardBusy] = useState(false);

  const [departments, setDepartments] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [previewRows, setPreviewRows] = useState([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    apiRequest("/departments/").then((d) => setDepartments(d.results || d)).catch(() => {});
    apiRequest("/employees/").then((e) => setEmployees(e.results || e)).catch(() => {});
  }, []);

  const buildParams = (extra = {}) => {
    const p = {
      color_mode: colorMode,
      orientation,
      time_format: timeFormat,
      ...extra,
    };
    if (reportType === "monthly_register") {
      p.month = monthParam;
    } else {
      if (startDate) p.start_date = startDate;
      if (endDate) p.end_date = endDate;
    }
    if (department) p.department = department;
    if (employee) p.employee = employee;
    if (statusFilter) p.status = statusFilter;
    if (reportType === "absent") p.status = "A";
    if (reportType === "late") p.late_only = "true";
    if (reportType === "early") p.early_only = "true";
    return p;
  };

  useEffect(() => {
    setLoading(true);
    const qs = new URLSearchParams(buildParams()).toString();
    apiRequest(`/attendance/?${qs}`)
      .then((res) => setPreviewRows(res.results || res))
      .finally(() => setLoading(false));
  }, [reportType, startDate, endDate, monthParam, department, employee, statusFilter]);

  const handleDownload = (fmt, share = false) => {
    downloadReportFile(buildParams({ format: fmt, report_type: reportType }), share).catch((e) =>
      alert(e.message)
    );
  };

  const handleWizardPreview = async () => {
    if (!importFile) return;
    setWizardBusy(true);
    setWizardCommit(null);
    try {
      const fd = new FormData();
      fd.append("file", importFile);
      fd.append("import_type", importType);
      fd.append("overwrite_existing", String(overwriteExisting));
      const res = await apiRequest("/import/preview/", { method: "POST", body: fd });
      setWizardPreview(res);
      setColumnMapping(res.suggested_mapping || {});
    } catch (err) {
      alert(err.message);
    } finally {
      setWizardBusy(false);
    }
  };

  const handleWizardCommit = async () => {
    if (!importFile) return;
    setWizardBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", importFile);
      fd.append("import_type", importType);
      fd.append("overwrite_existing", String(overwriteExisting));
      fd.append("column_mapping", JSON.stringify(columnMapping));
      const res = await apiRequest("/import/commit/", { method: "POST", body: fd });
      setWizardCommit(res);
    } catch (err) {
      alert(err.message);
    } finally {
      setWizardBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-6 gap-3">
          <div className="lg:col-span-2">
            <label className="block text-xs font-semibold text-slate-600 mb-1">Report Type</label>
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            >
              {REPORT_TYPES.map((rt) => (
                <option key={rt.id} value={rt.id}>
                  {rt.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">From Date</label>
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">To Date</label>
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Department</label>
            <select
              value={department}
              onChange={(e) => setDepartment(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            >
              <option value="">All Departments</option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Employee</label>
            <select
              value={employee}
              onChange={(e) => setEmployee(e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
            >
              <option value="">All Teachers</option>
              {employees.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.employee_code} - {e.full_name}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-100">
          <div className="flex items-center gap-3">
            <label className="text-xs font-semibold text-slate-600">Status:</label>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-3 py-1.5 rounded-lg border border-slate-300 text-xs"
            >
              <option value="">Any Status</option>
              <option value="P">Present (P)</option>
              <option value="A">Absent (A)</option>
              <option value="½P">Half Day (½P)</option>
              <option value="WO">Weekly Off (WO)</option>
            </select>
            <span className="text-xs text-slate-500">
              Previewing <b>{previewRows.length}</b> matching record(s)
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {reportType === "monthly_register" && (
              <input
                type="month"
                value={monthParam}
                onChange={(e) => setMonthParam(e.target.value)}
                className="px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs"
              />
            )}
            <select
              value={colorMode}
              onChange={(e) => setColorMode(e.target.value)}
              className="px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs"
            >
              <option value="STATUS_CELL">Status Color</option>
              <option value="FULL_ROW">Full Row Color</option>
              <option value="MONOCHROME">Monochrome B&W</option>
            </select>
            <select
              value={orientation}
              onChange={(e) => setOrientation(e.target.value)}
              className="px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs"
            >
              <option value="landscape">A4 Landscape</option>
              <option value="portrait">A4 Portrait</option>
            </select>
            <button
              onClick={() => handleDownload("xlsx", false)}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold"
            >
              <FileSpreadsheet className="w-4 h-4" /> Export Excel (.xlsx)
            </button>
            <button
              onClick={() => handleDownload("xlsx", true)}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
            >
              <Share2 className="w-4 h-4" /> Share
            </button>
            <button
              onClick={() => handleDownload("pdf")}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold"
            >
              <FileText className="w-4 h-4" /> Export PDF (.pdf)
            </button>
            <button
              onClick={() => handleDownload("csv")}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-900 text-white text-xs font-semibold"
            >
              <FileDown className="w-4 h-4" /> Export CSV (.csv)
            </button>
          </div>
        </div>
      </div>

      {/* Excel Import Wizard (Admin Only) */}
      {userRole === "ADMIN" && (
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h4 className="text-sm font-bold text-slate-900">Excel Import Wizard</h4>
            <p className="text-xs text-slate-500">
              Import teachers, biometric ID mappings, holidays, shifts, leaves, or historical attendance with row-level validation.
            </p>
          </div>
          <button
            type="button"
            onClick={() =>
              downloadAuthorizedFile(
                `/import/template/?type=${importType}`,
                `ies_template_${importType.toLowerCase()}.xlsx`
              ).catch((e) => alert(e.message))
            }
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 hover:bg-slate-50 text-xs font-semibold"
          >
            <FileDown className="w-3.5 h-3.5" /> Download Template
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end text-xs">
          <div>
            <label className="block font-semibold text-slate-600 mb-1">Import Type</label>
            <select
              value={importType}
              onChange={(e) => {
                setImportType(e.target.value);
                setWizardPreview(null);
                setWizardCommit(null);
              }}
              className="w-full px-3 py-2 rounded-lg border border-slate-300"
            >
              {IMPORT_TYPES.map((t) => (
                <option key={t.id} value={t.id}>{t.label}</option>
              ))}
            </select>
          </div>
          <div className="sm:col-span-2">
            <label className="block font-semibold text-slate-600 mb-1">Select File (.xlsx, .xls, .csv)</label>
            <input
              type="file"
              accept=".xlsx,.xls,.xlsm,.csv"
              onChange={(e) => {
                setImportFile(e.target.files?.[0] || null);
                setWizardPreview(null);
                setWizardCommit(null);
              }}
              className="w-full text-xs"
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={!importFile || wizardBusy}
              onClick={handleWizardPreview}
              className="px-3 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white font-semibold"
            >
              Validate & Preview
            </button>
            {wizardPreview && wizardPreview.valid_count > 0 && (
              <button
                type="button"
                disabled={wizardBusy}
                onClick={handleWizardCommit}
                className="inline-flex items-center gap-1 px-3 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold"
              >
                <Upload className="w-3.5 h-3.5" /> Import ({wizardPreview.valid_count})
              </button>
            )}
          </div>
        </div>

        <label className="inline-flex items-center gap-2 text-xs text-slate-700">
          <input
            type="checkbox"
            checked={overwriteExisting}
            onChange={(e) => setOverwriteExisting(e.target.checked)}
          />
          Overwrite existing records if duplicates are present (disabled by default for safety)
        </label>

        {wizardPreview && (
          <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 space-y-2 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>
                Total Rows: <b>{wizardPreview.total_rows}</b> | Valid: <b className="text-emerald-700">{wizardPreview.valid_count}</b> | Errors: <b className="text-red-700">{wizardPreview.error_count}</b> | Duplicates: <b>{wizardPreview.duplicate_count}</b>
              </span>
              {wizardPreview.errors?.length > 0 && (
                <button
                  type="button"
                  onClick={() =>
                    downloadAuthorizedFile("/import/error-report/", "ies_import_errors.xlsx", {
                      method: "POST",
                      body: JSON.stringify({ errors: wizardPreview.errors }),
                    })
                  }
                  className="px-2.5 py-1 rounded bg-red-600 text-white font-semibold"
                >
                  Download Error Report
                </button>
              )}
            </div>
            {wizardPreview.errors?.slice(0, 8).map((err, i) => (
              <div key={i} className="text-red-700 font-mono">
                Row {err.row}: {err.messages.join("; ")}
              </div>
            ))}
          </div>
        )}

        {wizardCommit && (
          <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-900 font-semibold">
            Import Complete — Created: {wizardCommit.created_count}, Updated: {wizardCommit.updated_count}, Skipped: {wizardCommit.skipped_count}, Errors: {wizardCommit.error_count}
          </div>
        )}
      </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="overflow-x-auto max-h-[500px]">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200 sticky top-0">
              <tr>
                <th className="px-4 py-2.5">Date</th>
                <th className="px-4 py-2.5">Code</th>
                <th className="px-4 py-2.5">Name</th>
                <th className="px-4 py-2.5">Department</th>
                <th className="px-4 py-2.5">In Time</th>
                <th className="px-4 py-2.5">Out Time</th>
                <th className="px-4 py-2.5">Work Time</th>
                <th className="px-4 py-2.5">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-slate-400">
                    Loading report preview...
                  </td>
                </tr>
              ) : (
                previewRows.slice(0, 150).map((r) => (
                  <tr key={r.id}>
                    <td className="px-4 py-2 time-text whitespace-nowrap">{r.attendance_date}</td>
                    <td className="px-4 py-2 time-text">{r.employee_code}</td>
                    <td className="px-4 py-2 font-medium">{r.employee_name}</td>
                    <td className="px-4 py-2">{r.department_name}</td>
                    <td className="px-4 py-2 time-text whitespace-nowrap">{formatClockTime(r.actual_in)}</td>
                    <td className="px-4 py-2 time-text whitespace-nowrap">
                      {r.is_system_entry_out ? (
                        <span className="text-amber-700 font-semibold">Missed OUT</span>
                      ) : (
                        formatClockTime(r.actual_out)
                      )}
                    </td>
                    <td className="px-4 py-2 time-text whitespace-nowrap">{formatMinutes(r.work_duration_minutes)}</td>
                    <td className="px-4 py-2">
                      <StatusBadge code={r.status_code} isLate={r.is_late} />
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
