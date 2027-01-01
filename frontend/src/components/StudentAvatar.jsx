import React, { useState } from "react";
import { getStoredToken } from "../api/client";

const API_ROOT = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

export default function StudentAvatar({
  studentId,
  hasPhoto = false,
  name = "",
  size = "sm",
  refreshTick = 0,
}) {
  const [failed, setFailed] = useState(false);
  const sizeCls =
    size === "lg"
      ? "w-14 h-14 text-base"
      : size === "md"
      ? "w-9 h-9 text-xs"
      : "w-7 h-7 text-[10px]";

  const initials = (name || "ST")
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() || "")
    .join("");

  if (!hasPhoto || failed || !studentId) {
    return (
      <div
        className={`${sizeCls} rounded-sm bg-slate-200 text-slate-700 font-bold flex items-center justify-center shrink-0 border border-slate-300`}
      >
        {initials || "ST"}
      </div>
    );
  }

  const token = getStoredToken();
  const src = `${API_ROOT}/api/students/${studentId}/photo/?t=${encodeURIComponent(token)}${
    refreshTick ? `&v=${refreshTick}` : ""
  }`;

  return (
    <img
      src={src}
      alt={name}
      loading="lazy"
      decoding="async"
      onError={() => setFailed(true)}
      className={`${sizeCls} rounded-sm object-cover shrink-0 border border-slate-300 bg-slate-100`}
    />
  );
}
