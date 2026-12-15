import { createClient } from "@supabase/supabase-js";

const SUPABASE_URL = (import.meta.env.VITE_SUPABASE_URL || "").trim();
const SUPABASE_PUBLIC_KEY = (
  import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY ||
  import.meta.env.VITE_SUPABASE_ANON_KEY ||
  ""
).trim();

let clientInstance = null;
let activeChannel = null;
let refCount = 0;
const listeners = new Set();

export function isRealtimeConfigured() {
  return Boolean(SUPABASE_URL && SUPABASE_PUBLIC_KEY);
}

export function getSupabaseClient() {
  if (!isRealtimeConfigured()) return null;
  if (!clientInstance) {
    clientInstance = createClient(SUPABASE_URL, SUPABASE_PUBLIC_KEY, {
      auth: {
        persistSession: false,
        autoRefreshToken: false,
      },
      realtime: {
        params: {
          eventsPerSecond: 4,
        },
      },
    });
  }
  return clientInstance;
}

/**
 * Subscribe to deduplicated Supabase Realtime operational signals.
 * Automatically notifies subscribers on reconnect/changes without opening duplicate sockets.
 */
export function subscribeAttendanceRealtime(onEvent, onStatus) {
  if (onEvent) listeners.add(onEvent);
  refCount += 1;

  const client = getSupabaseClient();
  if (!client) {
    if (onStatus) onStatus("UNCONFIGURED");
    return () => {
      if (onEvent) listeners.delete(onEvent);
      refCount = Math.max(0, refCount - 1);
    };
  }

  if (!activeChannel) {
    activeChannel = client
      .channel("ies-live-attendance-feed")
      .on(
        "postgres_changes",
        { event: "*", schema: "public", table: "attendance_serviceheartbeat" },
        (payload) => {
          listeners.forEach((fn) => fn({ table: "serviceheartbeat", payload }));
        }
      )
      .on(
        "postgres_changes",
        { event: "*", schema: "public", table: "attendance_devicehealth" },
        (payload) => {
          listeners.forEach((fn) => fn({ table: "devicehealth", payload }));
        }
      )
      .subscribe((status) => {
        if (onStatus) onStatus(status);
      });
  } else if (onStatus) {
    onStatus("SUBSCRIBED");
  }

  return () => {
    if (onEvent) listeners.delete(onEvent);
    refCount = Math.max(0, refCount - 1);
    if (refCount === 0 && activeChannel && clientInstance) {
      clientInstance.removeChannel(activeChannel);
      activeChannel = null;
    }
  };
}
