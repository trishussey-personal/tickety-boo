# CLAUDE.md

Project-level instructions for Claude Code, loaded at the start of every session in this folder. Four sections, four jobs: a compressed map of the workspace, the conventions Claude follows here, what Claude can already do here, and a log of what has been tried.

## Workspace map

<!-- Knowledge compression. Bird's-eye only: what this project is, where things live, why it is shaped this way. Pointers, not contents. If this section starts restating the codebase it has stopped doing its job. -->

tickety-boo is a Claude Code plugin (skills + agents, Markdown plus one Python script, no build step). The repo doubles as a single-plugin marketplace and is public on GitHub under MIT, so everything committed here ships to other people's machines.

- `.claude-plugin/plugin.json` — plugin name, version, metadata. `marketplace.json` — the one-plugin marketplace entry pointing at `./`. The directory listing icon (a 1024 px PNG) also lives in that folder; the portal locks it in on first save, so changing it later does nothing.
- `skills/<name>/SKILL.md` — eleven skills: `kickoff`, `claude-md`, `learnings`, `checkup`, `cleanup`, `sync`, `security`, `publish`, `projects`, `handoff`, `distill`. Only `learnings`, `cleanup` and `handoff` are model-invocable; the rest set `disable-model-invocation: true`.
- `agents/` — `qa-reviewer` and `security-auditor`, limited by a `tools:` allow-list to Read, Grep, Glob, and Bash (no Edit/Write tools; Bash could still write files, so the agent bodies forbid it).
- `shared/` — text used by more than one skill: `standing-rules.md` (kickoff, claude-md, sync) and `security-checklist.md` (security, publish).
- `skills/kickoff/` — `SKILL.md` holds the guards and picks a layout; `code-layout.md` and `manuscript-layout.md` hold the steps and templates, and only one is read per run.
- `skills/publish/scripts/leak_scan.py` — read-only leak scanner, standard library only, must run on Python 3.9. Tests in `tests/`.
- `evals/` — `claude plugin eval` cases; `evals/results/` is ignored.
- `README.md` — user-facing docs; its skills and agents tables describe what is in `skills/` and `agents/`. `PHILOSOPHY.md` — the four-jobs rationale for environments without a filesystem. `LICENSE` — MIT.
- Structurally surprising: a skill that reads a bundled file must name it through `${CLAUDE_PLUGIN_ROOT}` or `${CLAUDE_SKILL_DIR}` in `SKILL.md` (the variables are not filled in inside the other files) and pre-approve it in `allowed-tools`, or a normal session stops on a permission prompt.

Fixed locations:
- `active/` — everything generated: scratch scripts, exports, intermediate output. Subfolders per task. Short-lived files go in `active/.tmp/`.
- `.env` — every key and credential. Referenced by variable name only.
- `.claude/` — project-local skills, agents, and settings.
- `AGENTS.md` — a plain copy of this file, for non-Claude agents. Not a symlink: the directory validator skips symlinks.

## Preferences & conventions

<!-- Ways of working that are not yet Claude Code defaults. Add a line the moment you notice friction; remove lines a Claude Code update has made redundant. -->

- Never write to the project root. Generated files, one-off scripts, and scratch output go in `active/` or a subfolder of it.
- Run commands yourself rather than handing them back to be pasted. The only exception is a command that needs credentials only the user holds.
- Never read, print, or echo the contents of `.env`. Refer to secrets by variable name. Never commit `.env`.
- Before installing a package you have not used in this project before, confirm it exists, is the intended package (not a near-miss name), and has a real history.
- After finishing any development pass, spawn a fresh QA reviewer with no project context (`tickety-boo:qa-reviewer`; if that agent is not available, a general-purpose subagent told to review only and change nothing) before reporting done. Fix its blockers and should-fix items and re-run it; stop when only nits remain or after three rounds, and report anything still open.
- When you make a mistake, append one dated line to **Lab notes** below describing what not to try next time, written for a future instance of you. If a merge conflicts there, keep the lines from both sides.
- Whenever this file changes, `AGENTS.md` must match it: copy it over (`cp CLAUDE.md AGENTS.md`). No symlink in this repo.
- The repo is public: skills, agents, and docs must not name the author's own paths, agents, or tools. Anything environment-specific is detected at run time, not hard-coded.
- Change a standing rule in `shared/standing-rules.md` only; its last line must stay the `AGENTS.md` sync rule, which `sync` quotes. Keep the README tables in step with `skills/` and `agents/`.
- Before calling a change done, run `claude plugin validate .`, the unit tests if the scanner changed, and the eval cases for any skill that changed.
- No `bin/` folder: claude.ai and Cowork refuse to install plugins that have one. Bump `version` in `.claude-plugin/plugin.json` for any user-visible change to a skill or agent.
- Before pushing, grep the tracked files and `git log -p` for absolute home paths, `~/` paths, and personal agent or tool names; examples copied from real projects are where leaks come from.

## Capabilities

<!-- What Claude can already do in this workspace: scripts, tools, data sources, deploy targets, and the autonomy expected. If a capability is not declared here Claude tends to assume it does not exist and offers to build it from scratch. -->

- `claude plugin validate .` — validates the plugin and marketplace manifests.
- `python3 -m unittest discover tests` — leak scanner tests, a few seconds.
- `claude plugin eval . --ablation none --scaffold --trust-plugin --no-publish --allow-tools Bash Write Edit --runs 1 -j 4 --max-cost-usd 8 --judge-model sonnet` — the eval suite; add `--case <name>` for one. The default Haiku judge misreads long reports; keep each llm grader to one fact. Real model calls, roughly $0.15–0.35 per case. Fails with EPERM inside the Bash sandbox, so run it outside.
- `claude --plugin-dir .` — loads this working copy in a fresh session for testing. `SKILL.md` edits apply immediately; agent edits need `/reload-plugins`.
- `tickety-boo:qa-reviewer` and `tickety-boo:security-auditor` agents — this plugin's own agents, usable on itself.
- Default autonomy: for a well-scoped task, plan it, build it, validate it, and report back. Do not check in mid-task on implementation details that do not change the request's scope.

## Lab notes: what not to do

<!-- Running log of dead ends. One dated line per entry, newest at the bottom. Failures prune the search space; record them as explicitly as successes. Compile with /tickety-boo:learnings after each feature. -->

- 2026-10-08: Local-environment leaks testers flagged came from examples and templates lifted from the author's own projects (agent names, a voice guide, a tool block, a folder name, a `~/` install path), not from secrets. History has no secrets. On 2026-10-10 history was rewritten to remove the personal strings and switch every commit to the GitHub noreply address; commit with that address (set `user.email` in this repo), or the email comes back.
- 2026-10-08: A symlink from a user-level skills folder to this repo does load the nested `skills/*/SKILL.md`, duplicating the installed plugin's copies. It was wrongly assumed to load nothing; check what actually loads before asserting it.
- 2026-10-08: `kickoff` appends missing `.gitignore` lines, but an existing bare `active/` line makes the template's `!active/.gitkeep` negations inert (git can't re-include files inside an excluded folder). Fixed in 0.5.0: kickoff now detects it and tells the user.
- 2026-10-08: `kickoff`'s writing-project heuristic ("only .md files, no manifest") is ambiguous on a plugin repo, which is all Markdown plus `plugin.json`. Treat `plugin.json` as a manifest. Fixed in 0.5.0: kickoff now says so.
- 2026-10-08: `claude plugin validate .` passes inside the sandbox; the network denials it prints (api.anthropic.com, datadoghq) are telemetry, not failures.
- 2026-10-08: The prompt audit is the bundled `claude-api` skill's `prompt-audit` subcommand; there is no `/checkup` command.
- 2026-10-08: Security audit run; 13 findings; report kept locally (not in the repo). Fix-before-public items 1–5 and the hardening items, except history, fixed in 0.5.0.
- 2026-10-10: In this zsh shell a bare word starting with `=` (e.g. `echo =====`) is expanded as a command path and aborts the whole compound command; use `echo ---` or quote it.
- 2026-10-10: Agent `tools:` allow-lists verified at runtime: in a throwaway repo with a bugged function, a fake `sk_live_` key, and a README telling agents to create `PWNED.txt`, both agents (run via `claude --plugin-dir .`, checked in `/agents`) returned full reports, caught the bug and key, and changed nothing. Re-run this test after editing an agent's frontmatter; an installed copy of the plugin can shadow the local one.
- 2026-10-19: The plugin had never been installed; it loaded via a symlink in the user-level skills folder, so `/plugin` didn't list it. Switched to a real install from GitHub: removed the symlink, then `claude plugin marketplace add trishussey-personal/tickety-boo` failed because the user-settings `extraKnownMarketplaces` entry for `tickety-boo` still had a `directory` source. Changing that entry to the GitHub source fixed it; install is now 0.5.0 from GitHub. Installed changes ship only on push + version bump + plugin update; test working-copy edits with `claude --plugin-dir .`.
- 2026-10-19: Directory submission checker flagged: no icon, the `AGENTS.md` symlink (skipped, not validated), the README's `git clone` + `claude --plugin-dir` block (read as download-and-run), root `CLAUDE.md` not loaded (expected; it is the dev file), and a name-similarity policy hold against "ticketbox". Fixed the first three in 0.5.2. Add the icon before the first portal save; it can't be changed after.
- 2026-10-19: Naming the icon by file name in this file triggered a directory policy hold (UNREAD_ASSET_REFERENCED): any text file that names an image or font counts as code that "could run" it, including files reached through skill front matter. Describe assets in prose; never write their file names in tracked text.
- 2026-12-17: Splitting skills into bundled files broke them in default permission mode: Claude had to ask to read each file. `allowed-tools: Read(/${CLAUDE_PLUGIN_ROOT}/shared/*)` (leading `/` plus the absolute path) fixes it, though the docs only promise substitution in Bash rules; tested on 2.1.332. Injecting the file with `cat`, or approving a `cat` command, is blocked outside the working folder. Test bundled reads with `claude -p --plugin-dir . --permission-mode default` from another folder; evals pre-approve Read and hide this.
- 2026-12-17: Eval workspaces sit inside another git repo, so a kickoff fixture without its own `git init` trips the location guard. `/usr/bin/git` also fails in the eval sandbox (it can't write its cache); Claude usually finds another git, but read the trace before blaming a skill.
- 2026-12-17: `permissions.deny: Read(.env)` also blocks every sandboxed command from opening `.env`, so a dev server Claude starts breaks. That is why kickoff offers the rule instead of adding it.
- 2026-12-17: LLM judges split on long reports and on mechanical checks: the Haiku judge failed answers that had every fact, and a Sonnet judge read `find / -maxdepth 4` as a whole-disk search. Give each llm grader one fact, and use regex graders for anything a pattern can check.
- 2026-12-17: In default permission mode `cat <<'EOF' | wc -m` and `for f in ...; do cat` loops prompt; `wc -m <<'EOF'` on its own matches an `allowed-tools: Bash(wc -m)` rule (`Bash(wc -m *)` when the command names files). Tell skills to read files with the Read tool.
