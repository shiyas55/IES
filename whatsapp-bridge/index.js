import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import express from "express";
import pino from "pino";
import QRCode from "qrcode";
import {
  makeWASocket,
  Browsers,
  DisconnectReason,
  fetchLatestBaileysVersion,
  fetchLatestWaWebVersion,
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
      const latestWeb = await fetchLatestWaWebVersion({});
      version = latestWeb?.version;
    } catch {
      try {
        const latest = await fetchLatestBaileysVersion();
        version = latest.version;
      } catch {
        version = undefined;
      }
    }

    const client = makeWASocket({
      version,
      auth: authState,
      logger,
      printQRInTerminal: false,
      browser: Browsers.macOS("Desktop"),
      connectTimeoutMs: 60000,
      defaultQueryTimeoutMs: 60000,
      keepAliveIntervalMs: 25000,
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

        const isQrExpired = /qr refs attempts ended/i.test(errMsg);
        if (isQrExpired) {
          sock = null;
          touchState({
            status: "DISCONNECTED",
            connected: false,
            qrRaw: "",
            qrDataUrl: "",
            lastError: "QR code expired. Click 'Connect / Show QR' to generate a new QR.",
          });
          return;
        }

        const isRestartRequired = statusCode === DisconnectReason.restartRequired || statusCode === 515;
        touchState({
          status: isRestartRequired ? "CONNECTING" : "DISCONNECTED",
          connected: false,
          lastError: isRestartRequired ? "" : errMsg,
        });

        if (!manualDisconnect) {
          const delayMs = statusCode === DisconnectReason.restartRequired || statusCode === 515 ? 800 : 3500;
          reconnectTimer = setTimeout(() => {
            startSocket({ forceFresh: false }).catch((e) => {
              touchState({ lastError: String(e?.message || e) });
            });
          }, delayMs);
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

app.get("/", async (_req, res) => {
  if (!state.connected && state.status === "DISCONNECTED") {
    startSocket({ forceFresh: false }).catch(() => {});
  }
  res.type("html").send(`<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>IES WhatsApp QR Bridge</title>
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <style>
    body{font-family:system-ui,-apple-system,sans-serif;background:#f8fafc;color:#0f172a;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;padding:16px}
    .card{background:#fff;border:1px solid #e2e8f0;border-radius:16px;padding:24px;max-width:420px;width:100%;text-align:center;box-shadow:0 4px 20px rgba(15,23,42,.06)}
    img{width:260px;height:260px;border:1px solid #cbd5e1;border-radius:12px;padding:8px;margin:16px auto;display:block;background:#fff}
    .badge{display:inline-block;padding:4px 12px;border-radius:999px;font-size:12px;font-weight:700;background:#f1f5f9}
    .ok{background:#ecfdf5;color:#047857}
    .qr{background:#fffbeb;color:#b45309}
    button{margin-top:12px;padding:8px 16px;border-radius:8px;border:0;background:#059669;color:#fff;font-weight:600;cursor:pointer}
  </style>
</head>
<body>
  <div class="card">
    <h2 style="margin:0 0 6px">IES WhatsApp QR Bridge</h2>
    <div id="status" class="badge">Connecting...</div>
    <div id="qrBox" style="margin-top:12px;font-size:13px;color:#475569">Starting WhatsApp session...</div>
    <button onclick="fetch('/connect',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}).then(poll)">Generate / Refresh QR</button>
  </div>
  <script>
    async function poll(){
      try{
        const s = await fetch('/status').then(r=>r.json());
        const st = document.getElementById('status');
        const box = document.getElementById('qrBox');
        st.textContent = s.connected ? ('CONNECTED (+' + s.phone + ')') : s.status;
        st.className = 'badge ' + (s.connected ? 'ok' : s.status === 'QR_READY' ? 'qr' : '');
        if(s.connected){
          box.innerHTML = '<p style="color:#047857;font-weight:600">WhatsApp is paired and ready! You can return to the Attendance Portal.</p>';
        } else if(s.qrDataUrl){
          box.innerHTML = '<img src="' + s.qrDataUrl + '" alt="WhatsApp QR"/><p>Open WhatsApp &rarr; Linked Devices &rarr; Link a Device &amp; scan.</p>';
        } else if(s.lastError){
          box.textContent = s.lastError;
        } else {
          box.textContent = 'Waiting for QR code...';
        }
      }catch(e){}
    }
    poll();
    setInterval(poll, 2500);
  </script>
</body>
</html>`);
});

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

app.post("/check-numbers", async (req, res) => {
  if (!sock || !state.connected) {
    return res.status(503).json({
      ok: false,
      error: "WhatsApp QR Bridge is not connected.",
    });
  }
  const rawPhones = Array.isArray(req.body?.phones) ? req.body.phones : [];
  const phones = [...new Set(rawPhones.map(normalizePhoneDigits).filter(Boolean))];
  const results = {};
  try {
    for (let i = 0; i < phones.length; i += 50) {
      const chunk = phones.slice(i, i + 50);
      const checked = await sock.onWhatsApp(...chunk);
      const foundSet = new Set();
      if (Array.isArray(checked)) {
        for (const item of checked) {
          const jidDigits = String(item?.jid || "").split("@")[0].replace(/\D/g, "");
          if (item?.exists !== false && jidDigits) {
            foundSet.add(jidDigits);
          }
        }
      }
      for (const p of chunk) {
        results[p] = foundSet.has(p);
      }
    }
    return res.json({ ok: true, count: phones.length, results });
  } catch (err) {
    return res.status(500).json({ ok: false, error: String(err?.message || err) });
  }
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
    if (digits !== state.phone) {
      try {
        const check = await sock.onWhatsApp(digits);
        if (Array.isArray(check) && check[0]) {
          if (check[0].exists === false) {
            return res.status(404).json({ ok: false, error: `Number +${digits} is not on WhatsApp.` });
          }
          if (check[0].jid) {
            jid = check[0].jid;
          }
        }
      } catch (lookupErr) {
        console.warn("onWhatsApp lookup skipped:", lookupErr?.message || lookupErr);
      }
    }

    let sent = null;
    if (documentBase64) {
      const buf = Buffer.from(documentBase64, "base64");
      if (mimetype.toLowerCase().startsWith("image/")) {
        sent = await sock.sendMessage(jid, {
          image: buf,
          mimetype,
          caption,
        });
      } else {
        sent = await sock.sendMessage(jid, {
          document: buf,
          fileName,
          mimetype,
          caption,
        });
      }
    } else {
      sent = await sock.sendMessage(jid, { text });
    }

    return res.json({
      ok: true,
      messageId: sent?.key?.id || "",
      to: digits,
    });
  } catch (err) {
    console.error("WhatsApp send error:", err);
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
