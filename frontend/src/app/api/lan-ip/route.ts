import os from "os";
import { NextRequest, NextResponse } from "next/server";

function detectLanIp(): string | null {
  const nets = os.networkInterfaces();
  const candidates: string[] = [];

  for (const name of Object.keys(nets)) {
    for (const net of nets[name] ?? []) {
      const isV4 = net.family === "IPv4" || (net.family as unknown) === 4;
      if (!isV4 || net.internal) continue;
      if (net.address.startsWith("169.254.")) continue;
      if (name === "en0" || name === "en1") {
        candidates.unshift(net.address);
      } else {
        candidates.push(net.address);
      }
    }
  }
  return candidates[0] ?? null;
}

export async function GET(req: NextRequest) {
  const ip = detectLanIp();
  const hostHeader = req.headers.get("host") || "";
  const hostPort = hostHeader.includes(":") ? hostHeader.split(":").pop() : "";
  const port = hostPort || req.nextUrl.port || "3001";
  const origin = ip ? `http://${ip}:${port}` : `http://localhost:${port}`;
  return NextResponse.json(
    { lanIp: ip, port, origin },
    { headers: { "Cache-Control": "no-store" } }
  );
}
