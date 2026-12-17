import json
import os
import sqlite3
import uuid
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB_PATH = os.path.join(BASE_DIR, "session_history.db")


def _conn():
    """创建并返回 SQLite 连接。"""
    return sqlite3.connect(DB_PATH)


def init_session_db():
    """初始化 session_events 与 reports 表及索引。"""
    with _conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS session_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                turn_no INTEGER NOT NULL,
                intent TEXT NOT NULL,
                user_query TEXT NOT NULL,
                assistant_content TEXT NOT NULL,
                turn_summary_json TEXT,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_session_events_sid
            ON session_events(session_id, turn_no)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                report_id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                user_query TEXT,
                report_content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)


def append_session_event(session_id, intent, user_query, assistant_content, turn_summary=None):
    """追加一条统一会话时间线事件（购买轮/追问轮都写）。"""
    init_session_db()
    with _conn() as conn:
        row = conn.execute(
            "SELECT COALESCE(MAX(turn_no), 0) + 1 FROM session_events WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        turn_no = row[0]
        conn.execute(
            """INSERT INTO session_events
               (session_id, turn_no, intent, user_query, assistant_content, turn_summary_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id,
                turn_no,
                intent,
                user_query,
                assistant_content,
                json.dumps(turn_summary, ensure_ascii=False) if turn_summary else None,
                datetime.now().isoformat(),
            ),
        )
        conn.commit()


def get_recent_events(session_id, limit=6):
    """读取最近 N 轮会话时间线（按时间从旧到新）。"""
    init_session_db()
    with _conn() as conn:
        rows = conn.execute(
            """SELECT turn_no, intent, user_query, assistant_content, turn_summary_json
               FROM session_events WHERE session_id = ?
               ORDER BY turn_no DESC LIMIT ?""",
            (session_id, limit),
        ).fetchall()
    rows.reverse()
    result = []
    for turn_no, intent, user_query, assistant_content, summary_json in rows:
        result.append({
            "turn_no": turn_no,
            "intent": intent,
            "user_query": user_query,
            "assistant_content": assistant_content,
            "turn_summary": json.loads(summary_json) if summary_json else None,
        })
    return result


def save_report(session_id, user_query, report_content):
    """保存报告全文到 SQLite，返回 report_id。"""
    init_session_db()
    report_id = f"REP_{uuid.uuid4().hex[:8]}"
    with _conn() as conn:
        conn.execute(
            """INSERT INTO reports
               (report_id, session_id, user_query, report_content, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (
                report_id,
                session_id,
                user_query,
                report_content,
                datetime.now().isoformat(),
            ),
        )
        conn.commit()
    return report_id


def get_report_by_id(report_id):
    """按 report_id 取完整报告文本。"""
    init_session_db()
    with _conn() as conn:
        row = conn.execute(
            "SELECT report_content FROM reports WHERE report_id = ?",
            (report_id,),
        ).fetchone()
    return row[0] if row else None


def get_reports_by_ids(report_ids):
    """按 report_id 列表批量取全文，返回 {report_id: content}。"""
    if not report_ids:
        return {}
    init_session_db()
    placeholders = ",".join("?" for _ in report_ids)
    with _conn() as conn:
        rows = conn.execute(
            f"SELECT report_id, report_content FROM reports WHERE report_id IN ({placeholders})",
            tuple(report_ids),
        ).fetchall()
    return {rid: content for rid, content in rows}


def get_report_metadata(report_ids):
    """按 report_id 列表返回报告元数据与片段，用于按需决定是否拉取全文。"""
    if not report_ids:
        return []
    init_session_db()
    placeholders = ",".join("?" for _ in report_ids)
    with _conn() as conn:
        rows = conn.execute(
            f"""SELECT report_id, user_query, report_content
                FROM reports WHERE report_id IN ({placeholders})""",
            tuple(report_ids),
        ).fetchall()
    by_id = {
        rid: {
            "report_id": rid,
            "user_query": uq or "",
            "snippet": (content or "")[:240].replace("\n", " "),
        }
        for rid, uq, content in rows
    }
    return [by_id[rid] for rid in report_ids if rid in by_id]