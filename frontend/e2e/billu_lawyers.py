"""
Browser test of Billu (chat + floating button) and the lawyers page, on a phone and a desktop.

Needs the backend running with LLM_PROVIDER=fake (it then loads eight FICTIONAL demo lawyers by itself) and the frontend (npm run dev).
    pip install playwright
    playwright install chromium
    python e2e/billu_lawyers.py                       # http://localhost:5173
    python e2e/billu_lawyers.py http://localhost:4173
Fails (non-zero exit) on any console error or failed step. (Voice is not tested here: headless Chromium has no speech engine.)
"""
import random, re, sys
from playwright.sync_api import sync_playwright, expect

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5173").rstrip("/")


def run(browser, viewport, label):
    errors = []
    ctx = browser.new_context(viewport=viewport)
    ctx.add_init_script("try { localStorage.setItem('lang','en') } catch (e) {}")
    page = ctx.new_page()
    page.on("console", lambda m: m.type == "error" and "ERR_NAME_NOT_RESOLVED" not in m.text and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))

    email = f"e2e{random.randint(10**6, 10**7)}@example.com"
    page.goto(f"{BASE}/signup")
    page.locator("input[autocomplete='name']").fill("E2E Tester")
    page.locator("input[type='email']").fill(email)
    page.locator("input[autocomplete='new-password']").fill("Passw0rd!long")
    page.locator(".auth-submit").click()
    page.wait_for_url("**/app/**")

    # Billu in the chat
    page.goto(f"{BASE}/app/chat")
    expect(page.locator(".chat-mascot svg.mascot")).to_be_visible()
    page.locator("textarea").fill("What can I do if a shop charges more than the MRP?")
    page.locator(".send-button").click()
    page.wait_for_selector(".message-row.assistant .billu-avatar", timeout=60000)

    # the floating button on another page sends a question to the chat
    page.goto(f"{BASE}/app/cases")
    page.locator(".billu-fab").click()
    expect(page.locator(".billu-panel")).to_be_visible()
    page.locator(".billu-ask input").fill("How do I file an RTI application?")
    page.locator(".billu-ask button").click()
    page.wait_for_url("**/app/chat**")
    page.wait_for_selector(".message-row.user", timeout=15000)

    # the lawyers page
    page.goto(f"{BASE}/app/lawyers")
    page.wait_for_selector(".lawyer-card", timeout=30000)
    expect(page.locator(".help-card").first).to_be_visible()
    page.locator(".filter-grid select").nth(0).select_option("consumer")
    page.locator(".lawyer-filters button[type=submit]").click()
    page.wait_for_function("document.querySelectorAll('.lawyer-card').length > 0")
    page.locator(".lawyer-card").first.get_by_role("button").click()
    expect(page.locator(".lawyer-panel")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator(".lawyer-panel")).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "horizontal overflow"

    ctx.close()
    assert not errors, f"{label}: console errors: {errors}"
    print(f"OK  {label}")


with sync_playwright() as p:
    browser = p.chromium.launch()
    run(browser, {"width": 1280, "height": 900}, "desktop")
    run(browser, {"width": 390, "height": 844}, "phone 390px")
    browser.close()
