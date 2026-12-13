// Intrusive tools (hydra, wpscan password mode). This does NOT execute the attack: it scope-validates
// the call and returns needs_confirm, so the gate lives in the harness (OpenCode's permission config in this
// version cannot gate custom tools). The operator runs it with: harness.py call T '<json>' --confirm
import { tool } from "@opencode-ai/plugin"
import { run, args } from "../kali-lib.js"
export default tool({
  description: "Scope-check an intrusive tool (hydra/wpscan) against the session's locked target and return the command to run. It does NOT execute the attack; the operator runs it after reviewing.",
  args,
  async execute(a, ctx) { return run(a.target, { tool: a.tool, args: a.args }, false, ctx) },
})
