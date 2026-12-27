"""Synthetic browser proof against a loopback-only dev app and fixture API."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

OUTPUT = Path("decision-register-browser-proof")
OUTPUT.mkdir(exist_ok=True)
TICKET = "8ac4a494-0712-41bb-919c-2525199a4bc3"
RID = "ab2f626c-e68a-4117-b040-52205740bb61"
REV = "a" * 64
QUESTION = "Can the release proceed after independent assurance?"
REQUEST = dict(id=TICKET, workspace_id="fixture", source_id="source", source_revision=REV,
               row_version=3, question=QUESTION, reply_summary="Independent checks are still pending.",
               state="CLOSED_REVIEWED", owner_label="Release team", due_date="2027-01-12")
WORKSPACE = dict(id="fixture", name="Synthetic release workspace", description="Fixture only")


def check(browser, width):
    context = browser.new_context(viewport={"width": width, "height": 900}, reduced_motion="reduce")
    page = context.new_page()
    records, posted, errors = [], [], []
    page.on("pageerror", lambda error: errors.append(str(error)))

    def handle(route):
        request = route.request
        url = request.url
        if not url.startswith("http://localhost:4173") and not url.startswith("http://localhost:8000"):
            route.abort()
            return
        if not url.startswith("http://localhost:8000"):
            route.continue_()
            return
        path = url.split("http://localhost:8000", 1)[1].split("?", 1)[0]
        headers = {"Access-Control-Allow-Origin": "http://localhost:4173", "Access-Control-Allow-Headers": "*", "Access-Control-Allow-Methods": "GET,POST,OPTIONS"}
        if request.method == "OPTIONS":
            route.fulfill(status=204, headers=headers)
            return
        status = 200
        if path == "/health":
            data = {"status": "ok"}
        elif path == "/api/me/storage":
            data = {"durable": False, "storage_backend": "sqlite"}
        elif path == "/api/workspaces":
            data = [WORKSPACE]
        elif path.endswith("/evidence-requests"):
            data = {"requests": [REQUEST], "durable": False, "limit": 50}
        elif path.endswith("/decisions/review/" + TICKET):
            data = REQUEST
        elif path.endswith("/decisions/" + RID):
            data = {**records[0], "freshness": "revisit_required"}
        elif path.endswith("/decisions") and request.method == "POST":
            payload = request.post_data_json
            posted.append(payload)
            assert payload["ticket_id"] == TICKET and payload["expected_revision"] == REV
            assert payload["expected_request_version"] == 3 and payload["confirmed"] is True
            data = {**payload, "id": RID, "source_revision": REV, "request_version": 3}
            records.append(data)
        elif path.endswith("/decisions"):
            data = {"records": records, "durable": False, "limit": 50}
        elif path.endswith("/documents") or path.endswith("/timeline") or path.endswith("/rules"):
            data = []
        elif path.endswith("/discoveries"):
            data = {"discoveries": []}
        elif path.endswith("/graph"):
            data = {"nodes": [], "edges": [], "stats": {}}
        else:
            data = {}
        route.fulfill(status=status, headers=headers, content_type="application/json", body=json.dumps(data))

    page.route("**/*", handle)
    page.goto("http://localhost:4173/documents")
    register = page.get_by_role("region", name="Decision register")
    expect(register.get_by_role("heading", name="Decision register")).to_be_visible()
    register.get_by_label("Closed evidence review").select_option(TICKET)
    register.get_by_role("button", name="Check evidence revision").click()
    expect(register.get_by_text("Independent checks are still pending.")).to_be_visible()
    register.get_by_label("Hold", exact=True).check()
    register.get_by_label("Rationale").fill("Await an independent assurance review.")
    register.get_by_label("Next action").fill("Request confirmation from the release team.")
    register.get_by_label("Responsible team").fill("Release team")
    register.get_by_label("Review date").fill("2027-01-15")
    register.get_by_role("button", name="Review decision").click()
    expect(register.get_by_role("heading", name="Confirm hold")).to_be_visible()
    assert not posted
    register.screenshot(path=str(OUTPUT / f"{width}-confirm.png"))
    register.get_by_role("button", name="Cancel", exact=True).click()
    assert not posted
    register.get_by_role("button", name="Review decision").click()
    register.get_by_role("button", name="Confirm & record").click()
    expect(register.get_by_role("status")).to_contain_text("Human decision recorded")
    assert len(posted) == 1 and posted[0]["outcome"] == "HOLD"
    register.get_by_role("button", name="Hold Request confirmation", exact=False).click()
    expect(register.get_by_text("New evidence review required", exact=False)).to_be_visible()
    register.screenshot(path=str(OUTPUT / f"{width}-record.png"))
    assert register.evaluate("(e)=>e.scrollWidth<=e.clientWidth")
    assert not errors, errors
    context.close()


with sync_playwright() as p:
    browser = p.chromium.launch()
    for width in (1440, 390):
        check(browser, width)
    browser.close()
print("Synthetic browser decision review/confirm/cancel/record/freshness passed at 1440 and 390.")
