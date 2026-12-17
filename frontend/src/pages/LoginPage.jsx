import React, { useEffect, useState } from "react";
import { Download, Lock } from "lucide-react";
import { apiRequest, setStoredToken } from "../api/client";

export default function LoginPage({ onLoginSuccess, portalMode = "DEFAULT", onSwitchPortal }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [installPrompt, setInstallPrompt] = useState(null);

  useEffect(() => {
    const handler = (e) => {
      e.preventDefault();
      setInstallPrompt(e);
    };
    window.addEventListener("beforeinstallprompt", handler);
    return () => window.removeEventListener("beforeinstallprompt", handler);
  }, []);

  const handleInstallApp = async () => {
    if (!installPrompt) return;
    installPrompt.prompt();
    try {
      await installPrompt.userChoice;
    } catch {
      // ignore
    }
    setInstallPrompt(null);
  };

  const isTeacherLogin = portalMode === "TEACHER";
  const isOfficialLogin = portalMode === "OFFICIAL";

  const title = isTeacherLogin
    ? "Class Teacher Attendance"
    : isOfficialLogin
    ? "Official Attendance Portal Sign In"
    : "Irshad English School";

  const subtitle = isTeacherLogin
    ? "Melattur · My Class Daily Attendance Only"
    : isOfficialLogin
    ? "Melattur · Teacher Attendance Views Only"
    : "Melattur · Store, Student & Attendance ERP";

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const payload = { username, password };
      if (isTeacherLogin) payload.portal = "TEACHER";
      if (isOfficialLogin) payload.portal = "OFFICIAL";
      const data = await apiRequest("/auth/login/", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setStoredToken(data.token);
      onLoginSuccess(data.user);
    } catch (err) {
      setError(err.message || "Sign in failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-[#0a235a] via-[#0c1a3d] to-[#081229] flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-white rounded-2xl shadow-2xl border border-slate-200/80 p-7">
        <div className="flex items-center gap-3 mb-6">
          <img
            src="/icons/icon-192.png"
            alt="Irshad English School Logo"
            className="w-12 h-12 rounded-xl object-contain bg-white border border-slate-200 p-0.5 shadow-2xs shrink-0"
          />
          <div>
            <h1 className="text-lg font-bold text-slate-900 leading-tight">{title}</h1>
            <p className="text-xs text-slate-500 mt-0.5">{subtitle}</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {error && (
            <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm font-medium">
              {error}
            </div>
          )}

          <div>
            <label className="block text-sm font-semibold text-slate-700 mb-1">
              {isTeacherLogin ? "Teacher Username" : isOfficialLogin ? "Official Username" : "Username"}
            </label>
            <input
              type="text"
              required
              autoFocus
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder={isTeacherLogin ? "Enter teacher username" : "Enter username"}
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50/70 focus:bg-white text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/30"
            />
          </div>

          <div>
            <label className="block text-sm font-semibold text-slate-700 mb-1">
              {isTeacherLogin ? "Passcode / Password" : "Password"}
            </label>
            <input
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50/70 focus:bg-white text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/30"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full flex items-center justify-center gap-2 py-3 px-4 rounded-xl bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white text-sm font-semibold shadow-sm"
          >
            <Lock className="w-4 h-4" />
            {loading ? "Signing in..." : "Sign In"}
          </button>

          {isTeacherLogin && installPrompt && (
            <button
              type="button"
              onClick={handleInstallApp}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl border border-blue-200 text-blue-800 bg-blue-50 hover:bg-blue-100 text-sm font-semibold"
            >
              <Download className="w-4 h-4" />
              Install Teacher App Shortcut
            </button>
          )}
        </form>

        {!isTeacherLogin && (
          <div className="mt-5 pt-4 border-t border-slate-200 flex flex-wrap items-center justify-center gap-3 text-xs text-slate-600">
            <button
              type="button"
              onClick={() => onSwitchPortal && onSwitchPortal("TEACHER")}
              className="font-semibold text-blue-700 hover:underline"
            >
              Teacher Login (/teacher-login)
            </button>
            {!isOfficialLogin && (
              <button
                type="button"
                onClick={() => onSwitchPortal && onSwitchPortal("OFFICIAL")}
                className="font-semibold text-blue-700 hover:underline"
              >
                Official Login (/official-login)
              </button>
            )}
            {isOfficialLogin && (
              <button
                type="button"
                onClick={() => onSwitchPortal && onSwitchPortal("DEFAULT")}
                className="font-semibold text-slate-700 hover:underline"
              >
                Admin / Store Login
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
