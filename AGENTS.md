# Branch workflow

- Start implementation on a named task branch. Reuse the branch for the same task. For a new task, create a `codex/<task>` branch from its verified baseline and use a linked worktree when the primary checkout contains other work.
- Record the starting commit and inspect existing changes before editing. Keep each local checkpoint scoped to its task and preserve other worktrees and earlier evidence.
- At handoff, record the branch, commit, tests and evidence locations. Identify any remaining uncommitted changes or generated outputs that are stored outside Git.
- When the user authorizes GitHub publication, push the task branch to its approved remote with upstream tracking and verify that GitHub has the intended commit. Review the branch history and repository visibility before publishing an older checkpoint.
