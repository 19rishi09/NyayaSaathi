"""
Browser test of the Cases flow (desktop, then a 390 px phone).

Needs: the backend running with LLM_PROVIDER=fake, and the frontend (npm run dev).
    pip install playwright pillow
    playwright install chromium
    python e2e/case_flow.py                      # http://localhost:5173
    python e2e/case_flow.py http://localhost:4173 # e.g. the production preview
It fails (non-zero exit) on any console error or failed step.
"""
import io, random, sys
from playwright.sync_api import sync_playwright, expect
from PIL import Image, ImageDraw

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5173").rstrip("/")
PROBLEM = ("I bought a packet of biscuits from a local shop. The MRP printed on the packet "
           "is Rs 30 but the shopkeeper charged me Rs 40 and refused to correct the bill.")


def sample_image(lines):
    img = Image.new("RGB", (640, 420), "white")
    d = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        d.text((30, 30 + i * 36), line, fill="black")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


BILL = sample_image(["SAMPLE STORE (synthetic)", "Biscuits x1   Rs 40", "Total Rs 40"])
LABEL = sample_image(["BISCUITS (synthetic label)", "MRP Rs 30 incl. taxes"])


def run_flow(browser, viewport, label):
    errors = []
    ctx = browser.new_context(viewport=viewport)
    ctx.add_init_script("try { localStorage.setItem('lang','en') } catch (e) {}")
    page = ctx.new_page()
    # Google Fonts cannot load without internet: that is not an app error
    page.on("console", lambda m: m.type == "error" and "ERR_NAME_NOT_RESOLVED" not in m.text and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))

    # sign up
    email = f"e2e{random.randint(10**6, 10**7)}@example.com"
    page.goto(f"{BASE}/signup")
    page.locator("input[autocomplete='name']").fill("E2E Tester")
    page.locator("input[type='email']").fill(email)
    page.locator("input[autocomplete='new-password']").fill("Passw0rd!long")
    page.locator(".auth-submit").click()
    page.wait_for_url("**/app/**")

    # 1 Describe
    page.goto(f"{BASE}/app/cases/new")
    page.locator(".case-textarea").fill(PROBLEM)
    page.get_by_role("button", name="Start my case").click()
    page.wait_for_url("**/app/cases/*")
    expect(page.get_by_text("What we understood")).to_be_visible()
    inputs = page.locator(".question-card input")
    if inputs.count():
        inputs.first.fill("2026-11-10" if inputs.first.get_attribute("type") == "date" else "40")
        page.get_by_role("button", name="Save my answers").click()
    page.get_by_role("button", name="Continue to proof").click()

    # 2 Proof
    expect(page.get_by_text("Add your proof")).to_be_visible()
    page.set_input_files("input[type='file']", [
        {"name": "bill.png", "mimeType": "image/png", "buffer": BILL},
        {"name": "label.png", "mimeType": "image/png", "buffer": LABEL},
    ])
    expect(page.locator(".evidence-card")).to_have_count(2, timeout=60000)
    page.get_by_role("button", name="Continue to analysis").click()

    # 3 Analysis
    page.get_by_role("button", name="Analyse my case").click()
    expect(page.get_by_text("Laws that apply")).to_be_visible(timeout=90000)
    expect(page.locator(".law-card").first).to_be_visible()
    expect(page.locator(".verify-row").first).to_be_visible()
    expect(page.get_by_text("Where to file")).to_be_visible()
    page.locator(".citation-chip").first.click()
    expect(page.locator(".citation-panel")).to_be_visible()
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Continue to draft and filing").click()

    # reload keeps the step and the case
    page.reload()
    expect(page.get_by_text("Recommended documents")).to_be_visible()

    # 4 Draft and file
    page.get_by_role("button", name="Create draft").first.click()
    if page.locator(".fill-form").count():
        page.locator(".fill-form button[type='submit']").click()
    page.wait_for_url("**/app/drafts/*")
    expect(page.locator(".paper-editor")).to_be_visible()
    # the print view carries the annexures
    page.emulate_media(media="print")
    expect(page.locator(".print-annexure")).to_have_count(2)
    page.emulate_media(media="screen")

    # back to the case, tick a filing step
    page.go_back()
    page.locator(".checklist button").first.click()
    expect(page.locator(".checklist button.checked")).to_have_count(1)

    ctx.close()
    assert not errors, f"{label}: console errors: {errors}"
    print(f"OK  {label}")


with sync_playwright() as p:
    browser = p.chromium.launch()
    run_flow(browser, {"width": 1280, "height": 900}, "desktop")
    run_flow(browser, {"width": 390, "height": 844}, "phone 390px")
    browser.close()
