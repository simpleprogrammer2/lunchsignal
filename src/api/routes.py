from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
try:
    from core.database import add_signal, get_active_signals, add_request, get_requests_for_signal, update_request_status
    from core.icebreaker import IcebreakerEngine
except ImportError:
    from src.core.database import add_signal, get_active_signals, add_request, get_requests_for_signal, update_request_status
    from src.core.icebreaker import IcebreakerEngine
import os
import random

router = APIRouter()
# Handle template directory for Vercel
current_dir = os.path.dirname(os.path.abspath(__file__))
# templates are in src/templates, routes.py is in src/api/
# so go up one from api/ then into templates/
templates_dir = os.path.join(os.path.dirname(current_dir), "templates")
print(f"DEBUG: Templates Directory: {templates_dir}")
templates = Jinja2Templates(directory=templates_dir)
engine = IcebreakerEngine()

@router.get("/", response_class=HTMLResponse)
async def home(request: Request):
    signals = await get_active_signals()
    return templates.TemplateResponse("index.html", {"request": request, "signals": signals})

@router.post("/signal")
async def post_signal(topic: str = Form(...), vibe: str = Form(...), location: str = Form(...), time: str = Form(...), handle: str = Form(...), photo: str = Form("https://via.placeholder.com/150")):
    await add_signal(topic, vibe, location, time, handle, photo)
    return RedirectResponse(url="/", status_code=303)

@router.get("/join/{signal_id}", response_class=HTMLResponse)
async def join_form(request: Request, signal_id: int):
    return templates.TemplateResponse("join_request.html", {"request": request, "signal_id": signal_id})

@router.post("/join/{signal_id}")
async def submit_join_request(request: Request, signal_id: int, name: str = Form(...), photo: str = Form(...)):
    from src.core.database import add_request
    await add_request(signal_id, name, photo)
    return templates.TemplateResponse("request_sent.html", {"request": request, "name": name})

@router.get("/dashboard/{signal_id}", response_class=HTMLResponse)
async def host_dashboard(request: Request, signal_id: int):
    from src.core.database import get_requests_for_signal
    requests = await get_requests_for_signal(signal_id)
    return templates.TemplateResponse("dashboard.html", {"request": request, "signal_id": signal_id, "requests": requests})

@router.post("/approve/{request_id}")
async def approve_request(request_id: int, signal_id: int = Form(...)):
    from src.core.database import update_request_status
    safety_code = str(random.randint(1000, 9999))
    await update_request_status(request_id, 'accepted', safety_code)
    return RedirectResponse(url=f"/dashboard/{signal_id}", status_code=303)

@router.post("/deny/{request_id}")
async def deny_request(request_id: int, signal_id: int = Form(...)):
    from src.core.database import update_request_status
    await update_request_status(request_id, 'denied')
    return RedirectResponse(url=f"/dashboard/{signal_id}", status_code=303)

@router.get("/match/{signal_id}", response_class=HTMLResponse)
async def match(request: Request, signal_id: int):
    signals = await get_active_signals()
    target = next((s for s in signals if s['id'] == signal_id), None)
    if not target: return HTMLResponse("Not found", 404)
    
    icebreaker = await engine.generate_icebreaker(target['topic'])
    return templates.TemplateResponse("match.html", {"request": request, "signal": target, "icebreaker": icebreaker})

@router.post("/boost/{signal_id}")
async def boost_signal(signal_id: int):
    # In a real production app, this would integrate with Stripe/PayPal.
    # For this high-speed skeleton, we mark it as boosted in our DB.
    async with aiosqlite.connect(os.getenv("DATABASE_URL", "lunchsignal.db")) as db:
        await db.execute('UPDATE signals SET boosted = 1 WHERE id = ?', (signal_id,))
        await db.commit()
    return RedirectResponse(url="/", status_code=303)
