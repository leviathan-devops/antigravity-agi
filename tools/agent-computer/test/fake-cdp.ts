// fake-cdp.ts - a stand-in DevTools target for test/core-attacks.sh. Usage: bun fake-cdp.ts <port> <mode>
//   mode=protocol-error  every Page.captureScreenshot is answered {id, error:{code,message}}
//   mode=close           the socket is closed as soon as Runtime.enable has been answered
//   mode=hang-handshake  /json/list works, the websocket upgrade never completes
//   mode=ok              a 1x1 PNG for captureScreenshot, {} for everything else
const port = Number(process.argv[2]);
const mode = process.argv[3] ?? "ok";
const PNG_1X1 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==";

interface Frame { id: number; method: string }
Bun.serve({
  port,
  hostname: "127.0.0.1",
  fetch(req, server) {
    const url = new URL(req.url);
    if (url.pathname === "/json/list") {
      return Response.json([{ type: "page", url: "about:blank", webSocketDebuggerUrl: `ws://127.0.0.1:${port}/ws` }]);
    }
    // mode=hang-handshake: the TCP connection is accepted and the upgrade is never answered
    if (url.pathname === "/ws" && mode === "hang-handshake") return new Promise<Response>(() => { /* never settles */ });
    if (url.pathname === "/ws" && server.upgrade(req)) return undefined;
    return new Response("not found", { status: 404 });
  },
  websocket: {
    message(ws, raw) {
      const f = JSON.parse(String(raw)) as Frame;
      if (mode === "protocol-error" && f.method === "Page.captureScreenshot") {
        ws.send(JSON.stringify({ id: f.id, error: { code: -32000, message: "Unable to capture screenshot" } }));
        return;
      }
      const result = f.method === "Page.captureScreenshot" ? { data: PNG_1X1 } : {};
      ws.send(JSON.stringify({ id: f.id, result }));
      // closed at once, while the client still has Page.enable (and later calls) in flight: a deferred close let them all be answered first
      if (mode === "close" && f.method === "Runtime.enable") ws.close();
    },
  },
});
