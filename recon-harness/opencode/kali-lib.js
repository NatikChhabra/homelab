import { tool } from "@opencode-ai/plugin"
import { execFile } from "node:child_process"
import { readFileSync, writeFileSync } from "node:fs"
import { dirname, join } from "node:path"
export const H = process.env.KALI_HARNESS || "harness.py"   // path to harness.py

// Code-level session lock. The first target a session actually works on becomes the ONLY target that
// session may touch. The agent prompt asks for this too; this makes it hold even if the model drifts.
// A refused target (out of scope) never becomes the lock. A new session (new sessionID) starts unlocked.
// Kept on disk so the lock survives an OpenCode restart or `opencode run --continue` on the same session.
const LOCKFILE = process.env.KALI_LOCKS || join(dirname(H), "session-locks.json")
const load = () => { try { return new Map(Object.entries(JSON.parse(readFileSync(LOCKFILE, "utf8")))) } catch { return new Map() } }
const LOCKS = { get: (k) => load().get(k), has: (k) => load().has(k),
  set: (k, v) => { const m = load(); m.set(k, v); writeFileSync(LOCKFILE, JSON.stringify(Object.fromEntries(m))) } }
const norm = (t) => String(t || "").trim().toLowerCase()
export function guard(ctx, target) {
  const sid = ctx && ctx.sessionID
  const locked = sid && LOCKS.get(sid)
  if (locked && locked !== norm(target))
    return `refused: this session is locked to ${locked}. ${norm(target)} was NOT touched. ` +
           `Start a new session to work on a different target.`
  return null
}
export function lock(ctx, target, output) {
  const sid = ctx && ctx.sessionID
  if (!sid || LOCKS.has(sid)) return
  if (/"status":\s*"refused"|^refused:/m.test(String(output || ""))) return
  LOCKS.set(sid, norm(target))
}

export const run = (target, call, confirm, ctx) => new Promise((res) => {
  const g = guard(ctx, target)
  if (g) return res(g)
  const a = ["run", "--no-project", "python", H, "call", target, JSON.stringify(call)]
  if (confirm) a.push("--confirm")
  execFile("uv", a, { timeout: 1000000, maxBuffer: 8e6, windowsHide: true }, (e, out, err) => {
    const o = out || String(err || e)
    lock(ctx, target, o)
    res(o)
  })
})

export const args = {
  target: tool.schema.string().describe("The session's locked target. Private networks (LAN, hotspot, Tailscale, localhost) are allowed; a public target only if the user added it to their owned list themselves"),
  tool: tool.schema.string().describe("nmap, ffuf, gobuster, nikto, enum4linux-ng, smbclient, curl, whatweb, ssh-audit, searchsploit, john, hashcat (hydra/wpscan only via kali_intrusive)"),
  args: tool.schema.array(tool.schema.string()).describe("argv list, no shell syntax; write {TARGET} where the host belongs"),
}
