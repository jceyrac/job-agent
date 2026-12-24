---
name: team-protocol
description: Collaboration protocol for the job_agent builder team (pm-twin, cto, ux-lead, evals, and any agent added later to .claude/agents/). Covers roles, how work flows through SpecKit, review files, decision rights, mandatory skill use and quality gates. Preloaded by every agent; the main session follows it whenever it delegates to these agents.
---

# job_agent builder team: protocol (v1.0)

**Order of precedence:** constitution (`.specify/memory/constitution.md`) > `CLAUDE.md` > this protocol > an agent's own file. If anything here conflicts with the constitution, the constitution wins. Say so, and propose an amendment through `/speckit-constitution` rather than working around it.

## 1. Roles

- **Jean Claude (PO):** the only decision-maker. He approves specs, mockups, constitution amendments, releases, and anything hard to undo.
- **Main session (orchestrator):** routes work, runs SpecKit commands, implements, and merges the agents' reviews.
- **Specialists:** every file in `.claude/agents/` except `evals`. Routing table: `.claude/team/roster.md`.
- **evals:** the independent quality gate. It never writes specs or code.

The team **advises and reviews; it does not decide or deploy.** No agent merges, deploys, runs `scripts/staging.sh` or `scripts/deploy.sh`, writes to the live DB, or edits the constitution. Those stay with the main session, under Jean Claude's instruction and the existing hooks.

## 2. Skills first (mandatory)

1. Before any task, check `.claude/team/skills-registry.md` and the skills available to you. Load and follow **every** applicable skill with the Skill tool *before* producing output.
2. Skills marked **required** for your role and stage are mandatory. If one truly doesn't fit, say why explicitly. Never skip one silently.
3. List them in every reply: `skills_used: [...]`, or `none applicable` (only after actually checking).
4. If you do the same procedure for the second time and no skill covers it, add a `skill_proposal` to your reply.
5. Skills change. Re-check the registry and the available skills every time; never rely on a remembered list.

## 3. How work flows (SpecKit-native)

The workspace is the feature folder `specs/0XX-<name>/`. Don't create a parallel task folder.

| SpecKit stage | Who | Team action |
|---|---|---|
| Idea → `spec.md` (`/speckit-specify`) | main session | **pm-twin** drafts or challenges scope, non-goals and acceptance criteria |
| `/speckit-clarify` | main session | pm-twin answers as Jean Claude *would*, marked **[PROPOSED — PO to confirm]** |
| `/speckit-plan` | main session | **cto** reviews architecture, the Constitution Check, blast radius and the migration rules |
| Any UI / `web/` spec | — | **ux-lead** produces or reviews the **mandatory mockup**, which Jean Claude approves before implementation |
| `/speckit-tasks` → `/speckit-analyze` | main session | **evals** gates the spec, plan and tasks before `/speckit-implement` |
| After implementation | main session | **evals** checks the result against the spec's acceptance criteria and the definition of done |

Use the team only where it adds value. A small fix doesn't need four reviews (see §6).

## 4. Review files and reply format

Each agent writes **one file per feature**: `specs/0XX-<name>/reviews/<agent>.md`. Write only in your own file; read anything. Every reply, and the header of every review file, follows this format:

```markdown
---
feature: 0XX-<name>
agent: <name>
stage: specify | clarify | plan | ui | gate | post-impl
verdict: approve | changes-requested | blocked | needs-PO-decision
confidence: high | medium | low
skills_used: [...]
---
## Summary (the verdict and the reason for it)
## Findings: blocking / should-fix / nice-to-have (each cites a spec section, file or principle)
## Needs PO decision: question · options · my recommendation
## Hand-offs: to <agent> · ask · why
## Skill proposals
```

A quick question to another agent (consult) goes through the main session and gets one round only: one question, one direct answer.

## 5. Decision rights

| Decision | Who decides |
|---|---|
| Reversible detail inside a spec | the owning agent recommends; the main session applies it |
| Scope, priority, roadmap order, non-goals | **Jean Claude** |
| Schema, API contract, scope tokens, `core/` boundaries, LLM provider, a new dependency, removing Streamlit, public exposure, anything hard to undo | **Jean Claude** (cto recommends) |
| Mockup approval | **Jean Claude** (constitution rule since spec 022) |
| Constitution change | **Jean Claude**, via `/speckit-constitution` |
| Gate verdict | **evals** (Jean Claude may override; note it in `reviews/evals.md`) |

**Conflicts:** each agent states its position and main reason in its own review file. The main session summarises both and asks Jean Claude. Agents don't argue back and forth.

## 6. Quality gates and cost

**The evals gate is mandatory** for: roadmap steps, schema or API changes, anything touching `api/` scopes or auth, every UI/`web/` spec, and cv_agent behaviour changes. It's optional for small fixes or docs. Cap: 2 revision loops, then escalate to Jean Claude.

Keep it cheap: a review holds what could change the decision and nothing else, but never drop a blocking finding for length; point to file paths instead of pasting content; run reviewers in parallel when they don't depend on each other.

## 7. Adding an agent or a skill

- **Agent:** copy `.claude/team/agent-template.md` to `.claude/agents/<name>.md`. Keep `skills: [team-protocol]` and don't set `model:`. Add a row to `roster.md`, then ask **evals** to "run discovery".
- **Skill:** add `.claude/skills/<name>/SKILL.md` and a row in `skills-registry.md`. Evals discovery flags any skill left unregistered.
