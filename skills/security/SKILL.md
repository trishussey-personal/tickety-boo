---
name: security
description: The security 80/20 for a project before it goes public — .env hygiene, .gitignore gaps, hallucinated package names, then a fresh-context audit by the tickety-boo:security-auditor agent. Returns a fix list; implementation is a separate step on purpose.
disable-model-invocation: true
allowed-tools: Read(/${CLAUDE_PLUGIN_ROOT}/shared/*)
argument-hint: "[--quick for the checklist only, no audit agent]"
---

Run the low-hanging-fruit security pass on the current project. The point is to be more effort than you are worth, not to be a vault.

## 1. The five-minute checklist (always)

Read `${CLAUDE_PLUGIN_ROOT}/shared/security-checklist.md` (if it cannot be read, stop and say so). Do its items yourself, quickly, and report a pass/fail line for each. If the `.env` rule is missing from `CLAUDE.md`, offer to add it to **Preferences & conventions**.

If `$ARGUMENTS` contains `--quick`, stop here with the checklist results.

## 2. Fresh-context audit

Spawn the `tickety-boo:security-auditor` agent. Give it: the project root, what the project is in one line, what is public-facing, and the checklist results from step 1 so it does not repeat them. Do not give it this conversation's history — the whole point is that it has not seen the code being built.

Wait for its report.

## 3. Hand off, do not fix

Present the auditor's findings to the user grouped as it returned them (fix now / fix before public / hardening / clean). Then recommend the next step: implement the fixes in a **new conversation or with a different agent**, so the implementer is not over-constrained by the audit context, and have Claude review last. Make the findings self-contained, so they work as a brief for a session that has seen none of this. Then offer a copy for that session:

- **On the user's own machine:** write them to `active/security/audit-YYYY-MM-DD.md`; first confirm with `git check-ignore` that the path is ignored, and if it is not, say so and suggest a path that is.
- **In a cloud session** (`$CLAUDE_CODE_REMOTE` is `true`, or your session context says so; if you can't tell, assume it is one): an ignored file does not reach any other session. Tell the user to paste the findings into the fixing session instead.
- **Never commit the findings.** A list of open holes does not belong in the repo, least of all one about to go public.

Offer to add one dated line to **Lab notes** in `CLAUDE.md`: "Security audit run; N findings; report at <path>." (or "report not saved" if the user declined the file).
