"""Verify browser pinch protection with mobile Chromium touch input."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import Request, urlopen

from playwright.sync_api import Browser, CDPSession, Locator, Page, expect, sync_playwright


VIEWPORT = {"width": 390, "height": 844}
CARD_GRID = "#cardsGrid"
DRAW = "#checkBtn"


def mobile_page(browser: Browser, url: str) -> tuple[Page, str]:
    page = browser.new_page(viewport=VIEWPORT, device_scale_factor=2, is_mobile=True, has_touch=True)
    response = page.goto(url, wait_until="domcontentloaded")
    assert response and response.ok, url
    html_hash = sha256(response.body()).hexdigest()
    expect(page.locator(CARD_GRID).locator("button")).to_have_count(5)
    expect(page.locator(DRAW)).to_have_text("DRAW")
    return page, html_hash


def touch(client: CDPSession, event: str, *points: tuple[int, float, float]) -> None:
    client.send("Input.dispatchTouchEvent", {
        "type": event,
        "touchPoints": [{"id": i, "x": x, "y": y} for i, x, y in points],
    })


def center(target: Locator) -> tuple[float, float]:
    box = target.bounding_box()
    assert box, "Touch target must be visible"
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def two_finger_gesture(client: CDPSession, target: Locator, outward: bool, *, touch_y: float | None = None) -> None:
    x, y = center(target)
    if touch_y is not None:
        y = touch_y
    widths = list(range(28, 116, 4))
    if not outward:
        widths.reverse()
    touch(client, "touchStart", (0, x - widths[0], y))
    touch(client, "touchStart", (0, x - widths[0], y), (1, x + widths[0], y))
    for half in widths[1:]:
        touch(client, "touchMove", (0, x - half, y), (1, x + half, y))
    touch(client, "touchEnd")


def geometry(page: Page, selector: str) -> dict:
    return page.evaluate("""selector => {
      const {scale, width, height, offsetTop, offsetLeft} = visualViewport;
      const box = document.querySelector(selector).getBoundingClientRect();
      return { scale, width, height, offsetTop, offsetLeft, scrollX, scrollY, layoutWidth: innerWidth,
               target: [box.x, box.y, box.width, box.height],
               nestedScroll: document.querySelector(selector).scrollTop };
    }""", selector)


def settle(page: Page) -> None:
    page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")


def assert_no_zoom(page: Page, client: CDPSession, selector: str, *, touch_y: float | None = None) -> dict:
    target = page.locator(selector)
    expect(target).to_be_in_viewport()
    before = geometry(page, selector)
    assert before["scale"] == 1, before
    for outward in (True, False):
        two_finger_gesture(client, target, outward, touch_y=touch_y)
        settle(page)
        after = geometry(page, selector)
        assert after == before, (selector, "spread" if outward else "pinch", before, after)
    print(f"PASS Chromium spread and pinch keep {selector} fixed", flush=True)
    return before


def assert_blank_pinch_and_card_swipe(page: Page, client: CDPSession) -> dict:
    row = page.locator(CARD_GRID)
    cards = row.get_by_role("button")
    box = row.bounding_box()
    assert box and box["y"] > 20
    blank_y = box["y"] - 18
    assert page.evaluate("""([x, y]) => [x - 112, x - 28, x + 28, x + 112].every(
        column => !document.elementFromPoint(column, y)?.closest('#cardsGrid, button, a, input, select')
    )""", [box["x"] + box["width"] / 2, blank_y]), "The pinch must begin outside any card or control"
    cards.first.tap()
    before = assert_no_zoom(page, client, CARD_GRID, touch_y=blank_y)
    expect(cards.first).to_have_attribute("aria-pressed", "true")
    expect(row.locator(".held")).to_have_count(1)
    print("PASS Chromium pinch away from the row leaves existing holds alone", flush=True)
    cards.first.tap()
    expect(row.locator(".held")).to_have_count(0)

    first, last = center(cards.first), center(cards.last)
    third, fourth = center(cards.nth(2)), center(cards.nth(3))
    for expected in (5, 0):
        touch(client, "touchStart", (0, *first), (1, *last))
        touch(client, "touchMove", (0, *third), (1, *fourth))
        touch(client, "touchEnd")
        settle(page)
        expect(row.locator(".held")).to_have_count(expected)
        expect(page.locator(DRAW)).to_have_text("DRAW")
        assert geometry(page, CARD_GRID) == before
    print("PASS Chromium two-finger card strokes hold and release with fixed viewport geometry", flush=True)
    return before


def assert_native_scroll(page: Page, client: CDPSession, selector: str) -> None:
    box = page.locator(selector).bounding_box()
    assert box, selector
    x = box["x"] + box["width"] * 0.65
    y = min(box["y"] + box["height"] - 45, VIEWPORT["height"] - 50)
    touch(client, "touchStart", (0, x, y))
    for dy in range(10, 140, 10):
        touch(client, "touchMove", (0, x, y - dy))
    touch(client, "touchEnd")
    page.wait_for_function("selector => document.querySelector(selector).scrollTop > 30", arg=selector)
    print(f"PASS Chromium one-finger touch scrolls {selector}", flush=True)


def holds(page: Page, client: CDPSession | None = None) -> None:
    cards = page.locator(CARD_GRID).locator("button")
    first, third = cards.nth(0), cards.nth(2)
    if client is None:
        first.tap()
        third.tap()
    else:
        start = (0, *center(first))
        touch(client, "touchStart", start)
        touch(client, "touchStart", start, (1, *center(third)))
        touch(client, "touchEnd")
    expect(first).to_have_attribute("aria-pressed", "true")
    expect(third).to_have_attribute("aria-pressed", "true")
    expect(page.locator(f"{CARD_GRID} .held")).to_have_count(2)
    expect(page.locator(DRAW)).to_have_text("DRAW")


def baseline(browser: Browser, url: str, evidence: Path) -> dict:
    page, html_hash = mobile_page(browser, url)
    try:
        before = geometry(page, CARD_GRID)
        page.screenshot(path=evidence / "baseline-before-spread.png")
        client = page.context.new_cdp_session(page)
        two_finger_gesture(client, page.locator(CARD_GRID), True)
        page.wait_for_function("visualViewport.scale > 1.2")
        after = geometry(page, CARD_GRID)
        page.screenshot(path=evidence / "baseline-after-spread.png")
        print(f"PASS old release zooms on actual touch spread ({before['scale']} → {after['scale']})", flush=True)
        return {"htmlSha256": html_hash, "before": before, "after": after}
    finally:
        page.context.close()


def reload_upgrade(browser: Browser, old_url: str, new_url: str, evidence: Path) -> dict:
    with urlopen(Request(old_url, headers={"Cache-Control": "no-cache"}), timeout=15) as response:
        old_html = response.read()
    with urlopen(Request(new_url, headers={"Cache-Control": "no-cache"}), timeout=15) as response:
        new_html = response.read()

    url = "https://vp-hold-pinch-upgrade.test/"
    served_html = old_html
    page = browser.new_page(viewport=VIEWPORT, device_scale_factor=2, is_mobile=True, has_touch=True)
    try:
        page.route(url, lambda route: route.fulfill(body=served_html, content_type="text/html"))
        response = page.goto(url, wait_until="domcontentloaded")
        assert response and response.body() == old_html
        expect(page.locator(DRAW)).to_have_text("DRAW")
        client = page.context.new_cdp_session(page)
        two_finger_gesture(client, page.locator(CARD_GRID), True)
        page.wait_for_function("visualViewport.scale > 1.2")
        before = geometry(page, CARD_GRID)
        page.screenshot(path=evidence / "upgrade-old-tab-zoomed.png")

        served_html = new_html
        response = page.reload(wait_until="domcontentloaded")
        assert response and response.body() == new_html and page.url == url
        expect(page.locator(DRAW)).to_be_in_viewport(ratio=1)
        settle(page)
        after = geometry(page, CARD_GRID)
        assert after["scale"] == 1 and after["width"] == before["layoutWidth"], (before, after)
        page.screenshot(path=evidence / "upgrade-same-tab-reset.png")
        print(f"PASS reloading the same origin restores the full playfield ({before['scale']} → {after['scale']})", flush=True)
        return {"oldHtmlSha256": sha256(old_html).hexdigest(), "newHtmlSha256": sha256(new_html).hexdigest(),
                "before": before, "after": after}
    finally:
        page.context.close()


def chromium_candidate(browser: Browser, url: str, evidence: Path) -> dict:
    page, html_hash = mobile_page(browser, url)
    try:
        client = page.context.new_cdp_session(page)
        page.screenshot(path=evidence / "candidate-before-pinch.png")
        findings = {"cards": assert_blank_pinch_and_card_swipe(page, client)}
        page.screenshot(path=evidence / "candidate-after-pinch.png")
        holds(page, client)
        print("PASS Chromium both simultaneous native touch holds register", flush=True)

        page.get_by_role("button", name="MENU", exact=True).tap()
        findings["settings"] = assert_no_zoom(page, client, "#settingsPanel")
        assert_native_scroll(page, client, "#settingsPanel")
        page.locator("#settingsCloseBtn").tap()

        page.locator(DRAW).tap()
        expect(page.locator(DRAW)).to_have_text("DEAL")
        page.get_by_role("button", name="Show EVs", exact=True).tap()
        expect(page.locator("#evTableBody tr")).to_have_count(32)
        findings["chart"] = assert_no_zoom(page, client, "#evPanelBody")
        assert_native_scroll(page, client, "#evPanelBody")
        page.locator("#evPanelToggle").tap()

        page.get_by_role("button", name="Why?", exact=True).tap()
        findings["why"] = assert_no_zoom(page, client, "#holdExplanation")
        page.get_by_role("button", name="Back to hand", exact=True).tap()
        expect(page.locator(DRAW)).to_have_text("DEAL")
        return {"htmlSha256": html_hash, "pinchAndSpreadFixed": True, "scrollWorks": True,
                "twoFingerHoldWorks": True, "blankPinchPreservesHolds": True,
                "twoFingerSwipeHoldsAndReleases": True, "geometry": findings}
    finally:
        page.context.close()


def webkit_candidate(browser: Browser, url: str) -> dict:
    page, html_hash = mobile_page(browser, url)
    try:
        policies = page.evaluate("""() => Object.fromEntries([
          'html', 'body', '#cardsGrid', '#settingsPanel', '#evPanelBody', '#holdExplanation'
        ].map(selector => [selector, getComputedStyle(document.querySelector(selector)).touchAction]))""")
        pinch_free = {"pan-x pan-y", "pan-y", "pan-x", "none"}
        assert all(policy in pinch_free for policy in policies.values()), policies
        assert page.evaluate("""() => ['gesturestart', 'gesturechange'].every(type =>
          !document.dispatchEvent(new Event(type, {bubbles: true, cancelable: true})))"""), "Safari gesture fallback is inactive"
        holds(page)
        page.get_by_role("button", name="MENU", exact=True).tap()
        page.locator("#settingsCloseBtn").focus()
        page.keyboard.press("PageDown")
        panel = page.locator("#settingsPanel")
        for _ in range(20):
            if panel.evaluate("node => node.scrollTop") > 30:
                break
            page.wait_for_timeout(50)
        assert panel.evaluate("node => node.scrollTop") > 30, "WebKit PageDown did not scroll Settings"
        page.locator("#settingsCloseBtn").tap()
        expect(page.locator(DRAW)).to_have_text("DRAW")
        print("PASS WebKit touch constraints, Safari gesture fallback, single taps, and keyboard scrolling", flush=True)
        return {"htmlSha256": html_hash, "cssTouchPolicies": policies, "keyboardScrollWorks": True,
                "singleTapHoldsWork": True, "safariGestureFallbackPreventsDefault": True}
    finally:
        page.context.close()


def address(value: str) -> str:
    return value if "://" in value else Path(value).resolve().as_uri()


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, help="Zoomable release 1.8.6 HTML file or URL")
    parser.add_argument("--candidate", help="Updated HTML file or URL")
    parser.add_argument("--evidence", required=True, type=Path)
    args = parser.parse_args()
    args.evidence.mkdir(parents=True, exist_ok=True)
    results = {}
    with sync_playwright() as playwright:
        with playwright.chromium.launch() as chromium:
            results["baseline"] = baseline(chromium, address(args.baseline), args.evidence)
            if args.candidate:
                old_url, new_url = address(args.baseline), address(args.candidate)
                results.update(chromium_candidate(chromium, new_url, args.evidence))
                results["sameOriginReload"] = reload_upgrade(chromium, old_url, new_url, args.evidence)
                assert results["sameOriginReload"]["newHtmlSha256"] == results["htmlSha256"], "Upgrade loaded different HTML"
                assert results["sameOriginReload"]["oldHtmlSha256"] == results["baseline"]["htmlSha256"], "Baseline changed during test"
                results["reloadRestoresScale"] = True
        if args.candidate:
            with playwright.webkit.launch() as webkit:
                results["webkit"] = webkit_candidate(webkit, address(args.candidate))
                assert results["webkit"]["htmlSha256"] == results["htmlSha256"], "Test browsers loaded different HTML"
    (args.evidence / "web-pinch-result.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
