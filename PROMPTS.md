# PROMPTS.md

The main prompts given to the coding agent, in order. This file is required as a
record of how the project was built with an agent.

## 1. Inspect the repository

> Inspect the current repository. Show me its files, branch, and GitHub connection
> status. Do not modify anything yet.

Result: repository had only `README.md`. Branch and GitHub remote confirmed.

## 2. Git workflow requirement

> Git version control must be respected from start to end: commit after each approved
> stage with a clear message, check for secrets and temporary files before each commit,
> keep all commits traceable on `main` in the connected GitHub repository, and do not
> start the next stage without approval.

## 3. Architecture proposal

> Present the proposed Django project architecture, app structure, custom User model,
> database design and development phases. Compare them with the professor's
> requirements. Do not modify any files yet.

## 4. Align with the professor's document

> Read the professor's requirements file and align the proposal with it exactly.

Result: added waiting list, automatic promotion and the service layer. Removed the
separate Category and Venue models. Added AGENTS.md and PROMPTS.md.

## 5. Four corrections

> 1. Document the MVT and MVC mapping correctly: Model with Model, Django View with
>    Controller, Template with View.
> 2. Show how the admin role connects to Django Admin access, and how an admin gives
>    the organizer role.
> 3. Design registration cancellation so re-registration is possible, history is kept
>    and R4 is not broken.
> 4. Document the SQLite row-lock limitation and choose a current workaround.

## 6. Stage 1

> Approved. Start stage 1: project skeleton, .gitignore, AGENTS.md, PROMPTS.md and
> docs/ARCHITECTURE.md. No commit until approval.
