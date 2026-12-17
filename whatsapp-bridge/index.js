import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import express from "express";
import pino from "pino";
import QRCode from "qrcode";
import makeWASocket, {
  Browsers,
  DisconnectReason,
  fetchLatestBaileysVersion,
  useMultiFileAuthState,
} from "@whiskeysockets/baileys";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PORT = Number(process.env.WHATSAPP_BRIDGE_PORT || 8787);
const HOST = process.env.WHATSAPP_BRIDGE_HOST || "127.0.0.1";
const AUTH_DIR = path.join(__dirname, "auth_info");
fs.mkdirSync(AUTH_DIR, { recursive: true });

const logger = pino({ level: process.env.WHATSAPP_BRIDGE_LOG_LEVEL || "warn" });

const state = {
  status: "DISCONNECTED", // DISCONNECTED | CONNECTING | QR_READY | CONNECTED
  connected: false,
  qrRaw: "",
  qrDataUrl: "",
  phone: "",
  name: "",
  lastError: "",
  updatedAt: new Date().toISOString(),
};

let sock = null;
let startingPromise = null;
let reconnectTimer = null;
let manualDisconnect = false;

function touchState(patch) {
  Object.assign(state, patch, { updatedAt: new Date().toISOString() });
}

function normalizePhoneDigits(raw) {
  let digits = String(raw || "").replace(/\D/g, "");
  if (!digits) return "";
  if (digits.startsWith("0") && digits.length === 11) {
    digits = digits.slice(1);
  }
  if (digits.length === 10) {
    digits = `91${digits}`;
  }
  return digits;
}

function clearAuthFiles() {
  try {
    fs.rmSync(AUTH_DIR, { recursive: true, force: true });
    fs.mkdirSync(AUTH_DIR, { recursive: true });
  } catch {
    // ignore
  }
}

async function startSocket({ forceFresh = false } = {}) {
  if (startingPromise) return startingPromise;

  startingPromise = (async () => {
    manualDisconnect = false;
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }

    if (forceFresh) {
      try {
        sock?.end(undefined);
      } catch {
        // ignore
      }
      sock = null;
      clearAuthFiles();
    }

    touchState({ status: "CONNECTING", connected: false, lastError: "" });

    const { state: authState, saveCreds } = await useMultiFileAuthState(AUTH_DIR);
    let version;
    try {
      const latest = await fetchLatestBaileysVersion();
      version = latest.version;
    } catch {
      version = undefined;
    }

    const client = makeWASocket({
      version,
      auth: authState,
      logger,
      printQRInTerminal: false,
      browser: Browsers.ubuntu("Chrome"),
      markOnlineOnConnect: false,
      syncFullHistory: false,
    });

    sock = client;
    client.ev.on("creds.update", saveCreds);

    client.ev.on("connection.update", async (update) => {
      if (sock !== client) return;
      const { connection, lastDisconnect, qr } = update;

      if (qr) {
        try {
          const qrDataUrl = await QRCode.toDataURL(qr, { width: 320, margin: 2 });
          touchState({
            status: "QR_READY",
            connected: false,
            qrRaw: qr,
            qrDataUrl,
            lastError: "",
          });
        } catch (err) {
          touchState({ lastError: `QR render error: ${err?.message || err}` });
        }
      }

      if (connection === "open") {
        const jid = client.user?.id || "";
        const phone = jid.split(":")[0].split("@")[0] || "";
        touchState({
          status: "CONNECTED",
          connected: true,
          qrRaw: "",
          qrDataUrl: "",
          phone,
          name: client.user?.name || "",
          lastError: "",
        });
      }

      if (connection === "close") {
        const statusCode = lastDisconnect?.error?.output?.statusCode;
        const errMsg = lastDisconnect?.error?.message || "";
        const loggedOut = statusCode === DisconnectReason.loggedOut || statusCode === 401;

        if (loggedOut) {
          clearAuthFiles();
          sock = null;
          touchState({
            status: "DISCONNECTED",
            connected: false,
            qrRaw: "",
            qrDataUrl: "",
            phone: "",
            name: "",
            lastError: manualDisconnect ? "" : "WhatsApp logged out. Scan QR again.",
          });
          return;
        }

        touchState({
          status: "DISCONNECTED",
          connected: false,
          lastError: errMsg,
        });

        if (!manualDisconnect) {
          reconnectTimer = setTimeout(() => {
            startSocket({ forceFresh: false }).catch((e) => {
              touchState({ lastError: String(e?.message || e) });
            });
          }, 4000);
        }
      }
    });
  })()
    .catch((err) => {
      touchState({
        status: "DISCONNECTED",
        connected: false,
        lastError: String(err?.message || err),
      });
    })
    .finally(() => {
      startingPromise = null;
    });

  return startingPromise;
}

const app = express();
app.use(express.json({ limit: "25mb" }));

app.get("/health", (_req, res) => {
  res.json({
    ok: true,
    status: state.status,
    connected: state.connected,
    phone: state.phone,
    name: state.name,
    hasQr: Boolean(state.qrDataUrl),
    lastError: state.lastError,
    updatedAt: state.updatedAt,
  });
});

app.get("/status", (_req, res) => {
  res.json({ ok: true, ...state });
});

app.post("/connect", async (req, res) => {
  const forceFresh = Boolean(req.body?.forceFresh);
  if (!state.connected || forceFresh) {
    await startSocket({ forceFresh });
  }
  res.json({ ok: true, ...state });
});

app.post("/disconnect", async (_req, res) => {
  manualDisconnect = true;
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
  try {
    if (sock) {
      await sock.logout().catch(() => {});
      sock.end(undefined);
    }
  } catch {
    // ignore
  }
  sock = null;
  clearAuthFiles();
  touchState({
    status: "DISCONNECTED",
    connected: false,
    qrRaw: "",
    qrDataUrl: "",
    phone: "",
    name: "",
    lastError: "",
  });
  res.json({ ok: true, ...state });
});

app.post("/send", async (req, res) => {
  if (!sock || !state.connected) {
    return res.status(503).json({
      ok: false,
      error: "WhatsApp QR Bridge is not connected. Scan the QR code first.",
    });
  }

  const digits = normalizePhoneDigits(req.body?.to);
  const text = String(req.body?.text || "").trim();
  const documentBase64 = req.body?.documentBase64;
  const fileName = String(req.body?.fileName || "attendance_report.pdf");
  const mimetype = String(req.body?.mimetype || "application/pdf");
  const caption = String(req.body?.caption || text || "");

  if (!digits || (!text && !documentBase64)) {
    return res.status(400).json({ ok: false, error: "Valid recipient phone and message are required." });
  }

  try {
    let jid = `${digits}@s.whatsapp.net`;
    try {
      const check = await sock.onWhatsApp(digits);
      if (Array.isArray(check) && check[0]?.jid) {
        if (!check[0].exists) {
          return res.status(404).json({ ok: false, error: `Number +${digits} is not on WhatsApp.` });
        }
        jid = check[0].jid;
      }
    } catch {
      // Fallback to direct jid
    }

    let sent = null;
    if (documentBase64) {
      const buf = Buffer.from(documentBase64, "base64");
      sent = await sock.sendMessage(jid, {
        document: buf,
        fileName,
        mimetype,
        caption,
      });
    } else {
      sent = await sock.sendMessage(jid, { text });
    }

    return res.json({
      ok: true,
      messageId: sent?.key?.id || "",
      to: digits,
    });
  } catch (err) {
    return res.status(500).json({
      ok: false,
      error: String(err?.message || err),
    });
  }
});

app.listen(PORT, HOST, () => {
  console.log(`IES WhatsApp QR Bridge listening on http://${HOST}:${PORT}`);
  // Auto-start if previously paired credentials exist, or warm up socket cleanly
  const hasCreds = fs.existsSync(path.join(AUTH_DIR, "creds.json"));
  if (hasCreds) {
    startSocket({ forceFresh: false }).catch(() => {});
  }
});
