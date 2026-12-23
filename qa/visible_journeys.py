"""Check primary poker actions from the first visible screen, before scrolling."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Callable

from playwright.sync_api import Browser, Error, Locator, Page, expect, sync_playwright

PORTRAIT = [(320, 488), (360, 640), (390, 844), (412, 915)]
LANDSCAPE = [(568, 320), (844, 390)]
DESKTOP = [(1280, 900)]
DEAL_SEED = """(() => {
  let seed = 94127;
  Math.random = () => {
    seed = (1664525 * seed + 1013904223) >>> 0;
    return seed / 4294967296;
  };
})();"""


def bookend(page: Page, box: Locator) -> tuple[float, float]:
    x, y = box.evaluate("element => [element.getBoundingClientRect().left + scrollX, element.getBoundingClientRect().top + scrollY]")
    return x, y


def card_buttons(page: Page) -> Locator:
    return page.get_by_role("group", name="Dealt 5-card hand").get_by_role("button")


def viewport_tap(page: Page, control: Locator, *, minimum_height: int = 24) -> None:
    expect(control).to_have_count(1)
    expect(control).to_be_visible()
    expect(control).to_be_in_viewport(ratio=1)
    box = control.bounding_box()
    assert box and box["height"] >= minimum_height, f"Target too small: {box}"
    point = {"x": box["x"] + box["width"] / 2, "y": box["y"] + box["height"] / 2}
    assert control.evaluate("(node, p) => node.contains(document.elementFromPoint(p.x, p.y))", point)
    page.touchscreen.tap(point["x"], point["y"])


def open_pays_before_grade(page: Page) -> None:
    expect(page.get_by_role("button", name="Show EVs", exact=True)).to_have_count(0)
    pays = page.get_by_role("button", name="SEE PAYS / EVs", exact=True)
    viewport_tap(page, pays)
    sheet = page.get_by_role("dialog", name="Paytable")
    expect(sheet).to_be_visible()
    expect(sheet.get_by_role("button", name="Hold EVs")).to_be_disabled()
    expect(sheet.get_by_text(re.compile(r"EVs unlock after"))).to_be_visible()
    viewport_tap(page, sheet.get_by_role("button", name="Close", exact=True))


def check_chart(page: Page, opener: Locator, evidence: Path) -> None:
    viewport_tap(page, opener)
    sheet = page.get_by_role("dialog", name=re.compile(r"Exact Hold EVs|Hand B.*Hold EVs"))
    expect(sheet).to_be_visible()
    table = sheet.get_by_role("table")
    expect(table.get_by_role("row")).to_have_count(33)
    page.screenshot(path=evidence)
    region = sheet.get_by_role("region", name="Scrollable paytable and hold values")
    region.focus()
    page.keyboard.press("End")
    expect(table.get_by_role("row").last).to_be_in_viewport()
    viewport_tap(page, sheet.get_by_role("button", name="Close", exact=True))
    expect(opener).to_be_focused()


def trainer_journey(page: Page, evidence: Path) -> None:
    cards = card_buttons(page)
    expect(cards).to_have_count(5)
    start = [bookend(page, card) for card in cards.all()]
    for card in cards.all():
        expect(card).to_be_in_viewport(ratio=1)
        assert card.evaluate("""slot => {
            const image = slot.querySelector('img');
            const {width, height} = image.getBoundingClientRect();
            return image.naturalWidth > 0 &&
                Math.abs(width * image.naturalHeight / image.naturalWidth - height) < 2;
        }"""), "Card art is cropped or distorted"
    draw = page.get_by_role("button", name="DRAW", exact=True)
    expect(draw).to_be_in_viewport(ratio=1)
    open_pays_before_grade(page)
    viewport_tap(page, cards.nth(1))
    viewport_tap(page, cards.nth(3))
    expect(cards.nth(1)).to_have_attribute("aria-pressed", "true")
    expect(cards.nth(3)).to_have_attribute("aria-pressed", "true")
    page.screenshot(path=evidence / "held.png")
    viewport_tap(page, draw, minimum_height=44)
    expect(page.get_by_role("button", name="DEAL", exact=True)).to_be_in_viewport(ratio=1)
    assert [bookend(page, card) for card in cards.all()] == start, "Cards moved between deal and grade"
    page.screenshot(path=evidence / "graded.png")


def review_trainer(page: Page, evidence: Path) -> None:
    show = page.get_by_role("button", name="Show EVs", exact=True)
    check_chart(page, show, evidence / "chart.png")
    page.reload()
    expect(show).to_be_in_viewport(ratio=1)
    expect(page.get_by_role("button", name="DEAL", exact=True)).to_be_visible()
    viewport_tap(page, page.get_by_role("button", name="DEAL", exact=True), minimum_height=44)
    expect(show).to_have_count(0)
    expect(page.get_by_role("button", name="DRAW", exact=True)).to_be_in_viewport(ratio=1)


def quiz_entry(page: Page, evidence: Path, name: str, action: str) -> None:
    viewport_tap(page, page.get_by_role("tab", name="Quiz", exact=True))
    # The quiz pack list is intentionally scrollable. The active hand has a separate first-fold gate.
    page.get_by_role("button", name=re.compile(rf"^{re.escape(name)}")).tap()
    page.screenshot(path=evidence / "quiz-first-screen.png")
    expect(page.get_by_role("button", name=action, exact=True)).to_be_in_viewport(ratio=1)


def pair_gate(page: Page, evidence: Path) -> None:
    quiz_entry(page, evidence, "Single-Discard Flips", "LOCK HAND A")
    locked = page.get_by_role("button", name="LOCK HAND A", exact=True)
    viewport_tap(page, locked, minimum_height=44)
    expect(page.get_by_role("button", name="Show EVs", exact=True)).to_have_count(0)
    expect(page.get_by_role("button", name="Review pair EVs", exact=True)).to_have_count(0)
    open_pays_before_grade(page)
    page.wait_for_timeout(270)
    viewport_tap(page, page.get_by_role("button", name="HAND B", exact=True), minimum_height=44)
    expect(page.get_by_role("button", name="Show EVs", exact=True)).to_have_count(0)
    page.wait_for_timeout(270)
    viewport_tap(page, page.get_by_role("button", name="GRADE PAIR", exact=True), minimum_height=44)
    review = page.get_by_role("button", name="Review pair EVs", exact=True)
    expect(review).to_be_in_viewport(ratio=1)
    chart = page.get_by_role("button", name=re.compile(r"^Show (?:Hand B )?EVs$"))
    check_chart(page, chart, evidence / "pair-chart.png")
    viewport_tap(page, review)
    expect(page.get_by_role("heading", name="Pair comparison")).to_be_focused()
    page.screenshot(path=evidence / "pair-review.png")
    page.get_by_role("button", name="Back to hand", exact=True).tap()
    expect(review).to_be_focused()


def check_why(page: Page, evidence: Path, *, visible_before_scroll: bool) -> None:
    why = page.get_by_role("button", name=re.compile(r"Why\?$"))
    page.screenshot(path=evidence / "before-why.png")
    expect(why).to_have_count(1)
    if not visible_before_scroll:
        # Checker pickers can sit below the result, in the page scroll. This just returns
        # to the published verdict, then checks the visible button without inner scrolling.
        page.get_by_text(re.compile(r"^Best:.*K")).scroll_into_view_if_needed()
    viewport_tap(page, why)
    heading = page.get_by_role("heading", name="Why this hold wins")
    expect(heading).to_be_focused()
    explanation = page.get_by_role("region", name="Why this hold wins")
    expect(explanation.get_by_text(re.compile(r"\+0\.005382 cr/hand"))).to_be_visible()
    expect(explanation).to_contain_text(re.compile(r"wheel", re.IGNORECASE))
    page.screenshot(path=evidence / "why-open.png")
    page.get_by_role("button", name="Back to hand", exact=True).tap()
    expect(why).to_be_focused()


def restore_deal(page: Page, cards: list[str], mask: int, denomination: float = 1) -> None:
    page.wait_for_function("() => Boolean(JSON.parse(localStorage.vp_hold_trainer_state_v1 || '{}').trainerCheckpoint)")
    # Seed a real save checkpoint. Interact through the visible controls after reload.
    page.evaluate("""({cards, mask, denomination}) => {
        const ranks = '23456789TJQKA', suits = 'shdc';
        const saved = JSON.parse(localStorage.vp_hold_trainer_state_v1);
        saved.trainerCheckpoint.hand = cards.map(
            ([rank, suit]) => (ranks.indexOf(rank) << 2) | suits.indexOf(suit));
        saved.trainerCheckpoint.heldMask = mask;
        saved.denom = denomination;
        localStorage.setItem('vp_hold_trainer_state_v1', JSON.stringify(saved));
    }""", {"cards": cards, "mask": mask, "denomination": denomination})
    page.reload()


def trainer_hint(page: Page, evidence: Path, denomination: float) -> None:
    restore_deal(page, ["Ad", "3s", "Kh", "2s", "Tc"], 1, denomination)
    expect(page.get_by_role("button", name="Ace of diamonds held")).to_be_visible()
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    check_why(page, evidence, visible_before_scroll=True)


def royal_hint(page: Page, evidence: Path) -> None:
    restore_deal(page, ["5c", "Jh", "Qh", "Ks", "Ah"], 0)
    why = page.get_by_role("button", name="Why?", exact=True)
    expect(why).to_have_count(0)
    for name in ("Jack of hearts", "Queen of hearts", "Ace of hearts"):
        viewport_tap(page, page.get_by_role("button", name=name, exact=True))
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    expect(page.get_by_text("Correct", exact=True)).to_be_visible()
    expect(page.get_by_text("Best EV $7.10 / hand ($70.95 / 10 plays)", exact=True)).to_be_visible()
    expect(page.get_by_text("3-royal vs 4-Broadway · +4.116559 cr/hand", exact=True)).to_be_in_viewport(ratio=1)
    page.screenshot(path=evidence / "royal-graded.png")
    page.reload()
    viewport_tap(page, why)
    explanation = page.get_by_role("region", name="Why this hold wins")
    expect(explanation).to_contain_text("+4.116559 cr/hand")
    expect(explanation).to_contain_text("10 of hearts and King of hearts make the only royal")
    expect(explanation).to_contain_text("King of spades removes 4 ordinary straight completions")
    expect(explanation).to_contain_text("44 regular flushes")
    expect(explanation).to_contain_text("4 of 47 draws")
    expect(explanation).to_contain_text("keep three to a live royal with an ace over four mixed-suit cards to Broadway")
    page.screenshot(path=evidence / "royal-explanation.png")
    page.get_by_role("button", name="Back to hand", exact=True).tap()
    expect(why).to_be_focused()


def royal_actual_loss(page: Page, evidence: Path) -> None:
    restore_deal(page, ["5c", "Jh", "Qh", "Ks", "Ah"], 0)
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    expect(page.get_by_text("Incorrect", exact=True)).to_be_visible()
    viewport_tap(page, page.get_by_role("button", name="Why?", exact=True))
    explanation = page.get_by_role("region", name="Why this hold wins")
    expect(explanation).to_contain_text("+4.116559 cr/hand")
    expect(explanation).to_contain_text("Your choice (Discard all) gives up 5.556733 credits per hand.")
    expect(explanation).to_contain_text("keep three to a live royal with an ace over four mixed-suit cards to Broadway")
    page.screenshot(path=evidence / "curated-actual-loss.png")


def ordinary_hint(page: Page, evidence: Path) -> None:
    restore_deal(page, ["2s", "4h", "Ah", "Js", "Jc"], 0)
    why = page.get_by_role("button", name="Why?", exact=True)
    expect(why).to_have_count(0)
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    viewport_tap(page, why)
    explanation = page.get_by_role("region", name="Why this hold wins")
    expect(explanation).to_contain_text("Exact comparison")
    expect(explanation).to_contain_text("J♠ J♣ averages")
    expect(explanation).to_contain_text("Discard all averages")
    expect(explanation).to_contain_text("outcomes")
    expect(explanation.get_by_text("Remember", exact=True)).to_be_hidden()
    page.screenshot(path=evidence / "ordinary-explanation.png")


def tied_hint(page: Page, evidence: Path) -> None:
    restore_deal(page, ["As", "3d", "Kh", "6c", "Td"], 0)
    viewport_tap(page, page.get_by_role("button", name="Ace of spades", exact=True))
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    expect(page.get_by_text("Correct", exact=True)).to_be_visible()
    viewport_tap(page, page.get_by_role("button", name="Why?", exact=True))
    explanation = page.get_by_role("region", name="Why this hold wins")
    expect(explanation).to_contain_text("2 holds tie for best")
    exact = f"{86677 / 35673:.6f}"
    expect(explanation).to_contain_text(f"A♠ averages {exact} credits per hand")
    expect(explanation).to_contain_text(f"K♥ averages {exact}")
    page.screenshot(path=evidence / "tied-explanation.png")


def checker_hint(page: Page, evidence: Path) -> None:
    viewport_tap(page, page.get_by_role("tab", name="Checker", exact=True))
    deck = page.get_by_role("group", name="Full deck, pick five cards")
    picks = deck.get_by_role("button")
    expect(picks).to_have_count(52)
    widths = picks.evaluate_all("cards => cards.map(card => card.getBoundingClientRect().width)")
    assert min(widths) >= 24, f"Checker picks are too narrow: {min(widths):.2f}px"
    for picked, name in enumerate(("Ace of diamonds", "3 of spades", "King of hearts", "2 of spades", "10 of clubs"), start=1):
        card = deck.get_by_role("button", name=name, exact=True)
        card.scroll_into_view_if_needed()
        viewport_tap(page, card)
        expect(page.get_by_role("group", name="Dealt 5-card hand").get_by_role("button", name=name, exact=True)).to_be_visible()
        expect(page.get_by_role("button", name=re.compile(r"^Empty slot"))).to_have_count(5 - picked)
    show = page.get_by_role("button", name="Show EVs", exact=True)
    show.scroll_into_view_if_needed()
    check_chart(page, show, evidence / "checker-chart.png")
    check_why(page, evidence, visible_before_scroll=False)


def replay_empty(page: Page, evidence: Path) -> None:
    viewport_tap(page, page.get_by_role("tab", name="Replay", exact=True))
    page.screenshot(path=evidence / "replay-empty.png")
    expect(page.get_by_text("No saved mistakes to replay", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="Change wager", exact=True)).to_be_hidden()
    viewport_tap(page, page.get_by_role("button", name="Go to Trainer", exact=True))
    expect(page.get_by_role("button", name="DRAW", exact=True)).to_be_in_viewport(ratio=1)


def new_page(browser: Browser, width: int, height: int, url: str) -> Page:
    page = browser.new_page(viewport={"width": width, "height": height}, is_mobile=width < 1000, has_touch=True)
    page.set_default_timeout(4500)
    page.add_init_script(DEAL_SEED)
    page.goto(url)
    return page


def collect(checks: list[dict[str, str]], key: str, task: Callable[[], None]) -> bool:
    try:
        task()
    except (AssertionError, Error) as error:
        reason = str(error) or type(error).__name__
        checks.append({"name": key, "result": "FAIL", "evidence": reason})
        print(f"FAIL {key}: {reason.splitlines()[0]}", flush=True)
        return False
    checks.append({"name": key, "result": "PASS"})
    print(f"PASS {key}", flush=True)
    return True


def collect_trainer(browser: Browser, url: str, evidence: Path, width: int, height: int,
                    checks: list[dict[str, str]]) -> None:
    evidence.mkdir(parents=True, exist_ok=True)
    page = new_page(browser, width, height, url)
    page.screenshot(path=evidence / "first-screen.png")
    tag = f"{browser.browser_type.name} {width}×{height}"
    if collect(checks, f"{tag} first-fold Trainer, pays, holds and grade", lambda: trainer_journey(page, evidence)):
        if not collect(checks, f"{tag} direct Show EVs, 32 rows, close, reload and next deal", lambda: review_trainer(page, evidence)):
            if page.get_by_role("button", name="Show EVs", exact=True).count() == 0:
                pays = page.get_by_role("button", name="SEE PAYS / EVs", exact=True)
                collect(checks, f"{tag} legacy paytable route to 32 EV rows", lambda: check_chart(page, pays, evidence / "legacy-chart.png"))
    page.close()


def collect_quizzes(browser: Browser, url: str, dest: Path, checks: list[dict[str, str]]) -> None:
    engine = browser.browser_type.name
    for width, height in ((320, 488), (390, 844)):
        evidence = dest / f"{engine}-quiz-{width}x{height}"
        evidence.mkdir(parents=True, exist_ok=True)
        page = new_page(browser, width, height, url)
        collect(checks, f"{engine} {width}×{height} paired entry, anti-peek, chart and review", lambda: pair_gate(page, evidence))
        page.close()
    evidence = dest / f"{engine}-quiz-middle-320x488"
    evidence.mkdir(parents=True, exist_ok=True)
    page = new_page(browser, 320, 488, url)
    collect(checks, f"{engine} 320×488 normal quiz first-fold DRAW", lambda: quiz_entry(page, evidence, "Middle Holds", "DRAW"))
    page.close()


def collect_details(browser: Browser, url: str, dest: Path, checks: list[dict[str, str]], *, landscape: bool) -> None:
    engine = browser.browser_type.name
    hint_cases = [(320, 488, denom) for denom in (1, 25, 100, 10000)]
    if landscape:
        hint_cases.append((568, 320, 1))
    for width, height, denom in hint_cases:
        evidence = dest / f"{engine}-{width}x{height}-why-{denom}"
        evidence.mkdir(parents=True, exist_ok=True)
        page = new_page(browser, width, height, url)
        collect(checks, f"{engine} {width}×{height} Why? at ${denom:g}/coin", lambda: trainer_hint(page, evidence, denom))
        page.close()
    detail_cases = [
        (320, 488, "Three to a royal explanation after reload", royal_hint),
        (1280, 900, "Three to a royal explanation after reload", royal_hint),
        (390, 844, "Royal rule and actual wrong-hold loss", royal_actual_loss),
        (390, 844, "Ordinary hold explanation", ordinary_hint),
        (390, 844, "Tied holds explanation", tied_hint),
        (320, 488, "Checker deck and hint", checker_hint),
        (360, 640, "Checker deck and hint", checker_hint),
        (390, 844, "Checker deck and hint", checker_hint),
        (390, 844, "Empty Replay actions", replay_empty),
    ]
    for width, height, name, journey in detail_cases:
        evidence = dest / f"{engine}-{width}x{height}-{name.lower().replace(' ', '-')}"
        evidence.mkdir(parents=True, exist_ok=True)
        page = new_page(browser, width, height, url)
        collect(checks, f"{engine} {width}×{height} {name}", lambda: journey(page, evidence))
        page.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("target", help="Live URL or path to an exact HTML artifact")
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--portrait-only", action="store_true")
    args = parser.parse_args()
    expect.set_options(timeout=1800)
    dest = args.evidence.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    url = args.target if "://" in args.target else Path(args.target).resolve().as_uri()
    checks: list[dict[str, str]] = []
    with sync_playwright() as playwright:
        for engine in (playwright.chromium, playwright.webkit):
            browser = engine.launch()
            shapes = PORTRAIT if args.portrait_only else PORTRAIT + LANDSCAPE + DESKTOP
            for width, height in shapes:
                collect_trainer(browser, url, dest / f"{engine.name}-{width}x{height}", width, height, checks)
            collect_quizzes(browser, url, dest, checks)
            collect_details(browser, url, dest, checks, landscape=not args.portrait_only)
            browser.close()
    (dest / "results.json").write_text(json.dumps(checks, indent=2) + "\n")
    failures = sum(check["result"] == "FAIL" for check in checks)
    print(f"{len(checks) - failures} passed, {failures} failed")
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
