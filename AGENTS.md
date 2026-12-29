# AGENTS.md — classroom-mcp

## Identity

- **Name**: classroom-mcp
- **Purpose**: Student, class, course, and teaching agent management for distance learning
- **Owner**: Sandra Schipal, Vienna
- **Ports**: Backend 11105, Frontend 11106
- **Depends on**: learnbot-mcp (:11101) for lesson content delivery

## Architecture

```
classroom-mcp (management)
  ├── Courses — code, title, subject, level, credits
  ├── Modules — sequenced course units with learning objectives
  ├── Courseware — lectures, readings, problem sets, quizzes per module
  ├── Teaching agents — lecturer, tutor, grader, designer per course
  ├── Students — name, email, token, language, level
  ├── Classes — groups of students with schedule
  ├── Assignments — class + lesson + due date
  └── Progress — scores, time spent, vocab mastery
```

## MCP Tools (45 + 1 prompt + 1 resource)

### Server
- `help`, `status`, `server_shutdown`

### Students
- `student_create`, `student_get`, `student_list`, `student_update`, `student_delete`

### Classes
- `class_create`, `class_list`, `class_get`, `class_update`, `class_add_student`, `class_remove_student`, `class_delete`

### Assignments
- `assignment_create`, `assignment_list`, `assignment_delete`, `assignment_create_with_lesson`

### Progress
- `progress_record`, `progress_list`

### Courses
- `course_create`, `course_list`, `course_get`, `course_update`, `course_delete`

### Modules
- `module_create`, `module_list`, `module_delete`

### Courseware
- `courseware_create`, `courseware_list`, `courseware_delete`

### Teaching Agents
- `agent_create`, `agent_list`, `agent_delete`

### Human teachers and referrals
- `human_teacher_create`, `human_teacher_list`, `human_teacher_get`, `human_teacher_delete`
- `referral_create`, `referral_list`, `referral_update_status`

### AI generation
- `syllabus_generate`, `courseware_generate_ai`, `syllabus_list`

### Prompt / resource
- `plan_lesson` prompt, `classroom://status` resource

## Processes (no NSSM service; stdio + REST run separately)

- MCP stdio: `uv run python -m classroom_mcp` (lifespan runs `init_db()`)
- REST daemon: `uv run python -m classroom_mcp.api` → :11105
  (`GET /api/health`, `GET /api/status`, `POST /api/shutdown`)
- Launcher: `.\start.ps1` (clears :11105 zombies, TCP-polls readiness)
- DB: `data/classroom.db` (aiosqlite, WAL) — single writer per process;
  do not run two REST daemons on the same DB file.
- Bridge: learnbot-mcp :11101 via `LEARNBOT_URL` (optional)

## Key Files

| File | Purpose |
|------|---------|
| `src/classroom_mcp/database.py` | Schema + CRUD for all entities |
| `src/classroom_mcp/tools.py` | MCP tool registrations |
| `src/classroom_mcp/api.py` | Starlette REST API |
| `web_sota/` | React + Vite webapp (partial, see `TODO.md`) |

## Code Rules

- Python 3.12+, async-first, aiosqlite for DB
- FastMCP 3.4+ tool patterns
- pydantic-settings for config
- All CRUD returns dict with `success` bool
- REST API on port 11105 covers a subset of the MCP tools (see `llms-full.txt`)


## Fleet rules: line endings and branches

- Line endings are LF only (UTF-8, no BOM); only `.bat` and `.cmd` keep CRLF. The repo's
  `.gitattributes` (`* text=auto eol=lf`) and `.editorconfig` enforce this; do not remove or
  loosen them. If a tool wrote CRLF, convert your own files back to LF before committing, and
  never commit a whole-file line-ending diff.
- One trunk: work on the default branch. Do not leave `agent/*`, feature or WIP branches behind.
  If a risky change needs isolation, use a short-lived branch or worktree, rebase it onto the
  trunk, merge it and delete it before you finish.
- Before pushing, `git fetch` and rebase onto the remote trunk. Never force-push the trunk.
- Full rules: `mcp-central-docs/templates/agent_kit/AGENTS.md` and
  `mcp-central-docs/standards/GIT_AND_GITHUB.md`.
