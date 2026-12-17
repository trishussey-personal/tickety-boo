# Code layout

The Location guard and Files-are-data rules in `SKILL.md` apply to every step here.

## 1. Take stock

Run one pass to learn what is already here. Check for, and note the result of each:

- `CLAUDE.md`, `AGENTS.md`, `GEMINI.md` (exists? symlink? which is the real file?)
- `.claude/` directory
- `active/`, `scratch/`, `tmp/` (an existing scratch folder by another name — keep its name, do not add a second one)
- `.env`, `.env.example`, `.gitignore`
- `git` repo initialised?
- Is there code? What language/framework (look for `package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`, `*.astro`, etc.)? Roughly how big?

If `CLAUDE.md` already exists, create the missing scaffold items from step 2, then stop and tell the user to run `/tickety-boo:claude-md`, which restructures an existing file conservatively. If `.claude-plugin/plugin.json` exists and `AGENTS.md` is a symlink, also tell them the plugin directory validator flags symlinks and that `/tickety-boo:sync` replaces it with a plain copy.

## 2. Scaffold the four things every workspace needs

Create only what is missing, in **one** Bash command so it is a single approval:

- `active/` with an empty `active/.tmp/` inside it (`.gitkeep` in each so git tracks the folders). If a scratch folder by another name already exists, use that name everywhere below instead of `active/`.
- `.env.example` (content below). Do **not** create `.env` itself.
- `.gitignore`: if absent, write the content below. If present, append only the lines it is missing (at minimum `.env`, `.env.*`, `!.env.example`, and the scratch folder contents). If it already has a line that ignores the scratch folder itself (`active`, `active/`, `/active/`, or the same for the project's scratch-folder name), git cannot re-include anything inside that folder, so the template's negation lines would do nothing: leave the existing line, skip the scratch-folder block, and tell the user the `.gitkeep` files will not be tracked unless they replace that line with the template's whole "generated work" block.
- `.claude/` directory (empty is fine).
- `git init` only if `git rev-parse --is-inside-work-tree` fails (do not test `[ -d .git ]`; that misses subfolders of a repo). The location guard has already ruled out nesting.

`.env.example`:

```
# Copy to .env and fill in. Never commit .env.
# Refer to these by name in conversation (e.g. "use OPENAI_API_KEY"), never paste values.

# EXAMPLE_API_KEY=
```

`.gitignore` (add the ecosystem's usual build/dependency ignores if you found code in step 1):

```
# secrets
.env
.env.*
!.env.example

# generated work — keep the folders, ignore the contents
active/*
!active/.gitkeep
!active/.tmp/
active/.tmp/*
!active/.tmp/.gitkeep

# os / editor
.DS_Store
Thumbs.db
.vscode/
.idea/

# claude local
.claude/settings.local.json
```

## 3. Write CLAUDE.md

Use this template exactly — same four headings, same order. Replace the `{{...}}` placeholders and remove the HTML comments if you like, but do not restructure. Show the user the filled-in file (or at least the Workspace map, extra preferences, and capabilities you derived), together with the `.env` guard offer from step 4, and wait for a go-ahead, then write it in one `Write` call.

```markdown
# CLAUDE.md

Project-level instructions for Claude Code, loaded at the start of every session in this folder. Four sections, four jobs: a compressed map of the workspace, the conventions Claude follows here, what Claude can already do here, and a log of what has been tried.

## Workspace map

<!-- Knowledge compression. Bird's-eye only: what this project is, where things live, why it is shaped this way. Pointers, not contents. If this section starts restating the codebase it has stopped doing its job. -->

{{WORKSPACE_MAP}}

Fixed locations:
- `active/` — everything generated: scratch scripts, exports, intermediate output. Subfolders per task. Short-lived files go in `active/.tmp/`.
- `.env` — every key and credential. Referenced by variable name only.
- `.claude/` — project-local skills, agents, and settings.
- `AGENTS.md` — same content as this file, for non-Claude agents.

## Preferences & conventions

<!-- Ways of working that are not yet Claude Code defaults. Add a line the moment you notice friction; remove lines a Claude Code update has made redundant. -->

{{STANDING_RULES}}
{{EXTRA_PREFERENCES}}

## Capabilities

<!-- What Claude can already do in this workspace: scripts, tools, data sources, deploy targets, and the autonomy expected. If a capability is not declared here Claude tends to assume it does not exist and offers to build it from scratch. -->

{{CAPABILITIES}}
- Default autonomy: for a well-scoped task, plan it, build it, validate it, and report back. Do not check in mid-task on implementation details that do not change the request's scope.

## Lab notes: what not to do

<!-- Running log of dead ends. One dated line per entry, newest at the bottom. Failures prune the search space; record them as explicitly as successes. Compile with /tickety-boo:learnings after each feature. -->

- {{DATE}}: (empty — first entry goes here)
```

Filling the placeholders:

**`{{STANDING_RULES}}`** — every line of the standing rules file named in `SKILL.md`, copied word for word.

**`{{WORKSPACE_MAP}}`**
- If there is meaningful code: scan it the way `/init` does. Write a compressed map — what the project is, stack, where the entry points, config, content, and scripts live, the build/dev/test commands, and anything structurally surprising (e.g. "the real app is in `web/`; the root holds legacy export data"). Aim for pointers, not prose. A good test: could a fresh session answer "where does X live?" from this section without a search?
- If the folder is empty or nearly so: write two or three lines from `$ARGUMENTS` (or ask the user for a one-liner if none was given), and add the note: *"Project is new. Develop for a while before adding preferences; encode friction you have actually hit, not friction you expect."*

**`{{EXTRA_PREFERENCES}}`**
- Only add lines you can justify from what you saw in step 1. Examples: the validation command to run before calling a change done (build + type-check when there is no test suite); a background dev-server convention; a project-specific output folder under the scratch dir. If nothing is justified, leave it empty. Do not import generic best practices.

**`{{CAPABILITIES}}`**
- List the scripts, commands, tools, and deploy targets you found that Claude can use without asking. If none, write one line: "Nothing project-specific declared yet — add entries as tools and scripts are created."

**`{{DATE}}`** — today's date, ISO format.

If the scratch folder has a different name, substitute it throughout.

## 4. Offer the `.env` guard

The written rule asks Claude not to read `.env`; a permission rule makes Claude Code refuse. In the same preview as `CLAUDE.md`, offer to add this to `.claude/settings.json` (the shared file, so collaborators get it too):

```json
{
  "permissions": {
    "deny": ["Read(.env)", "Read(.env.local)", "Read(.env.*.local)", "Read(.env.development)", "Read(.env.production)"]
  }
}
```

- Only write it on an explicit yes to this item; a general go-ahead for the scaffold does not cover a settings change. With no answer, skip it and mention it in the report.
- If the file exists, add only the missing `deny` entries and leave everything else as it is. If it is not valid JSON, do not touch it; say so.
- Do not use `Read(.env.*)`: it would also block `.env.example`.
- If the project has other env files with values in them (`.env.staging`, say), add a line for each by name.
- Tell the user the trade-offs before they choose. With Claude Code's sandbox **on**, nothing Claude runs can open `.env`, so a dev server or test that loads it fails when Claude starts it. With the sandbox **off**, a script can still open the file. Cloud sessions ignore a repo's permission rules, so the written rule in `CLAUDE.md` stays either way.

## 5. Keep AGENTS.md in sync

- If `AGENTS.md` does not exist (and is not a symlink, even a broken one): create it as a relative symlink to `CLAUDE.md` (`ln -s CLAUDE.md AGENTS.md`). Exception: if `.claude-plugin/plugin.json` exists, this is a Claude Code plugin, and the plugin directory's submission validator skips and flags symlinks, so write a plain copy instead (`cp CLAUDE.md AGENTS.md`) and tell the user it must be re-copied whenever `CLAUDE.md` changes.
- If `AGENTS.md` is already a symlink: leave it. If `.claude-plugin/plugin.json` exists, tell the user the plugin directory validator flags symlinks and that `/tickety-boo:sync` replaces it with a plain copy.
- If `AGENTS.md` exists as a real file with content: do not touch it. Tell the user it has content that `CLAUDE.md` does not, and that `/tickety-boo:sync` can merge them.
- Leave `GEMINI.md` alone; mention it if present.

## 6. Report

One short summary: what was created, what was skipped because it existed, and anything that needs the user's hand (creating `.env`, reconciling an existing `AGENTS.md`). Then the two-line reminder:

- Run `/tickety-boo:learnings` after each feature to compile lab notes and preferences.
- Run `/tickety-boo:security` before anything goes public.
