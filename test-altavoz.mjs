// Prueba end-to-end del altavoz:
//   dispositivo "altavoz" simulado (recibe comandos) + frontend que envía
//   {"cmd":"altavoz",...} y verifica broadcast/ack/eventos de conexión.
// Uso: node test-altavoz.mjs  (con el servidor corriendo en ws://localhost:3000)
import WebSocket from "ws";

const URL = process.env.WS_URL || "ws://localhost:3000";

// --- Dispositivo altavoz simulado ---
const altavoz = new WebSocket(URL);
altavoz.on("open", () => altavoz.send("altavoz"));
altavoz.on("message", (d) => {
  const t = d.toString();
  if (t.includes('"cmd"')) console.log("[ALT] recibe comando:", t);
});
altavoz.on("close", () => console.log("[ALT] cerrado"));

// --- Frontend ---
const fe = new WebSocket(URL);
fe.on("open", () => {
  fe.send("frontend");
  setTimeout(() => {
    console.log('→ enviando {"cmd":"altavoz","activo":true,"frecuencia":1000}');
    fe.send(JSON.stringify({ cmd: "altavoz", activo: true, frecuencia: 1000 }));
  }, 500);
});
fe.on("message", (d) => {
  try {
    const m = JSON.parse(d.toString());
    if (m.event === "altavoz") console.log("[FE] broadcast altavoz:", JSON.stringify(m));
    if (m.event === "sent_cmd" && m.data === "altavoz")
      console.log("[FE] ack sent_cmd:", JSON.stringify(m));
    if (m.event === "registered")
      console.log(
        `[FE] registered: altavozOnline=${m.altavozOnline} altavoz=${JSON.stringify(m.altavoz)}`,
      );
    if (m.event === "server_info")
      console.log(
        `[FE] server_info: altavozOnline=${m.altavozOnline} altavoz=${JSON.stringify(m.altavoz)}`,
      );
    if (m.event === "altavoz_connected") console.log("[FE] evento altavoz_connected");
    if (m.event === "altavoz_disconnected") console.log("[FE] evento altavoz_disconnected");
    if (m.event === "altavoz_msg") console.log(`[FE] altavoz_msg: ${m.data}`);
  } catch {
    /* binario */
  }
});

// A los 1.5s cerrar el dispositivo para verificar altavoz_disconnected y Online=false
setTimeout(() => altavoz.close(), 1500);

setTimeout(() => {
  console.log("\n--- Fin de la prueba ---");
  process.exit(0);
}, 3000);
