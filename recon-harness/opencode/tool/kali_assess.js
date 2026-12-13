// Staged read-only assessment of one lab target (scan, full port sweep, per-service enumeration, banner lookup,
// verification, report). Target is locked; the model never chooses commands. Takes several minutes.
import { tool } from "@opencode-ai/plugin"
import { execFile } from "node:child_process"
export default tool({
  description: "Run the full read-only assessment on one in-scope lab target and return the report path plus the report text. Use this first for any 'assess/enumerate this host' request.",
  args: { target: tool.schema.string().describe("Lab target IP (your configured lab ranges, localhost)") },
  async execute(a) {
    return new Promise((res) => execFile("uv", ["run", "--no-project", "python", (process.env.KALI_HARNESS || "harness.py"), "assess", a.target],
      { timeout: 3600000, maxBuffer: 16e6, windowsHide: true }, (e, out, err) => res((out || "") + (err ? "\n" + err : "") || String(e))))
  },
})
