import asyncio
import aiosqlite
import os
from dotenv import load_dotenv

load_dotenv()
DB_PATH = "/tmp/lunchsignal.db" if os.environ.get('VERCEL') else os.getenv("DATABASE_URL", "lunchsignal.db")

async def seed():
    print(f"Seeding data to {DB_PATH}...")
    async with aiosqlite.connect(DB_PATH) as db:
        # Create tables first
        await db.execute('''
            CREATE TABLE IF NOT EXISTS signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT NOT NULL,
                vibe TEXT NOT NULL,
                location TEXT NOT NULL,
                time TEXT NOT NULL,
                user_social_id TEXT NOT NULL,
                user_provider TEXT NOT NULL,
                user_handle TEXT NOT NULL,
                user_photo TEXT,
                boosted BOOLEAN DEFAULT 0,
                matched_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        await db.execute('DELETE FROM signals')
        
        seeds = [
            ("AI Ethics & Managed Teammates", "Deep Dive", "Tech Hub Cafe", "1:00 PM Today", "9901", "alex_dev", "https://i.pravatar.cc/150?u=alex"),
            ("Digital Nomadism: Lisbon vs Bali", "Chill", "Nomad Garden", "12:30 PM Today", "9902", "travel_bug", "https://i.pravatar.cc/150?u=travel"),
            ("Biohacking & Gut-Health Optimization", "Action", "Healthy Greens", "1:15 PM Today", "9903", "fit_found", "https://i.pravatar.cc/150?u=fit"),
            ("Skills-Based Economy Debate", "Debate", "Central Library Bistro", "12:00 PM Today", "9904", "eco_smart", "https://i.pravatar.cc/150?u=eco"),
            ("Hojicha: The New Matcha Revolution", "Chill", "Zen Tea House", "2:00 PM Today", "9905", "tea_lover", "https://i.pravatar.cc/150?u=tea")
        ]
        
        for topic, vibe, loc, time, sid, handle, photo in seeds:
            await db.execute(
                'INSERT INTO signals (topic, vibe, location, time, user_social_id, user_provider, user_handle, user_photo, boosted) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
                (topic, vibe, loc, time, sid, "google", handle, photo, 1 if "AI" in topic else 0)
            )
        
        await db.commit()
    print("Seeding Complete!")

if __name__ == "__main__":
    asyncio.run(seed())
