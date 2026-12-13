// Intrusive tools (hydra). OpenCode permission "ask" makes the human approve each call.
import { tool } from "@opencode-ai/plugin"
import { run, args } from "../kali-lib.js"
export default tool({
  description: "Run an intrusive tool (hydra) against an in-scope lab target. The human is asked to approve before it runs.",
  args,
  async execute(a) { return run(a.target, { tool: a.tool, args: a.args }, true) },
})
