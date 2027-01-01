import { apiRequest, downloadAuthorizedFile } from "./client";

export const formatINR = (val) => {
  const num = Number(val || 0);
  if (Number.isNaN(num)) return "₹0.00";
  return `₹${num.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
};

export const formatINRCompact = (val) => {
  const num = Number(val || 0);
  if (Number.isNaN(num)) return "₹0";
  return `₹${num.toLocaleString("en-IN", {
    minimumFractionDigits: num % 1 === 0 ? 0 : 2,
    maximumFractionDigits: 2,
  })}`;
};

export const studentsApi = {
  academicYears: () => apiRequest("/students/academic-years/"),
  createAcademicYear: (data) =>
    apiRequest("/students/academic-years/", { method: "POST", body: JSON.stringify(data) }),
  classes: () => apiRequest("/students/classes/"),
  createClassOrDivision: (data) =>
    apiRequest("/students/classes/create/", { method: "POST", body: JSON.stringify(data) }),
  list: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    ).toString();
    return apiRequest(`/students/${qs ? `?${qs}` : ""}`);
  },
  detail: (id) => apiRequest(`/students/${id}/`),
  update: (id, data) =>
    apiRequest(`/students/${id}/`, { method: "PATCH", body: JSON.stringify(data) }),
  quickRegister: (data) =>
    apiRequest("/students/quick-register/", { method: "POST", body: JSON.stringify(data) }),
  promote: (data) =>
    apiRequest("/students/promote/", { method: "POST", body: JSON.stringify(data) }),
  previewCsv: (formData) =>
    apiRequest("/students/import/preview/", { method: "POST", body: formData, timeoutMs: 60000 }),
  commitCsv: (formData) =>
    apiRequest("/students/import/commit/", { method: "POST", body: formData, timeoutMs: 90000 }),
  importLogs: () => apiRequest("/students/import/logs/"),
  exportCsv: (classId = "") =>
    downloadAuthorizedFile(
      `/students/export/${classId ? `?class_id=${classId}` : ""}`,
      "ies_students_export.csv"
    ),
  downloadErrorsCsv: (errors) =>
    downloadAuthorizedFile("/students/import/errors-csv/", "student_import_errors.csv", {
      method: "POST",
      body: JSON.stringify({ errors }),
    }),
  attendanceList: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    ).toString();
    return apiRequest(`/students/attendance/${qs ? `?${qs}` : ""}`);
  },
  markAttendance: (data) =>
    apiRequest("/students/attendance/mark/", {
      method: "POST",
      body: JSON.stringify(data),
      timeoutMs: 60000,
    }),
  clearAttendance: (data) =>
    apiRequest("/students/attendance/clear/", {
      method: "POST",
      body: JSON.stringify(data),
      timeoutMs: 60000,
    }),
  absentees: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    ).toString();
    return apiRequest(`/students/attendance/absentees/${qs ? `?${qs}` : ""}`);
  },
  sendAbsentWhatsApp: (data) =>
    apiRequest("/students/attendance/send-absent-whatsapp/", {
      method: "POST",
      body: JSON.stringify(data),
      timeoutMs: 60000,
    }),
  teacherConfirmList: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    ).toString();
    return apiRequest(`/students/attendance/teacher-confirm-list/${qs ? `?${qs}` : ""}`);
  },
  clearTeacherLoginLogs: () =>
    apiRequest("/students/attendance/teacher-login-logs/", { method: "DELETE" }),
  sendTeacherConfirmWhatsApp: (data) =>
    apiRequest("/students/attendance/send-teacher-confirm-whatsapp/", {
      method: "POST",
      body: JSON.stringify(data),
      timeoutMs: 60000,
    }),
  assignClassTeacher: (data) =>
    apiRequest("/users/class-teachers/", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  staffList: () => apiRequest("/employees/?page_size=200"),
  checkWhatsAppNumbers: (verifyBridge = false) =>
    apiRequest(`/students/check-whatsapp-numbers/${verifyBridge ? "?verify_bridge=1" : ""}`, {
      timeoutMs: 60000,
    }),
  syncAttendanceCloud: () =>
    apiRequest("/students/attendance/sync-cloud/", { method: "POST" }),
  photoConfig: () => apiRequest("/students/photo-config/"),
  savePhotoConfig: (folder_path) =>
    apiRequest("/students/photo-config/", {
      method: "PATCH",
      body: JSON.stringify({ folder_path }),
    }),
  scanPhotoFolder: (folder_path) =>
    apiRequest("/students/photo-config/scan/", {
      method: "POST",
      body: JSON.stringify(folder_path !== undefined ? { folder_path } : {}),
    }),
  browsePhotoFolder: () =>
    apiRequest("/students/photo-config/browse/", { method: "POST", timeoutMs: 65000 }),
  uploadPhotoFolder: (formData) =>
    apiRequest("/students/photo-config/upload-folder/", {
      method: "POST",
      body: formData,
      timeoutMs: 120000,
    }),
  uploadPhoto: (studentId, formData) =>
    apiRequest(`/students/${studentId}/photo/`, {
      method: "POST",
      body: formData,
    }),
  gjschoolConfig: () => apiRequest("/students/gjschool/"),
  saveGjschoolConfig: (data) =>
    apiRequest("/students/gjschool/", {
      method: "POST",
      body: JSON.stringify({ ...data, action: "save" }),
    }),
  testGjschool: (data) =>
    apiRequest("/students/gjschool/", {
      method: "POST",
      body: JSON.stringify({ ...data, action: "test" }),
    }),
  syncGjschoolNow: (data = {}) =>
    apiRequest("/students/gjschool/sync/", {
      method: "POST",
      body: JSON.stringify(data),
      timeoutMs: 120000,
    }),
};

export const storeApi = {
  dashboard: (date = "") => apiRequest(`/store/dashboard/${date ? `?date=${date}` : ""}`),
  categories: (activeOnly = false) =>
    apiRequest(`/store/categories/${activeOnly ? "?active_only=true" : ""}`),
  createCategory: (data) =>
    apiRequest("/store/categories/", { method: "POST", body: JSON.stringify(data) }),
  updateCategory: (id, data) =>
    apiRequest(`/store/categories/${id}/`, { method: "PATCH", body: JSON.stringify(data) }),
  products: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    ).toString();
    return apiRequest(`/store/products/${qs ? `?${qs}` : ""}`);
  },
  createProduct: (data) =>
    apiRequest("/store/products/", { method: "POST", body: JSON.stringify(data) }),
  updateProduct: (id, data) =>
    apiRequest(`/store/products/${id}/`, { method: "PATCH", body: JSON.stringify(data) }),
  exportProductsExcel: () =>
    downloadAuthorizedFile("/store/products/export-excel/", "ies_store_products.xlsx"),
  importProductsExcel: (formData) =>
    apiRequest("/store/products/import-excel/", { method: "POST", body: formData, timeoutMs: 60000 }),
  packages: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    ).toString();
    return apiRequest(`/store/packages/${qs ? `?${qs}` : ""}`);
  },
  createPackage: (data) =>
    apiRequest("/store/packages/", { method: "POST", body: JSON.stringify(data) }),
  updatePackage: (id, data) =>
    apiRequest(`/store/packages/${id}/`, { method: "PATCH", body: JSON.stringify(data) }),
  suppliers: () => apiRequest("/store/suppliers/"),
  createSupplier: (data) =>
    apiRequest("/store/suppliers/", { method: "POST", body: JSON.stringify(data) }),
  updateSupplier: (id, data) =>
    apiRequest(`/store/suppliers/${id}/`, { method: "PATCH", body: JSON.stringify(data) }),
  purchases: () => apiRequest("/store/stock/entries/"),
  createStockEntryOrPurchase: (data) =>
    apiRequest("/store/stock/entries/", { method: "POST", body: JSON.stringify(data) }),
  verifyStock: (data) =>
    apiRequest("/store/stock/verify/", { method: "POST", body: JSON.stringify(data) }),
  stockMovements: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    ).toString();
    return apiRequest(`/store/stock/movements/${qs ? `?${qs}` : ""}`);
  },
  sales: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    ).toString();
    return apiRequest(`/store/sales/${qs ? `?${qs}` : ""}`);
  },
  saleDetail: (id) => apiRequest(`/store/sales/${id}/`),
  createSale: (data) =>
    apiRequest("/store/sales/", { method: "POST", body: JSON.stringify(data) }),
  cancelSale: (id, reason) =>
    apiRequest(`/store/sales/${id}/cancel/`, { method: "POST", body: JSON.stringify({ reason }) }),
  downloadReceiptPdf: (id, format = "A4") =>
    downloadAuthorizedFile(`/store/sales/${id}/receipt-pdf/?format=${format}`, `bill_${format}.pdf`),
  sendSaleWhatsApp: (id, payload = {}) =>
    apiRequest(`/store/sales/${id}/send-whatsapp/`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  pendingPayments: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    ).toString();
    return apiRequest(`/store/pending-payments/${qs ? `?${qs}` : ""}`);
  },
  collectPendingPayment: (data) =>
    apiRequest("/store/pending-payments/collect/", { method: "POST", body: JSON.stringify(data) }),
  returns: () => apiRequest("/store/returns/"),
  createReturn: (data) =>
    apiRequest("/store/returns/", { method: "POST", body: JSON.stringify(data) }),
  report: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    ).toString();
    return apiRequest(`/store/reports/${qs ? `?${qs}` : ""}`);
  },
  downloadReport: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    ).toString();
    return downloadAuthorizedFile(
      `/store/reports/?${qs}`,
      `ies_store_${params.report_type || "report"}.${params.format || "xlsx"}`
    );
  },
  settings: () => apiRequest("/store/settings/"),
  updateSettings: (data) =>
    apiRequest("/store/settings/", { method: "PATCH", body: JSON.stringify(data) }),
  auditLogs: () => apiRequest("/store/audit-logs/"),
};

export const campusApi = {
  liveState: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
    ).toString();
    return apiRequest(`/campus/live-state/${qs ? `?${qs}` : ""}`);
  },
  timetable: (dayOfWeek = "ALL") =>
    apiRequest(`/campus/timetable/?day_of_week=${encodeURIComponent(dayOfWeek)}`),
  upsertSlot: (data) =>
    apiRequest("/campus/timetable/slot/", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  periods: () => apiRequest("/campus/periods/"),
  savePeriod: (data) =>
    apiRequest("/campus/periods/", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  rooms: () => apiRequest("/campus/rooms/"),
  saveRoom: (data) =>
    apiRequest("/campus/rooms/", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  assignSubstitute: (data) =>
    apiRequest("/campus/assign-substitute/", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  markTeacherLeave: (data) =>
    apiRequest("/campus/mark-teacher-leave/", {
      method: "POST",
      body: JSON.stringify(data),
    }),
};
