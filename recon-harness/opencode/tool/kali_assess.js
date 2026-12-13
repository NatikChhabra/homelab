// Staged read-only assessment of the session's locked target (scan, full port sweep, per-service enumeration,
// exposed-credential hunt, banner lookup, verification, report). The model never chooses commands here.
import { tool } from "@opencode-ai/plugin"
import { execFile } from "node:child_process"
import { H, guard, lock } from "../kali-lib.js"
export default tool({
  description: "Run the full read-only assessment on the session's locked target and return the report text. Use this first for any 'assess/enumerate this host' request. Takes several minutes.",
  args: { target: tool.schema.string().describe("The session's locked target: a private-network host, or a public one the user added to their owned list") },
  async execute(a, ctx) {
    const g = guard(ctx, a.target)
    if (g) return g
    return new Promise((res) => execFile("uv", ["run", "--no-project", "python", H, "assess", a.target],
      { timeout: 3600000, maxBuffer: 16e6, windowsHide: true }, (e, out, err) => {
        const o = (out || "") + (err ? "\n" + err : "") || String(e)
        lock(ctx, a.target, o)
        res(o)
      }))
  },
})
