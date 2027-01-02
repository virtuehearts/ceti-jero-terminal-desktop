// WhatsApp linked-device bridge (0.5.1) — Baileys, Jero's pick:
// QR scan, his number. Baileys over whatsapp-web.js because it speaks
// the multi-device protocol over a plain WebSocket: no headless
// Chrome to download, feed RAM, or keep patched on the laptop.
//
// Protocol with the Python supervisor (node/wa_bridge.py): JSON lines.
//   stdout events: {type:"qr",data} {type:"connection",state,me}
//                  {type:"message",id,from,remoteJid,fromMe,text,
//                   hasImage,timestamp} {type:"sent",id,to}
//                  {type:"error",message} {type:"logged_out"}
//   stdin commands: {cmd:"send",to,text}
//                   {cmd:"sendImage",to,path,caption}
//                   {cmd:"logout"} {cmd:"shutdown"}
// Session auth state lives ONLY in the session dir passed as argv[2]
// (runtime/whatsapp-session, gitignored). Never logged, never sent
// anywhere except WhatsApp itself.
import makeWASocket, {
  DisconnectReason,
  fetchLatestBaileysVersion,
  useMultiFileAuthState,
} from "@whiskeysockets/baileys";
import { readFileSync } from "node:fs";
import readline from "node:readline";

const sessionDir = process.argv[2];
if (!sessionDir) {
  console.error("usage: node bridge.mjs <session-dir>");
  process.exit(2);
}

const emit = (obj) => process.stdout.write(JSON.stringify(obj) + "\n");
let sock = null;
let shuttingDown = false;
let reconnects = 0;

function textOf(message) {
  if (!message) return "";
  return (
    message.conversation ||
    message.extendedTextMessage?.text ||
    message.imageMessage?.caption ||
    message.videoMessage?.caption ||
    ""
  );
}

async function connect() {
  const { state, saveCreds } = await useMultiFileAuthState(sessionDir);
  const { version } = await fetchLatestBaileysVersion();
  sock = makeWASocket({
    version,
    auth: state,
    printQRInTerminal: false,
    markOnlineOnConnect: false,
    browser: ["CETI Jero Terminal", "Desktop", "0.5.1"],
  });
  sock.ev.on("creds.update", saveCreds);
  sock.ev.on("connection.update", (update) => {
    const { connection, lastDisconnect, qr } = update;
    if (qr) emit({ type: "qr", data: qr });
    if (connection === "open") {
      reconnects = 0;
      emit({
        type: "connection",
        state: "open",
        me: sock.user?.id || "",
        name: sock.user?.name || "",
      });
    } else if (connection === "close") {
      const code = lastDisconnect?.error?.output?.statusCode;
      emit({ type: "connection", state: "close", code: code || 0 });
      if (code === DisconnectReason.loggedOut) {
        emit({ type: "logged_out" });
        return; // session dead; supervisor surfaces re-pair
      }
      if (!shuttingDown) {
        reconnects += 1;
        const delay = Math.min(60000, 2000 * 2 ** Math.min(reconnects, 5));
        setTimeout(() => connect().catch(report), delay);
      }
    } else if (connection === "connecting") {
      emit({ type: "connection", state: "connecting" });
    }
  });
  sock.ev.on("messages.upsert", ({ messages, type }) => {
    if (type !== "notify") return;
    for (const msg of messages) {
      if (!msg.message || msg.key.remoteJid === "status@broadcast") continue;
      emit({
        type: "message",
        id: msg.key.id || "",
        from: msg.key.participant || msg.key.remoteJid || "",
        remoteJid: msg.key.remoteJid || "",
        fromMe: Boolean(msg.key.fromMe),
        text: textOf(msg.message),
        hasImage: Boolean(msg.message.imageMessage),
        timestamp: Number(msg.messageTimestamp || 0),
      });
    }
  });
}

function report(err) {
  emit({ type: "error", message: String(err?.message || err) });
}

const rl = readline.createInterface({ input: process.stdin });
rl.on("line", async (line) => {
  let cmd;
  try {
    cmd = JSON.parse(line);
  } catch {
    return;
  }
  try {
    if (cmd.cmd === "send" && sock) {
      const sent = await sock.sendMessage(cmd.to, { text: cmd.text });
      emit({ type: "sent", ref: cmd.ref, id: sent?.key?.id || "", to: cmd.to });
    } else if (cmd.cmd === "sendImage" && sock) {
      const sent = await sock.sendMessage(cmd.to, {
        image: readFileSync(cmd.path),
        caption: cmd.caption || "",
      });
      emit({ type: "sent", ref: cmd.ref, id: sent?.key?.id || "", to: cmd.to });
    } else if (cmd.cmd === "logout" && sock) {
      await sock.logout().catch(() => {});
      emit({ type: "logged_out" });
    } else if (cmd.cmd === "shutdown") {
      shuttingDown = true;
      try {
        sock?.end(undefined);
      } catch {}
      process.exit(0);
    }
  } catch (err) {
    report(err);
  }
});

connect().catch(report);
