// One scope-locked recon tool via the harness. Intrusive tools return needs_confirm and are NOT run here.
// The session lock in kali-lib refuses any target other than the session's first (accepted) one.
import { tool } from "@opencode-ai/plugin"
import { run, args } from "../kali-lib.js"
export default tool({
  description: "Run one read-only recon tool against the session's locked target via the scope-locked harness. Returns the real output; off-scope or off-session targets are refused. Report only what is in this output.",
  args,
  async execute(a, ctx) { return run(a.target, { tool: a.tool, args: a.args }, false, ctx) },
})
