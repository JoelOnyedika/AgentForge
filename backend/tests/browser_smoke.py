"""Browser walk-through with a fake model. Run: python tests/browser_smoke.py (needs: pip install playwright && playwright install chromium)"""
import os, subprocess, sys, tempfile, threading, time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "backend"))
work = Path(tempfile.mkdtemp())
os.environ.update(DATABASE_URL=f"sqlite:///{work}/e2e.db", ENCRYPTION_KEY="e" * 40, WEB_ORIGIN="http://localhost:5500", SUPABASE_URL="")
subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT / "backend", check=True, capture_output=True)

import uvicorn
from playwright.sync_api import expect, sync_playwright
from app import providers
from app.main import app

providers._post = lambda *a: {"choices": [{"message": {"content": "Hello from the fake model"}}]}
providers.stream = lambda *a: iter([("Hello from ", 0, 0), ("the fake model", 3, 4)])

class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

web = ThreadingHTTPServer(("localhost", 5500), partial(Quiet, directory=str(ROOT / "web")))
threading.Thread(target=web.serve_forever, daemon=True).start()
server = uvicorn.Server(uvicorn.Config(app, port=8000, log_level="error"))
threading.Thread(target=server.run, daemon=True).start()
while not server.started:
    time.sleep(0.05)

with sync_playwright() as p:
    page = p.chromium.launch().new_page(viewport={"width": 1280, "height": 800})
    page.set_default_timeout(8000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("http://localhost:5500")
    page.fill("#auth [name=email]", "e2e@example.com")
    page.fill("#auth [name=password]", "long-password-1")
    page.click("button[value=register]")
    page.get_by_text("Workspace", exact=True).click()
    page.fill("#newOrg [name=name]", "Demo")
    page.click("#newOrg button")
    expect(page.locator("#org option")).to_have_count(1)
    page.fill("#key [name=api_key]", "fake-key-123")
    page.click("#key button")
    page.get_by_text("+ New agent").click()
    page.fill("#newAgent [name=name]", "Helper")
    page.fill("#newAgent textarea", "Be brief")
    page.click("#newAgent button")
    expect(page.locator("#cards button")).to_have_count(1)
    page.fill("#run textarea", "hi")
    page.click("#run button")
    expect(page.locator(".bubble")).to_have_count(2)
    page.click("#retry")
    expect(page.locator(".bubble")).to_have_count(4)
    page.screenshot(path=str(work / "chat.png"))
    page.click("[data-tab=docs]")
    (work / "note.md").write_text("Refunds take fourteen days")
    page.set_input_files("#doc", str(work / "note.md"))
    expect(page.locator("#docList li")).to_have_count(1)
    page.click("[data-tab=evals]")
    page.fill("#setName", "smoke")
    page.fill("#suite textarea", "say hello | hello")
    page.click("#saveSet")
    expect(page.locator("#sets option")).to_have_count(2)
    page.click("#suite button:not([type=button])")
    expect(page.locator("#report")).to_contain_text("1/1 passed")
    page.click("[data-tab=api]")
    page.click("#apiKey")
    expect(page.locator("#secret")).to_contain_text("af_")
    page.click("[data-tab=team]")
    expect(page.locator("#members li")).to_have_count(1)
    page.reload()
    expect(page.locator("#cards button")).to_have_count(1)
    page.click("[data-tab=config]")
    page.fill("#editAgent textarea", "Be very brief")
    page.click("#editAgent button")
    expect(page.locator("#versions")).to_contain_text("Version 2")
    page.click("[data-tab=team]")
    expect(page.locator("#audit")).to_contain_text("agent.published")
    page.click("[data-tab=config]")
    page.on("dialog", lambda d: d.accept())
    page.click("#archive")
    expect(page.locator("#cards button")).to_have_count(0)
    page.select_option("#archived", index=1)
    expect(page.locator("#cards button")).to_have_count(1)
    page.click("[data-tab=activity]")
    expect(page.locator("#runs details").first).to_be_visible()
    page.set_viewport_size({"width": 390, "height": 800})
    page.screenshot(path=str(work / "mobile.png"))
    page.click("#logout")
    expect(page.locator("#auth")).to_be_visible()
    assert not errors, errors
print("BROWSER SMOKE PASSED", work)
