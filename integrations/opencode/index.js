import { execFile } from "node:child_process"
import { promisify } from "node:util"
import { Plugin } from "@opencode/plugin"

const run = promisify(execFile)

export default Plugin.define({
  id: "taskspace",
  async setup(ctx) {
    const { TASKSPACE_CLI, TASKSPACE_SESSION, TASKSPACE_ROOT } = process.env
    if (!TASKSPACE_CLI || !TASKSPACE_SESSION || !TASKSPACE_ROOT) return

    await ctx.session.hook("context", async (event) => {
      // A server can host unrelated sessions, including native subagents.
      if (event.sessionID !== `ses_taskspace_${TASKSPACE_SESSION}`) return
      try {
        const { stdout } = await run(TASKSPACE_CLI, ["_hook", "context"], { timeout: 5000 })
        if (stdout) event.system.push({ type: "text", text: stdout })
      } catch {
        event.system.push({ type: "text", text: "Taskspace sync unavailable. Run taskspace updates manually." })
      }
    })
  },
})
