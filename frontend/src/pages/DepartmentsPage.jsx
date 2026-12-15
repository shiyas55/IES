import React, { useEffect, useState } from "react";
import { Building2, Users } from "lucide-react";
import { apiRequest } from "../api/client";

export default function DepartmentsPage({ onOpenDepartment }) {
  const [departments, setDepartments] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiRequest("/departments/")
      .then((res) => setDepartments(res.results || res))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-sm text-slate-500">
        Loading departments...
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
      {departments.map((dept) => (
        <div
          key={dept.id}
          className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm flex flex-col justify-between"
        >
          <div>
            <div className="flex items-center justify-between mb-3">
              <div className="p-2.5 rounded-lg bg-blue-50 text-blue-600">
                <Building2 className="w-5 h-5" />
              </div>
              <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                Active
              </span>
            </div>
            <h3 className="text-lg font-bold text-slate-900">{dept.name}</h3>
            <p className="text-xs text-slate-500 mt-1">
              {dept.description || `School department (${dept.short_name || dept.name})`}
            </p>
          </div>

          <div className="mt-5 pt-4 border-t border-slate-100 flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-slate-700">
              <Users className="w-4 h-4 text-slate-400" />
              {dept.employee_count} Active Staff
            </span>
            <button
              onClick={() => onOpenDepartment(dept.id)}
              className="text-xs font-semibold text-blue-600 hover:text-blue-800"
            >
              View Daily Records →
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
