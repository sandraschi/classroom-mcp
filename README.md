# classroom-mcp

Student and class management for the fleet — roster, timetable, courses, courseware, teaching agents, and progress tracking, exposed as 45 MCP tools plus a REST API.

## What's here

| Area | Notes |
|------|-------|
| Students / classes | CRUD, active/inactive status, add/remove students from classes |
| Assignments / progress | Due dates; per-student score, time-spent, and vocab-mastery tracking |
| Courses / modules / courseware | Code, subject, level, credits; sequenced modules with learning objectives; lectures, readings, problem sets, quizzes, projects |
| Teaching agents | Lecturer, tutor, grader, designer roles per course |
| Human teacher marketplace | Teacher records plus student referrals with status tracking |
| AI curriculum generation | `syllabus_generate`, `courseware_generate_ai` — framework-aware (CEFR, HSK, DELF, DELE, Goethe, JLPT) |
| [learnbot-mcp](https://github.com/sandraschi/learnbot-mcp) bridge | `assignment_create_with_lesson` calls learnbot-mcp's lesson generation over `LEARNBOT_URL` (optional — classroom-mcp works standalone) |

REST API on port **11105** (uvicorn/Starlette, CORS enabled, SPA serving). MCP tools run over stdio.

Log buffer: ring buffer (`CLASSROOM_LOG_MAX_ENTRIES`, default 2000) behind
`GET /api/logs` (+ `/stats`, `/export`, `DELETE /api/logs`) and the `/logs` page.

## Status

The pytest suite covers the student email upsert, the learnbot-mcp bridge, the activity log and the tool logging middleware. Coverage is about 42%: the REST API (`api.py`) and most of the 45 tools have no automated test.

The webapp (`web_sota/`, React + Vite) has Dashboard, Roster (list, add, delete), Classes, Courses (read-only list), Tools, Logs, Settings and Help pages. Build it with `bun run build` in `web_sota/`; the REST server then serves it on port 11105.

See `TODO.md` for open items: roster editing and CSV import, course modules, timetable, progress dashboard, a student-facing view, and broader test coverage.

## Quick start

```powershell
cd D:\Dev\repos\classroom-mcp
uv sync
uv run pytest tests\ -q
uv run python -m classroom_mcp.tools     # MCP server, stdio
uv run python -m classroom_mcp.api       # REST API, port 11105
```

## Requirements

- Python 3.12+
- FastMCP 3.4+
- SQLite (via `aiosqlite`) — no external database needed

## Architecture

```
classroom-mcp (:11105)         learnbot-mcp (:11101, optional)
  Courses                         Personas + chat
  Modules + courseware            Lessons + vocab spaced repetition
  Teaching agents                 TTS + robot + emotion
  Human teachers + referrals
  Students + classes
  Assignments + progress
```
