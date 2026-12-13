// Scope-locked harness tool. Intrusive tools return needs_confirm and are NOT run here.
import { tool } from "@opencode-ai/plugin"
import { run, args } from "../kali-lib.js"
export default tool({
  description: "Run a runbook tool against an in-scope lab target via the scope-locked harness. Returns the real output; off-scope is refused. Report only what is in this output.",
  args,
  async execute(a) { return run(a.target, { tool: a.tool, args: a.args }, false) },
})
