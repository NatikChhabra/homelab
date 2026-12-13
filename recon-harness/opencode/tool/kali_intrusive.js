// Intrusive tools (hydra, wpscan password mode). This does NOT execute the attack: it scope-validates
// the call and returns needs_confirm, so the gate lives in the harness (not in OpenCode config). The
// model shows the exact validated command; the operator runs it with `harness.py call T '<json>' --confirm`.
import { tool } from "@opencode-ai/plugin"
import { run, args } from "../kali-lib.js"
export default tool({
  description: "Scope-check an intrusive tool (hydra/wpscan) against an in-scope lab target and return the command to run. It does NOT execute the attack; the operator runs it after reviewing.",
  args,
  async execute(a) { return run(a.target, { tool: a.tool, args: a.args }, false) },  // false: harness returns needs_confirm; the operator runs the real attack himself
})
