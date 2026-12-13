import { tool } from "@opencode-ai/plugin"
import { execFile } from "node:child_process"
const H = process.env.KALI_HARNESS || "harness.py"   // path to harness.py
export const run = (target, call, confirm) => new Promise((res) => {
  const a = ["run", "--no-project", "python", H, "call", target, JSON.stringify(call)]
  if (confirm) a.push("--confirm")
  execFile("uv", a, { timeout: 1000000, maxBuffer: 8e6, windowsHide: true }, (e, out, err) => res(out || String(err || e)))
})
export const args = {
  target: tool.schema.string().describe("Lab target IP/host (in scope only: your configured lab ranges, localhost)"),
  tool: tool.schema.string().describe("nmap, ffuf, gobuster, nikto, enum4linux-ng, smbclient, curl, john, hashcat (hydra only via kali_intrusive)"),
  args: tool.schema.array(tool.schema.string()).describe("argv list, no shell syntax"),
}
