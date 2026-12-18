# tickety-boo

A Claude Code plugin that sets a project up properly and keeps it that way. Distilled from Nick Saraev's *Claude Code Advanced Course* ([video](https://www.youtube.com/watch?v=UPtmKh1vMN8)) — specifically the parts that are repeatable per-project procedures rather than one-off patterns.

The idea: a `CLAUDE.md` is four jobs, not one system prompt — a compressed workspace map, your preferences, a declaration of what Claude can already do here, and a log of what has been tried. Every project gets the same four scaffold items (`.claude/`, `active/`, `.env`, `CLAUDE.md`), nothing gets written to root, and after every feature the learnings get compiled back into the file.

The four jobs are the actual philosophy; `kickoff`, `sync`, and `distill` are just what implementing them looks like when there's a filesystem to write to. For adapting the same discipline to a Cowork session with no connected folder, or a claude.ai Project with no filesystem at all, see [PHILOSOPHY.md](PHILOSOPHY.md).

## Skills

All can be invoked as `/tickety-boo:<name>`. `learnings`, `cleanup` and `handoff` may also be offered by Claude when the conversation matches (a feature wrapping up, a request to tidy, a request to pass the work on); `learnings` and `cleanup` confirm before writing or deleting, and `handoff` writes in the conversation and asks before saving, committing or pushing anything. The rest only run when you type them — they create structure or spend agent time, so they should never fire on a guess.

| Skill | When | What it does |
|---|---|---|
| `kickoff` | New project, or an old one with no `CLAUDE.md` | Scaffolds `active/`, `.env.example`, `.gitignore`, `.claude/`; writes a four-section `CLAUDE.md`; offers a permission rule that blocks Claude from reading `.env`; symlinks `AGENTS.md` (copies it instead in a Claude Code plugin repo, since the plugin directory validator skips symlinks). Additive only. |
| `kickoff --manuscript` | A book, course, or long-form writing project | Scaffolds `chapters/` (settled), `drafts/` (in progress), `research/`, `notes/`, `media/`; writes a writing-shaped `CLAUDE.md` (at `.claude/CLAUDE.md` in Ulysses folders so it stays out of the sidebar); seeds lab notes from existing research. No `.env`, no `AGENTS.md`. |
| `claude-md` | Existing project with a `CLAUDE.md` | Restructures it into the four sections without losing anything. Proposes before writing. `--rewrite` allows compression. |
| `learnings` | After every feature | Compiles dead ends into dated lab notes, answers "how could this have been faster?", saves the answer as a preference. In an unattended session it writes only the lab notes, on a work branch, and lists preferences for you to approve. |
| `checkup` | When `CLAUDE.md` feels long or out of date | Finds paths that no longer exist, commands whose script or target is gone, duplicate or contradicting rules, and lab notes that are fixed or superseded, then proposes cuts with the size before and after. Never runs the commands it checks. Asks before changing anything. |
| `cleanup` | Periodically | Tidies `active/`, checks nothing leaked into root. Asks before deleting. |
| `sync` | When `AGENTS.md` drifts | Keeps `CLAUDE.md` / `AGENTS.md` (/ `GEMINI.md` with `--gemini`) in agreement. Prefers a symlink; uses a plain copy in a Claude Code plugin repo. |
| `security` | Before anything goes public | The 80/20 checklist, then hands off to the `security-auditor` agent. `--quick` for checklist only. |
| `publish` | Before a repo goes public, or before a release | Scans the tree and full git history (with a bundled read-only Python script that masks what it finds) for secrets, home paths, usernames, emails, organisation names and internal URLs; checks the licence and README; for plugins, checks the version bump, symlinks, icon and `claude plugin validate`; runs the security checklist, `security-auditor` and a prompt-injection review in parallel; builds a history-free branch if history leaks. Never pushes: ends with a go/no-go table and the commands for you to run. |
| `projects` | Before a repo joins a Claude Code Project | Checks what cloud threads will and won't have (hooks, permission rules, `.mcp.json`, plugin agents, ignored handoff folders, secrets), then drafts the project instructions and the environment setup script. Changes nothing unless you ask it to save the drafts; you paste the drafts into Project settings. |
| `handoff` | When work moves to another session, a Code Projects thread, Claude Duet or a person | Writes a self-contained brief: goal, where things are, what's done and left, decisions, dead ends, how to check, what needs a go-ahead. Says what the reader won't have (unpushed commits, ignored files). Sends nothing. |
| `distill` | After several projects | Turns an `/insights` report or a sweep of lab notes into candidate lines for the global `~/.claude/CLAUDE.md`. Never writes the global file. |

## Agents

| Agent | Purpose |
|---|---|
| `tickety-boo:qa-reviewer` | Fresh-context QA after a dev pass. The template `CLAUDE.md` tells Claude to spawn it before reporting done. If the agent isn't available (a teammate without the plugin), the template falls back to a general review-only subagent. Cannot edit files; has shell access to run checks. |
| `tickety-boo:security-auditor` | Fresh-context security audit. Spawned by `/tickety-boo:security` and `/tickety-boo:publish`. Cannot edit files; has shell access to run checks. |

Both are deliberately given no project history — the agent that built something is biased toward believing it works. Both run on Opus at medium effort; the template allows up to three QA rounds per development pass, so expect the token cost of a few extra Opus calls per feature.

The manuscript layout looks for three writing roles among the agents you already have: a voice-aware drafter, a fresh-context critic, and a researcher. If it finds them, the generated `CLAUDE.md` names them; if not, it falls back to plain instructions. This plugin does not ship those agents.

## Install

Works in the CLI and the desktop app. The repo doubles as a single-plugin marketplace:

```bash
claude plugin marketplace add trishussey-personal/tickety-boo
claude plugin install tickety-boo@tickety-boo
```

`publish` needs `git` and `python3` for its leak scan; without `python3` it falls back to a slower manual scan. Nothing else has dependencies.

## Cloud sessions and threads

The skills also run in Claude Code cloud sessions, with three differences:

- **The plugin must be enabled for your claude.ai account.** Cloud sessions don't use the plugins installed on your machine. `/tickety-boo:projects` lists everything else a cloud thread won't have.
- **Reports are handed over in the conversation.** `security` and `publish` don't offer a git-ignored file there, because another session wouldn't see it. `/tickety-boo:handoff` writes the brief for the next thread.
- **Parallel branches will conflict in Lab notes.** Keep the lines from both sides; the standing rules say so too.

## Personalizing `publish`

The skill is generic: it detects your username, email, home path and remotes at run time. Two things it can't detect — which names are private, and how *you* like to publish — come from outside the repo, so the plugin never has to be forked.

**1. Plugin settings.** Run `/plugin configure tickety-boo@tickety-boo` in Claude Code; `claude plugin configure tickety-boo@tickety-boo` in a shell shows the current values. Values are stored in your own user settings, not in any repo:

| Setting | Example | Used for |
|---|---|---|
| `licenseOwner` | `Jane Doe` | The name `LICENSE` should carry. Empty: you're asked. |
| `extraLeakTerms` | `Acme Corp`, `Project Falcon`, `acme.internal` | Employers, clients, code names, internal domains to scan the tree and history for. |
| `privateRepoHosts` | `git.acme.internal` | Hosts that must never appear in a public repo. |

The skill reads these through `${user_config.…}` substitution, which Claude Code applies only to non-sensitive settings, so none of them is marked `sensitive`. They're names, not credentials; they stay on your machine and the skill never writes them into the repo, and its report shows them only masked (first letter and length).

**2. Your own CLAUDE.md.** If your global or project `CLAUDE.md` has a publishing checklist, `publish` applies it on top of its own steps and adds a row for each item to the go/no-go table. For example, in your global CLAUDE.md:

```markdown
## Publishing

- Public repos use the GitHub noreply address for every commit.
- Plugins get a CHANGELOG entry for every version bump.
- Never publish anything under `drafts/`.
```

## The loop

1. `/tickety-boo:kickoff` once (`--manuscript` for writing projects).
2. Build things. Don't add preferences you haven't earned through friction.
3. `/tickety-boo:learnings` after each feature.
4. `/tickety-boo:projects` before a repo joins a Claude Code Project, and again when its setup changes. `/tickety-boo:handoff` whenever work moves to another session, thread or person.
5. `/tickety-boo:checkup` when `CLAUDE.md` starts to feel long, to cut what has gone stale.
6. `/tickety-boo:publish` before the push that makes a repo public, and before each release after that. It includes everything `/tickety-boo:security` does; run `security` alone for a quicker check mid-build.
7. Every few projects, `/insights` then `/tickety-boo:distill` to promote what recurs to the global file — and read every line before pasting.

## What's deliberately not here

Fan-out/fan-in research, stochastic consensus, model-chat debate, agent teams, auto-research, browser automation, Codex/Conductor hedges. Those are "how to run a big job" patterns, not "set up a project" ones, and belong in a separate plugin if wanted.

## License

MIT. See [LICENSE](LICENSE).
