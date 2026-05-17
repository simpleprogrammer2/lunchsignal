import aiosqlite
import os
from dotenv import load_dotenv

load_dotenv()
# Vercel serverless functions have a read-only filesystem except for /tmp
if os.environ.get('VERCEL'):
    DB_PATH = "/tmp/lunchsignal.db"
else:
    DB_PATH = os.getenv("DATABASE_URL", "lunchsignal.db")

async def init_db():
    print(f"DEBUG: Initializing DB at {DB_PATH}")
    async with aiosqlite.connect(DB_PATH) as db:
        # Core Signals Table
        await db.execute('''
            CREATE TABLE IF NOT EXISTS signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT NOT NULL,
                vibe TEXT NOT NULL,
                location TEXT NOT NULL,
                time TEXT NOT NULL,
                user_handle TEXT NOT NULL,
                user_photo TEXT,
                boosted BOOLEAN DEFAULT 0,
                matched_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        # Join Requests Table (Uber-style)
        await db.execute('''
            CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                signal_id INTEGER NOT NULL,
                joiner_name TEXT NOT NULL,
                joiner_photo TEXT NOT NULL,
                status TEXT DEFAULT 'pending',
                safety_code TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (signal_id) REFERENCES signals (id)
            )
        ''')
        await db.commit()
    print("DEBUG: DB Initialization Complete")

async def add_request(signal_id, name, photo):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            'INSERT INTO requests (signal_id, joiner_name, joiner_photo) VALUES (?, ?, ?)',
            (signal_id, name, photo)
        )
        await db.commit()

async def update_request_status(request_id, status, safety_code=None):
    async with aiosqlite.connect(DB_PATH) as db:
        if safety_code:
            await db.execute('UPDATE requests SET status = ?, safety_code = ? WHERE id = ?', (status, safety_code, request_id))
            async with db.execute('SELECT signal_id FROM requests WHERE id = ?', (request_id,)) as cursor:
                row = await cursor.fetchone()
                if row:
                    await db.execute('UPDATE signals SET matched_at = CURRENT_TIMESTAMP WHERE id = ?', (row[0],))
        else:
            await db.execute('UPDATE requests SET status = ? WHERE id = ?', (status, request_id))
        await db.commit()

async def add_signal(topic, vibe, location, time, user_handle, user_photo):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            'INSERT INTO signals (topic, vibe, location, time, user_handle, user_photo) VALUES (?, ?, ?, ?, ?, ?)',
            (topic, vibe, location, time, user_handle, user_photo)
        )
        await db.commit()

async def get_active_signals():
    await init_db()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute('SELECT * FROM signals ORDER BY boosted DESC, created_at DESC LIMIT 50') as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

async def get_requests_for_signal(signal_id):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute('SELECT * FROM requests WHERE signal_id = ?', (signal_id,)) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

async def auto_cleanup():
    """Autonomously deletes old data per 'High-Signal' rules."""
    async with aiosqlite.connect(DB_PATH) as db:
        # 1. Delete confirmed matches older than 30 minutes
        await db.execute("DELETE FROM signals WHERE matched_at <= datetime('now', '-30 minutes')")
        # 2. Delete unmatched signals older than 24 hours
        await db.execute("DELETE FROM signals WHERE matched_at IS NULL AND created_at <= datetime('now', '-24 hour')")
        # 3. Clean up orphaned requests
        await db.execute("DELETE FROM requests WHERE signal_id NOT IN (SELECT id FROM signals)")
        await db.commit()
