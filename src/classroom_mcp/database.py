"""Database layer - aiosqlite, schema, CRUD helpers."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any

import aiosqlite

from classroom_mcp.config import get_settings

log = logging.getLogger(__name__)

_db_initialized = False
_init_lock = asyncio.Lock()
_db_conn: aiosqlite.Connection | None = None
_db_pool_lock = asyncio.Lock()


def clear_db_init_guard() -> None:
    global _db_initialized
    _db_initialized = False


async def close_db_pool() -> None:
    global _db_conn
    async with _db_pool_lock:
        if _db_conn is not None:
            await _db_conn.close()
            _db_conn = None


@asynccontextmanager
async def get_db():
    yield await _get_pooled_connection()


async def _get_pooled_connection() -> aiosqlite.Connection:
    global _db_conn
    cfg = get_settings()
    import os

    os.makedirs(os.path.dirname(cfg.db_path) or ".", exist_ok=True)
    async with _db_pool_lock:
        if _db_conn is None:
            conn = await aiosqlite.connect(cfg.db_path)
            conn.row_factory = aiosqlite.Row
            await conn.execute("PRAGMA journal_mode=WAL")
            await conn.execute("PRAGMA foreign_keys=ON")
            _db_conn = conn
        return _db_conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS courses (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    code            TEXT NOT NULL UNIQUE,
    title           TEXT NOT NULL,
    description     TEXT DEFAULT '',
    subject         TEXT DEFAULT '',
    level           TEXT DEFAULT 'undergraduate',
    credits         INTEGER DEFAULT 3,
    total_modules   INTEGER DEFAULT 0,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS modules (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id       INTEGER REFERENCES courses(id),
    title           TEXT NOT NULL,
    sequence        INTEGER NOT NULL,
    description     TEXT DEFAULT '',
    learning_objectives TEXT DEFAULT '[]',
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS courseware (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    module_id       INTEGER REFERENCES modules(id),
    type            TEXT NOT NULL DEFAULT 'lecture',
    title           TEXT NOT NULL,
    content         TEXT DEFAULT '',
    source          TEXT DEFAULT 'ai_generated',
    duration_min    INTEGER DEFAULT 0,
    sequence        INTEGER DEFAULT 0,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS human_teachers (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    email           TEXT UNIQUE,
    bio             TEXT DEFAULT '',
    languages       TEXT DEFAULT '[]',
    specializations TEXT DEFAULT '[]',
    rate_per_hour   REAL DEFAULT 30,
    currency        TEXT DEFAULT 'EUR',
    available       INTEGER DEFAULT 1,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS referrals (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id      INTEGER REFERENCES students(id),
    teacher_id      INTEGER REFERENCES human_teachers(id),
    reason          TEXT DEFAULT '',
    status          TEXT DEFAULT 'pending',
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS teaching_agents (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id       INTEGER REFERENCES courses(id),
    role            TEXT NOT NULL DEFAULT 'tutor',
    name            TEXT NOT NULL,
    persona         TEXT DEFAULT '',
    model           TEXT DEFAULT 'llama3.2:3b',
    active          INTEGER DEFAULT 1,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS students (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    email       TEXT UNIQUE,
    token       TEXT DEFAULT '',
    language    TEXT DEFAULT 'ja',
    level       TEXT DEFAULT 'N4',
    framework   TEXT DEFAULT 'JLPT',
    notes       TEXT DEFAULT '',
    active      INTEGER DEFAULT 1,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS classes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    description TEXT DEFAULT '',
    language    TEXT DEFAULT 'ja',
    level       TEXT DEFAULT 'N4',
    framework   TEXT DEFAULT 'JLPT',
    schedule    TEXT DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS class_students (
    class_id    INTEGER REFERENCES classes(id) ON DELETE CASCADE,
    student_id  INTEGER REFERENCES students(id) ON DELETE CASCADE,
    PRIMARY KEY (class_id, student_id)
);

CREATE TABLE IF NOT EXISTS assignments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    class_id    INTEGER REFERENCES classes(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    description TEXT DEFAULT '',
    lesson_id   INTEGER DEFAULT 0,
    due_at      TEXT,
    assigned_at TEXT NOT NULL DEFAULT (datetime('now')),
    max_score   REAL DEFAULT 100
);

CREATE TABLE IF NOT EXISTS generated_content (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    module_id       INTEGER REFERENCES modules(id),
    content_type    TEXT NOT NULL DEFAULT 'syllabus',
    framework       TEXT DEFAULT '',
    level           TEXT DEFAULT '',
    prompt          TEXT DEFAULT '',
    content         TEXT DEFAULT '',
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS progress (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id      INTEGER REFERENCES students(id) ON DELETE CASCADE,
    assignment_id   INTEGER REFERENCES assignments(id) ON DELETE CASCADE,
    lesson_id       INTEGER DEFAULT 0,
    score           REAL,
    time_spent      INTEGER DEFAULT 0,
    vocab_mastered  INTEGER DEFAULT 0,
    vocab_total     INTEGER DEFAULT 0,
    completed_at    TEXT,
    UNIQUE(student_id, assignment_id)
);
"""


async def init_db() -> None:
    global _db_initialized
    async with _init_lock:
        if _db_initialized:
            return
        async with get_db() as db:
            await db.executescript(SCHEMA)
            await db.commit()
        _db_initialized = True


# ── Courses ──


async def course_upsert(data: dict) -> dict:
    async with get_db() as db:
        try:
            cur = await db.execute(
                "INSERT INTO courses (code, title, description, subject, level, credits) VALUES (?,?,?,?,?,?)",
                (
                    data["code"],
                    data["title"],
                    data.get("description", ""),
                    data.get("subject", ""),
                    data.get("level", "undergraduate"),
                    data.get("credits", 3),
                ),
            )
            await db.commit()
            return {"success": True, "course": {"id": cur.lastrowid, "code": data["code"]}}
        except Exception as e:
            return {"success": False, "error": str(e)}


async def course_list(subject: str = "") -> list[dict]:
    async with get_db() as db:
        if subject:
            cur = await db.execute(
                "SELECT * FROM courses WHERE subject=? ORDER BY code", (subject,)
            )
        else:
            cur = await db.execute("SELECT * FROM courses ORDER BY code")
        return [dict(r) for r in await cur.fetchall()]


async def course_get(course_id: int) -> dict:
    async with get_db() as db:
        cur = await db.execute("SELECT * FROM courses WHERE id=?", (course_id,))
        row = await cur.fetchone()
        if not row:
            return {"success": False, "error": "Course not found"}
        return {"success": True, "course": dict(row)}


async def course_update(course_id: int, data: dict[str, Any]) -> dict:
    existing = await course_get(course_id)
    if not existing.get("success"):
        return existing
    current = existing["course"]
    merged = {**current, **{k: v for k, v in data.items() if v is not None}}
    async with get_db() as db:
        try:
            await db.execute(
                "UPDATE courses SET code=?, title=?, description=?, subject=?, level=?, credits=? WHERE id=?",
                (
                    merged["code"],
                    merged["title"],
                    merged["description"],
                    merged["subject"],
                    merged["level"],
                    merged["credits"],
                    course_id,
                ),
            )
            await db.commit()
        except aiosqlite.IntegrityError as e:
            return {"success": False, "error": str(e)}
    return await course_get(course_id)


async def course_delete(course_id: int) -> bool:
    async with get_db() as db:
        cur = await db.execute("DELETE FROM courses WHERE id=?", (course_id,))
        await db.commit()
        return cur.rowcount > 0


# ── Modules ──


async def module_create(data: dict) -> dict:
    async with get_db() as db:
        cur = await db.execute(
            "INSERT INTO modules (course_id, title, sequence, description, learning_objectives) VALUES (?,?,?,?,?)",
            (
                data["course_id"],
                data["title"],
                data.get("sequence", 1),
                data.get("description", ""),
                data.get("learning_objectives", "[]"),
            ),
        )
        await db.commit()
        await db.execute(
            "UPDATE courses SET total_modules=total_modules+1 WHERE id=?", (data["course_id"],)
        )
        await db.commit()
        return {"success": True, "module": {"id": cur.lastrowid}}


async def module_list(course_id: int) -> list[dict]:
    async with get_db() as db:
        cur = await db.execute(
            "SELECT * FROM modules WHERE course_id=? ORDER BY sequence", (course_id,)
        )
        return [dict(r) for r in await cur.fetchall()]


async def module_delete(module_id: int) -> bool:
    async with get_db() as db:
        cur = await db.execute("DELETE FROM modules WHERE id=?", (module_id,))
        await db.commit()
        return cur.rowcount > 0


# ── Courseware ──


async def courseware_create(data: dict) -> dict:
    async with get_db() as db:
        cur = await db.execute(
            "INSERT INTO courseware (module_id, type, title, content, source, duration_min, sequence) VALUES (?,?,?,?,?,?,?)",
            (
                data["module_id"],
                data.get("type", "lecture"),
                data["title"],
                data.get("content", ""),
                data.get("source", "ai_generated"),
                data.get("duration_min", 0),
                data.get("sequence", 0),
            ),
        )
        await db.commit()
        return {"success": True, "courseware": {"id": cur.lastrowid}}


async def courseware_list(module_id: int) -> list[dict]:
    async with get_db() as db:
        cur = await db.execute(
            "SELECT * FROM courseware WHERE module_id=? ORDER BY sequence", (module_id,)
        )
        return [dict(r) for r in await cur.fetchall()]


async def courseware_delete(courseware_id: int) -> bool:
    async with get_db() as db:
        cur = await db.execute("DELETE FROM courseware WHERE id=?", (courseware_id,))
        await db.commit()
        return cur.rowcount > 0


# ── Teaching Agents ──


async def agent_upsert(data: dict) -> dict:
    async with get_db() as db:
        try:
            cur = await db.execute(
                "INSERT INTO teaching_agents (course_id, role, name, persona, model) VALUES (?,?,?,?,?)",
                (
                    data["course_id"],
                    data.get("role", "tutor"),
                    data["name"],
                    data.get("persona", ""),
                    data.get("model", "llama3.2:3b"),
                ),
            )
            await db.commit()
            return {"success": True, "agent": {"id": cur.lastrowid}}
        except aiosqlite.IntegrityError:
            # Duplicate (course_id, name) — fall through to the update path.
            # Any other error must surface, not masquerade as success.
            pass
        except Exception as e:
            await db.rollback()
            return {"success": False, "error": str(e)}
        try:
            await db.execute(
                "UPDATE teaching_agents SET role=?, persona=?, model=? WHERE course_id=? AND name=?",
                (
                    data.get("role", "tutor"),
                    data.get("persona", ""),
                    data.get("model", "llama3.2:3b"),
                    data["course_id"],
                    data["name"],
                ),
            )
            await db.commit()
            return {"success": True, "agent": {"name": data["name"]}}
        except Exception as e:
            await db.rollback()
            return {"success": False, "error": str(e)}


async def agent_list(course_id: int) -> list[dict]:
    async with get_db() as db:
        cur = await db.execute(
            "SELECT * FROM teaching_agents WHERE course_id=? AND active=1 ORDER BY role",
            (course_id,),
        )
        return [dict(r) for r in await cur.fetchall()]


async def agent_delete(agent_id: int) -> bool:
    async with get_db() as db:
        cur = await db.execute("DELETE FROM teaching_agents WHERE id=?", (agent_id,))
        await db.commit()
        return cur.rowcount > 0


# ── Human Teachers ──


async def human_teacher_upsert(data: dict) -> dict:
    async with get_db() as db:
        try:
            cur = await db.execute(
                "INSERT INTO human_teachers (name, email, bio, languages, specializations, rate_per_hour, currency) VALUES (?,?,?,?,?,?,?)",
                (
                    data["name"],
                    data.get("email") or None,
                    data.get("bio", ""),
                    data.get("languages", "[]"),
                    data.get("specializations", "[]"),
                    data.get("rate_per_hour", 30),
                    data.get("currency", "EUR"),
                ),
            )
            await db.commit()
            return {"success": True, "teacher": {"id": cur.lastrowid, "name": data["name"]}}
        except aiosqlite.IntegrityError:
            await db.execute(
                "UPDATE human_teachers SET bio=?, languages=?, specializations=?, rate_per_hour=?, currency=? WHERE email=?",
                (
                    data.get("bio", ""),
                    data.get("languages", "[]"),
                    data.get("specializations", "[]"),
                    data.get("rate_per_hour", 30),
                    data.get("currency", "EUR"),
                    data.get("email") or None,
                ),
            )
            await db.commit()
            return {"success": True, "teacher": {"email": data.get("email") or None}}


async def human_teacher_list(available_only: bool = True) -> list[dict]:
    async with get_db() as db:
        if available_only:
            cur = await db.execute("SELECT * FROM human_teachers WHERE available=1 ORDER BY name")
        else:
            cur = await db.execute("SELECT * FROM human_teachers ORDER BY name")
        return [dict(r) for r in await cur.fetchall()]


async def human_teacher_get(teacher_id: int) -> dict:
    async with get_db() as db:
        cur = await db.execute("SELECT * FROM human_teachers WHERE id=?", (teacher_id,))
        row = await cur.fetchone()
        if not row:
            return {"success": False, "error": "Teacher not found"}
        return {"success": True, "teacher": dict(row)}


async def human_teacher_delete(teacher_id: int) -> bool:
    async with get_db() as db:
        cur = await db.execute("DELETE FROM human_teachers WHERE id=?", (teacher_id,))
        await db.commit()
        return cur.rowcount > 0


# ── Referrals ──


async def referral_create(data: dict) -> dict:
    async with get_db() as db:
        cur = await db.execute(
            "INSERT INTO referrals (student_id, teacher_id, reason) VALUES (?,?,?)",
            (data["student_id"], data["teacher_id"], data.get("reason", "")),
        )
        await db.commit()
        return {"success": True, "referral": {"id": cur.lastrowid}}


async def referral_list(teacher_id: int | None = None, status: str = "") -> list[dict]:
    async with get_db() as db:
        if teacher_id:
            cur = await db.execute(
                "SELECT r.*, s.name as student_name FROM referrals r JOIN students s ON s.id=r.student_id WHERE r.teacher_id=? AND (?='' OR r.status=?) ORDER BY r.created_at DESC",
                (teacher_id, status, status),
            )
        else:
            cur = await db.execute(
                "SELECT r.*, s.name as student_name, t.name as teacher_name FROM referrals r JOIN students s ON s.id=r.student_id JOIN human_teachers t ON t.id=r.teacher_id WHERE (?='' OR r.status=?) ORDER BY r.created_at DESC",
                (status, status),
            )
        return [dict(r) for r in await cur.fetchall()]


async def referral_update_status(referral_id: int, status: str) -> dict:
    async with get_db() as db:
        await db.execute("UPDATE referrals SET status=? WHERE id=?", (status, referral_id))
        await db.commit()
        return {"success": True}


# ── Students ──


async def student_upsert(data: dict[str, Any]) -> dict:
    async with get_db() as db:
        try:
            cur = await db.execute(
                "INSERT INTO students (name, email, token, language, level, framework, notes) VALUES (?,?,?,?,?,?,?)",
                (
                    data["name"],
                    data.get("email") or None,
                    data.get("token", ""),
                    data.get("language", "ja"),
                    data.get("level", "N4"),
                    data.get("framework", "JLPT"),
                    data.get("notes", ""),
                ),
            )
            await db.commit()
            sid = cur.lastrowid
        except aiosqlite.IntegrityError:
            await db.execute(
                "UPDATE students SET name=?, language=?, level=?, framework=?, notes=?, updated_at=datetime('now') WHERE email=?",
                (
                    data["name"],
                    data.get("language", "ja"),
                    data.get("level", "N4"),
                    data.get("framework", "JLPT"),
                    data.get("notes", ""),
                    data.get("email") or None,
                ),
            )
            await db.commit()
            cur = await db.execute(
                "SELECT id FROM students WHERE email=?", (data.get("email") or None,)
            )
            row = await cur.fetchone()
            sid = row["id"] if row else None
    return (
        await student_get(sid) if sid else {"success": False, "error": "Could not create student"}
    )


async def student_get(student_id: int) -> dict:
    async with get_db() as db:
        cur = await db.execute("SELECT * FROM students WHERE id=?", (student_id,))
        row = await cur.fetchone()
        if not row:
            return {"success": False, "error": "Student not found"}
        return {"success": True, "student": dict(row)}


async def student_list(active_only: bool = True, class_id: int | None = None) -> list[dict]:
    async with get_db() as db:
        if class_id:
            cur = await db.execute(
                """SELECT s.* FROM students s JOIN class_students cs ON cs.student_id=s.id
                   WHERE cs.class_id=? AND (?=0 OR s.active=1) ORDER BY s.name""",
                (class_id, int(active_only)),
            )
        else:
            cur = await db.execute(
                "SELECT * FROM students WHERE (?=0 OR active=1) ORDER BY name",
                (int(active_only),),
            )
        return [dict(r) for r in await cur.fetchall()]


async def student_update(student_id: int, data: dict[str, Any]) -> dict:
    existing = await student_get(student_id)
    if not existing.get("success"):
        return existing
    current = existing["student"]
    merged = {**current, **{k: v for k, v in data.items() if v is not None}}
    async with get_db() as db:
        try:
            await db.execute(
                "UPDATE students SET name=?, email=?, language=?, level=?, framework=?, notes=?, active=?, updated_at=datetime('now') WHERE id=?",
                (
                    merged["name"],
                    merged.get("email") or None,
                    merged["language"],
                    merged["level"],
                    merged.get("framework", "JLPT"),
                    merged["notes"],
                    merged.get("active", 1),
                    student_id,
                ),
            )
            await db.commit()
        except aiosqlite.IntegrityError as e:
            return {"success": False, "error": str(e)}
    return await student_get(student_id)


async def student_delete(student_id: int) -> bool:
    async with get_db() as db:
        cur = await db.execute("DELETE FROM students WHERE id=?", (student_id,))
        await db.commit()
        return cur.rowcount > 0


# ── Classes ──


async def class_upsert(data: dict[str, Any]) -> dict:
    async with get_db() as db:
        try:
            cur = await db.execute(
                "INSERT INTO classes (name, description, language, level, framework, schedule) VALUES (?,?,?,?,?,?)",
                (
                    data["name"],
                    data.get("description", ""),
                    data.get("language", "ja"),
                    data.get("level", "N4"),
                    data.get("framework", "JLPT"),
                    data.get("schedule", ""),
                ),
            )
            await db.commit()
            return {"success": True, "class": {"id": cur.lastrowid, "name": data["name"]}}
        except Exception as e:
            return {"success": False, "error": str(e)}


async def class_list() -> list[dict]:
    async with get_db() as db:
        cur = await db.execute(
            "SELECT c.*, (SELECT COUNT(*) FROM class_students WHERE class_id=c.id) as student_count FROM classes c ORDER BY c.name"
        )
        return [dict(r) for r in await cur.fetchall()]


async def class_get(class_id: int) -> dict:
    async with get_db() as db:
        cur = await db.execute("SELECT * FROM classes WHERE id=?", (class_id,))
        row = await cur.fetchone()
        if not row:
            return {"success": False, "error": "Class not found"}
        return {"success": True, "class": dict(row)}


async def class_update(class_id: int, data: dict[str, Any]) -> dict:
    existing = await class_get(class_id)
    if not existing.get("success"):
        return existing
    current = existing["class"]
    merged = {**current, **{k: v for k, v in data.items() if v is not None}}
    async with get_db() as db:
        await db.execute(
            "UPDATE classes SET name=?, description=?, language=?, level=?, framework=?, schedule=? WHERE id=?",
            (
                merged["name"],
                merged["description"],
                merged["language"],
                merged["level"],
                merged.get("framework", "JLPT"),
                merged["schedule"],
                class_id,
            ),
        )
        await db.commit()
    return await class_get(class_id)


async def class_add_student(class_id: int, student_id: int) -> dict:
    async with get_db() as db:
        try:
            await db.execute(
                "INSERT OR IGNORE INTO class_students (class_id, student_id) VALUES (?,?)",
                (class_id, student_id),
            )
            await db.commit()
        except Exception as e:
            return {"success": False, "error": str(e)}
    return {"success": True}


async def class_remove_student(class_id: int, student_id: int) -> dict:
    async with get_db() as db:
        cur = await db.execute(
            "DELETE FROM class_students WHERE class_id=? AND student_id=?", (class_id, student_id)
        )
        await db.commit()
    return {"success": cur.rowcount > 0}


# ── Generated Content ──


async def generated_content_save(data: dict) -> dict:
    async with get_db() as db:
        cur = await db.execute(
            "INSERT INTO generated_content (module_id, content_type, framework, level, prompt, content) VALUES (?,?,?,?,?,?)",
            (
                data.get("module_id", 0),
                data.get("content_type", "syllabus"),
                data.get("framework", ""),
                data.get("level", ""),
                data.get("prompt", ""),
                data.get("content", ""),
            ),
        )
        await db.commit()
        return {"success": True, "id": cur.lastrowid}


async def generated_content_list(module_id: int = 0, content_type: str = "") -> list[dict]:
    async with get_db() as db:
        if module_id:
            cur = await db.execute(
                "SELECT * FROM generated_content WHERE module_id=? ORDER BY created_at DESC",
                (module_id,),
            )
        elif content_type:
            cur = await db.execute(
                "SELECT * FROM generated_content WHERE content_type=? ORDER BY created_at DESC",
                (content_type,),
            )
        else:
            cur = await db.execute(
                "SELECT * FROM generated_content ORDER BY created_at DESC LIMIT 50"
            )
        return [dict(r) for r in await cur.fetchall()]


async def class_delete(class_id: int) -> bool:
    async with get_db() as db:
        cur = await db.execute("DELETE FROM classes WHERE id=?", (class_id,))
        await db.commit()
        return cur.rowcount > 0


# ── Assignments ──


async def assignment_create(data: dict[str, Any]) -> dict:
    async with get_db() as db:
        cur = await db.execute(
            "INSERT INTO assignments (class_id, title, description, lesson_id, due_at, max_score) VALUES (?,?,?,?,?,?)",
            (
                data["class_id"],
                data["title"],
                data.get("description", ""),
                data.get("lesson_id", 0),
                data.get("due_at"),
                data.get("max_score", 100),
            ),
        )
        await db.commit()
        return {"success": True, "assignment": {"id": cur.lastrowid}}


async def assignment_list(class_id: int | None = None) -> list[dict]:
    async with get_db() as db:
        if class_id:
            cur = await db.execute(
                "SELECT * FROM assignments WHERE class_id=? ORDER BY due_at ASC", (class_id,)
            )
        else:
            cur = await db.execute(
                "SELECT a.*, c.name as class_name FROM assignments a JOIN classes c ON c.id=a.class_id ORDER BY a.due_at ASC"
            )
        return [dict(r) for r in await cur.fetchall()]


async def assignment_delete(assignment_id: int) -> bool:
    async with get_db() as db:
        cur = await db.execute("DELETE FROM assignments WHERE id=?", (assignment_id,))
        await db.commit()
        return cur.rowcount > 0


# ── Progress ──


async def progress_upsert(data: dict[str, Any]) -> dict:
    async with get_db() as db:
        try:
            await db.execute(
                """INSERT INTO progress (student_id, assignment_id, lesson_id, score, time_spent, vocab_mastered, vocab_total, completed_at)
                   VALUES (?,?,?,?,?,?,?,datetime('now'))""",
                (
                    data["student_id"],
                    data.get("assignment_id", 0),
                    data.get("lesson_id", 0),
                    data.get("score"),
                    data.get("time_spent", 0),
                    data.get("vocab_mastered", 0),
                    data.get("vocab_total", 0),
                ),
            )
        except aiosqlite.IntegrityError:
            await db.execute(
                "UPDATE progress SET score=?, time_spent=?, vocab_mastered=?, vocab_total=?, completed_at=datetime('now') WHERE student_id=? AND assignment_id=?",
                (
                    data.get("score"),
                    data.get("time_spent", 0),
                    data.get("vocab_mastered", 0),
                    data.get("vocab_total", 0),
                    data["student_id"],
                    data.get("assignment_id", 0),
                ),
            )
        await db.commit()
    return {"success": True}


async def progress_list(student_id: int | None = None, class_id: int | None = None) -> list[dict]:
    async with get_db() as db:
        if student_id:
            cur = await db.execute(
                "SELECT p.*, a.title as assignment_title FROM progress p LEFT JOIN assignments a ON a.id=p.assignment_id WHERE p.student_id=? ORDER BY p.completed_at DESC",
                (student_id,),
            )
        elif class_id:
            cur = await db.execute(
                """SELECT p.*, s.name as student_name, a.title as assignment_title FROM progress p
                JOIN students s ON s.id=p.student_id JOIN assignments a ON a.id=p.assignment_id
                JOIN class_students cs ON cs.student_id=s.id WHERE cs.class_id=? ORDER BY p.completed_at DESC""",
                (class_id,),
            )
        else:
            cur = await db.execute(
                "SELECT p.*, s.name as student_name, a.title as assignment_title FROM progress p LEFT JOIN students s ON s.id=p.student_id LEFT JOIN assignments a ON a.id=p.assignment_id ORDER BY p.completed_at DESC LIMIT 50"
            )
        return [dict(r) for r in await cur.fetchall()]
