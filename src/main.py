import os
import random
import aiosqlite
import asyncio
import google.generativeai as genai
from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from authlib.integrations.starlette_client import OAuth
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="LunchSignal")
app.add_middleware(SessionMiddleware, secret_key=os.getenv("SECRET_KEY", "your-secret-key"))

# --- OAuth Setup ---
oauth = OAuth()

# Google
oauth.register(
    name='google',
    client_id=os.getenv("GOOGLE_CLIENT_ID"),
    client_secret=os.getenv("GOOGLE_CLIENT_SECRET"),
    server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
    client_kwargs={'scope': 'openid email profile'},
)

# Facebook
oauth.register(
    name='facebook',
    client_id=os.getenv("FACEBOOK_CLIENT_ID"),
    client_secret=os.getenv("FACEBOOK_CLIENT_SECRET"),
    access_token_url='https://graph.facebook.com/v12.0/oauth/access_token',
    authorize_url='https://www.facebook.com/v12.0/dialog/oauth',
    api_base_url='https://graph.facebook.com/',
    client_kwargs={'scope': 'email'},
)

# LinkedIn
oauth.register(
    name='linkedin',
    client_id=os.getenv("LINKEDIN_CLIENT_ID"),
    client_secret=os.getenv("LINKEDIN_CLIENT_SECRET"),
    access_token_url='https://www.linkedin.com/oauth/v2/accessToken',
    authorize_url='https://www.linkedin.com/oauth/v2/authorization',
    api_base_url='https://api.linkedin.com/v2/',
    client_kwargs={'scope': 'r_liteprofile r_emailaddress'},
)

# --- Configuration ---
DB_PATH = "/tmp/lunchsignal.db" if os.environ.get('VERCEL') else os.getenv("DATABASE_URL", "lunchsignal.db")
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel('models/gemini-flash-latest')

# --- Templates ---
current_dir = os.path.dirname(os.path.abspath(__file__))
templates = Jinja2Templates(directory=os.path.join(current_dir, "templates"))

# --- Database Logic ---
async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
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
        await db.execute('''
            CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                signal_id INTEGER NOT NULL,
                joiner_social_id TEXT NOT NULL,
                joiner_provider TEXT NOT NULL,
                joiner_name TEXT NOT NULL,
                joiner_photo TEXT NOT NULL,
                status TEXT DEFAULT 'pending', -- pending, accepted, denied
                safety_code TEXT,
                host_confirmed BOOLEAN DEFAULT 0,
                joiner_confirmed BOOLEAN DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (signal_id) REFERENCES signals (id)
            )
        ''')
        await db.commit()

        # --- Autonomous Production Seeding ---
        async with db.execute('SELECT COUNT(*) FROM signals') as cursor:
            count = await cursor.fetchone()
            if count[0] == 0:
                print("DEBUG: Seeding Production Database...")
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


# --- Auth Routes ---
@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(request=request, name="login_gate.html", context={})

@app.get("/login/{provider}")
async def login(provider: str, request: Request):
    redirect_uri = request.url_for('auth', provider=provider)
    return await getattr(oauth, provider).authorize_redirect(request, str(redirect_uri))

@app.get("/auth/{provider}")
async def auth(provider: str, request: Request):
    client = getattr(oauth, provider)
    token = await client.authorize_access_token(request)
    
    if provider == 'google':
        user_data = token.get('userinfo')
        social_id = user_data['sub']
        name = user_data['name']
        photo = user_data['picture']
        handle = user_data['email'].split('@')[0]
    elif provider == 'facebook':
        resp = await client.get('me?fields=id,name,email,picture', token=token)
        user_data = resp.json()
        social_id = user_data['id']
        name = user_data['name']
        photo = user_data['picture']['data']['url']
        handle = user_data.get('email', social_id).split('@')[0]
    elif provider == 'linkedin':
        resp = await client.get('me', token=token)
        user_data = resp.json()
        social_id = user_data['id']
        name = f"{user_data['localizedFirstName']} {user_data['localizedLastName']}"
        photo = "https://via.placeholder.com/150"
        handle = social_id

    request.session['user'] = {
        'id': str(social_id),
        'provider': provider,
        'handle': handle,
        'name': name,
        'photo': photo
    }
    return RedirectResponse(url='/')

@app.get("/logout")
async def logout(request: Request):
    request.session.pop('user', None)
    return RedirectResponse(url='/')

# --- Main Routes ---
@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    await init_db()
    user = request.session.get('user')
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute('SELECT * FROM signals ORDER BY boosted DESC, created_at DESC LIMIT 50') as cursor:
            rows = await cursor.fetchall()
            signals = [dict(row) for row in rows]
            
        my_signals = []
        my_requests = []
        requested_signal_ids = []
        if user:
            async with db.execute('SELECT id FROM signals WHERE user_social_id = ? AND user_provider = ?', (user['id'], user['provider'])) as cursor:
                my_signals = [row[0] for row in await cursor.fetchall()]
            async with db.execute('SELECT id, signal_id FROM requests WHERE joiner_social_id = ? AND joiner_provider = ?', (user['id'], user['provider'])) as cursor:
                rows = await cursor.fetchall()
                my_requests = [dict(row) for row in rows]
                requested_signal_ids = [row[1] for row in rows]

    return templates.TemplateResponse(
        request=request, 
        name="index.html", 
        context={
            "signals": signals, 
            "user": user, 
            "my_signals": my_signals, 
            "my_requests": my_requests,
            "requested_signal_ids": requested_signal_ids
        }
    )

@app.post("/cancel-request/{signal_id}")
async def cancel_request(request: Request, signal_id: int):
    user = request.session.get('user')
    if not user: raise HTTPException(status_code=401)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('DELETE FROM requests WHERE signal_id = ? AND joiner_social_id = ? AND joiner_provider = ?', 
                         (signal_id, user['id'], user['provider']))
        await db.commit()
    return RedirectResponse(url="/", status_code=303)

@app.post("/delete-signal/{signal_id}")
async def delete_signal(request: Request, signal_id: int):
    user = request.session.get('user')
    if not user: raise HTTPException(status_code=401)
    async with aiosqlite.connect(DB_PATH) as db:
        # Verify ownership
        async with db.execute('SELECT user_social_id FROM signals WHERE id = ?', (signal_id,)) as cursor:
            row = await cursor.fetchone()
            if not row or str(row[0]) != user['id']: raise HTTPException(status_code=403)
        await db.execute('DELETE FROM signals WHERE id = ?', (signal_id,))
        await db.execute('DELETE FROM requests WHERE signal_id = ?', (signal_id,))
        await db.commit()
    return RedirectResponse(url="/", status_code=303)

@app.post("/signal")
async def post_signal(request: Request, topic: str = Form(...), vibe: str = Form(...), location: str = Form(...), time: str = Form(...)):
    user = request.session.get('user')
    if not user: raise HTTPException(status_code=401)
    
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            'INSERT INTO signals (topic, vibe, location, time, user_social_id, user_provider, user_handle, user_photo) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            (topic, vibe, location, time, user['id'], user['provider'], user['handle'], user['photo'])
        )
        signal_id = cursor.lastrowid
        await db.commit()
    return templates.TemplateResponse(request=request, name="signal_success.html", context={"signal_id": signal_id})

@app.get("/join/{signal_id}", response_class=HTMLResponse)
async def join_quest(request: Request, signal_id: int):
    user = request.session.get('user')
    if not user: return templates.TemplateResponse(request=request, name="login_gate.html", context={})
    
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            'INSERT INTO requests (signal_id, joiner_social_id, joiner_provider, joiner_name, joiner_photo) VALUES (?, ?, ?, ?, ?)',
            (signal_id, user['id'], user['provider'], user['name'], user['photo'])
        )
        request_id = cursor.lastrowid
        await db.commit()
    return templates.TemplateResponse(request=request, name="request_sent.html", context={"name": user['name'], "request_id": request_id})

@app.get("/dashboard/{signal_id}", response_class=HTMLResponse)
async def host_dashboard(request: Request, signal_id: int):
    user = request.session.get('user')
    if not user: return RedirectResponse(url='/')
    
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute('SELECT user_social_id, user_provider FROM signals WHERE id = ?', (signal_id,)) as cursor:
            row = await cursor.fetchone()
            if not row or str(row[0]) != user['id'] or row[1] != user['provider']: raise HTTPException(status_code=403)
            
        async with db.execute('SELECT * FROM requests WHERE signal_id = ?', (signal_id,)) as cursor:
            rows = await cursor.fetchall()
            requests = [dict(row) for row in rows]
            
    return templates.TemplateResponse(request=request, name="dashboard.html", context={"signal_id": signal_id, "requests": requests, "user": user})

@app.post("/approve/{request_id}")
async def approve_request(request: Request, request_id: int, signal_id: int = Form(...)):
    user = request.session.get('user')
    if not user: raise HTTPException(status_code=401)
    
    safety_code = str(random.randint(1000, 9999))
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('UPDATE requests SET status = ?, safety_code = ? WHERE id = ?', ('accepted', safety_code, request_id))
        await db.execute('UPDATE signals SET matched_at = CURRENT_TIMESTAMP WHERE id = ?', (signal_id,))
        await db.commit()
    return RedirectResponse(url=f"/dashboard/{signal_id}", status_code=303)

@app.get("/status/{request_id}", response_class=HTMLResponse)
async def request_status(request: Request, request_id: int):
    user = request.session.get('user')
    if not user: return RedirectResponse(url='/')
    
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute('''
            SELECT r.*, s.topic, s.location, s.time, s.user_handle 
            FROM requests r 
            JOIN signals s ON r.signal_id = s.id 
            WHERE r.id = ? AND r.joiner_social_id = ? AND r.joiner_provider = ?
        ''', (request_id, user['id'], user['provider'])) as cursor:
            row = await cursor.fetchone()
            if not row: return HTMLResponse("Not found", 404)
            data = dict(row)
    
    if data['status'] == 'accepted':
        return await match(request, data['signal_id'])
    return templates.TemplateResponse(request=request, name="status.html", context={"request_data": data, "user": user})

@app.post("/confirm-meet/{request_id}")
async def confirm_meet(request: Request, request_id: int, signal_id: int = Form(...), role: str = Form(...)):
    user = request.session.get('user')
    if not user: raise HTTPException(status_code=401)
    
    async with aiosqlite.connect(DB_PATH) as db:
        if role == 'host':
            await db.execute('UPDATE requests SET host_confirmed = 1 WHERE id = ?', (request_id,))
        else:
            await db.execute('UPDATE requests SET joiner_confirmed = 1 WHERE id = ?', (request_id,))
        
        # Check if both confirmed
        async with db.execute('SELECT host_confirmed, joiner_confirmed FROM requests WHERE id = ?', (request_id,)) as cursor:
            row = await cursor.fetchone()
            if row and row[0] and row[1]:
                # Both confirmed! Reset matched_at to now for the 30-min delete rule
                await db.execute('UPDATE signals SET matched_at = CURRENT_TIMESTAMP WHERE id = ?', (signal_id,))
        
        await db.commit()
    return RedirectResponse(url=f"/status/{request_id}" if role == 'joiner' else f"/dashboard/{signal_id}", status_code=303)

@app.get("/match/{signal_id}", response_class=HTMLResponse)
async def match(request: Request, signal_id: int):
    user = request.session.get('user')
    if not user: return RedirectResponse(url='/')
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute('SELECT * FROM signals WHERE id = ?', (signal_id,)) as cursor:
            row = await cursor.fetchone()
            if not row: return HTMLResponse("Not found", 404)
            signal = dict(row)
    
    prompt = f"Generate a funny icebreaker for lunch about: {signal['topic']}. Keep it 2 sentences."
    try:
        response = model.generate_content(prompt)
        icebreaker = response.text
    except:
        icebreaker = "Discuss why lunch is the best meal!"
    return templates.TemplateResponse(request=request, name="match.html", context={"signal": signal, "icebreaker": icebreaker, "user": user})

@app.post("/boost/{signal_id}")
async def boost_signal(request: Request, signal_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('UPDATE signals SET boosted = 1 WHERE id = ?', (signal_id,))
        await db.commit()
    return RedirectResponse(url="/", status_code=303)

@app.get("/health")
async def health():
    return {"status": "ok", "db": DB_PATH}

# --- Error Handlers ---
@app.exception_handler(404)
async def not_found_exception_handler(request: Request, exc: HTTPException):
    return templates.TemplateResponse(
        request=request, 
        name="404.html", 
        context={},
        status_code=404
    )

if __name__ == "__main__":
    port = int(os.getenv("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
