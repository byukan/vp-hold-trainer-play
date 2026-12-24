"""Check primary poker actions from the first visible screen, before scrolling."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import re
from pathlib import Path
from typing import Callable

from playwright.sync_api import Browser, Error, Locator, Page, expect, sync_playwright

PORTRAIT = [(320, 488), (375, 540), (390, 536), (430, 571), (430, 601),
            (360, 640), (390, 844), (412, 915), (430, 932)]
LANDSCAPE = [(480, 320), (568, 320), (653, 280), (844, 390)]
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
    viewport_tap(page, sheet.get_by_role("button", name="Close", exact=True), minimum_height=44)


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
    viewport_tap(page, sheet.get_by_role("button", name="Close", exact=True), minimum_height=44)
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
    page.screenshot(path=evidence / "graded.png")
    expect(page.get_by_role("button", name="DEAL", exact=True)).to_be_in_viewport(ratio=1)
    assert [bookend(page, card) for card in cards.all()] == start, "Cards moved between deal and grade"
    viewport = page.viewport_size
    if viewport and viewport["height"] < viewport["width"] <= 680:
        verdict = page.locator(".graded-verdict-heading .verdict-title > span:first-child")
        assert verdict.evaluate("node => node.scrollWidth <= node.clientWidth"), "Grade title was truncated"
        expect(page.get_by_text(re.compile(r"^Best:"))).to_be_in_viewport(ratio=1)


def phone_layout(page: Page, width: int, height: int) -> None:
    title = page.locator(".brand-title")
    draw = page.get_by_role("button", name="DRAW", exact=True)
    expect(title).to_be_in_viewport(ratio=1)
    expect(draw).to_be_in_viewport(ratio=1)
    expect(page.locator(".play-progress")).to_be_in_viewport(ratio=1)
    assert title.evaluate("node => getComputedStyle(node).fontFamily").endswith("sans-serif")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    title_box, draw_box = title.bounding_box(), draw.bounding_box()
    assert title_box and draw_box
    assert title_box["y"] >= (10 if width < height else 6), "Title needs a top inset"
    if width < height:
        pay = page.locator(".machine-paytable").bounding_box()
        verdict = page.locator("#verdictBox").bounding_box()
        assert pay and verdict
        assert 0 <= verdict["y"] - (pay["y"] + pay["height"]) <= 16, "Gap after paytable is too large"
        assert draw_box["width"] >= width - 24, "Draw should fill the available width"
        assert draw_box["height"] >= (88 if height >= 800 else 56), "Draw tap area is too short"


def compact_correction(page: Page, evidence: Path) -> None:
    restore_deal(page, ["2s", "4h", "Ad", "Jh", "Jc"], 0)
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=56)
    expect(page.get_by_text(re.compile(r"^Best:"))).to_be_in_viewport(ratio=1)
    readout = page.locator(".machine-readout").bounding_box()
    assert readout
    badges = page.locator("#cardsGrid .best-outline .best-tag")
    expect(badges).to_have_count(2)
    for badge in badges.all():
        box = badge.bounding_box()
        assert box and (box["y"] + box["height"] <= readout["y"] or
                        box["y"] >= readout["y"] + readout["height"]), "BEST badge overlaps the wager row"
    page.screenshot(path=evidence / "compact-correction.png")


def first_tap_draw(page: Page, evidence: Path) -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    page.clock.install(time=start)
    page.clock.pause_at(start + timedelta(minutes=1))
    page.reload()
    draw = page.get_by_role("button", name="DRAW", exact=True)
    deal = page.get_by_role("button", name="DEAL", exact=True)
    viewport_tap(page, draw, minimum_height=44)
    viewport_tap(page, deal, minimum_height=44)
    expect(deal).to_be_in_viewport(ratio=1)

    page.clock.run_for(300)  # Leave the result visible before deliberately starting a new hand.
    viewport_tap(page, deal, minimum_height=44)
    expect(draw).to_be_in_viewport(ratio=1)
    card = card_buttons(page).first
    viewport_tap(page, card)
    expect(card).to_have_attribute("aria-pressed", "true")
    viewport_tap(page, draw, minimum_height=44)
    expect(deal).to_be_in_viewport(ratio=1)
    expect(card).to_have_attribute("aria-pressed", "true")

    page.clock.run_for(300)
    viewport_tap(page, deal, minimum_height=44)
    expect(draw).to_be_in_viewport(ratio=1)
    viewport_tap(page, draw, minimum_height=44)
    expect(deal).to_be_in_viewport(ratio=1)
    page.screenshot(path=evidence / "first-draw-tap.png")


def touch_edge_path(page: Page, target: Locator, outside: int) -> None:
    box = target.bounding_box()
    assert box
    right = box["x"] + box["width"]
    y = box["y"] + box["height"] / 2
    start, release = right - 2, right + outside
    if page.context.browser.browser_type.name == "chromium":
        client = page.context.new_cdp_session(page)
        client.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": start, "y": y}]})
        client.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": release, "y": y}]})
        client.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        client.detach()
    else:
        touch = {"pointerType": "touch", "pointerId": 17, "isPrimary": True,
                 "button": 0, "bubbles": True, "clientY": y}
        target.dispatch_event("pointerdown", {**touch, "clientX": start, "buttons": 1})
        target.dispatch_event("pointermove", {**touch, "clientX": release, "buttons": 1})
        target.dispatch_event("pointerup", {**touch, "clientX": release, "buttons": 0})


def edge_taps(page: Page, evidence: Path) -> None:
    card = card_buttons(page).first
    touch_edge_path(page, card, outside=2)
    expect(card).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#cardsGrid .held")).to_have_count(1)

    label = card.locator(".hold-badge")
    expect(label).to_be_in_viewport(ratio=1)
    box = label.bounding_box()
    assert box
    page.touchscreen.tap(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    expect(page.locator("#cardsGrid .held")).to_have_count(0)

    draw = page.get_by_role("button", name="DRAW", exact=True)
    touch_edge_path(page, draw, outside=8)
    expect(draw).to_be_visible()
    touch_edge_path(page, draw, outside=3)
    expect(page.get_by_role("button", name="DEAL", exact=True)).to_be_in_viewport(ratio=1)
    page.screenshot(path=evidence / "draw-after-small-edge-slip.png")


def pinch_policy(page: Page, _evidence: Path) -> None:
    surfaces = ["html", "body", ".app", ".cards-grid", ".card-slot", ".card-face",
                ".settings-panel", "#evPanel .panel-body", ".verdict", ".hand-review",
                ".log-list", ".selftest-list"]
    actions = {selector: page.locator(selector).first.evaluate("node => getComputedStyle(node).touchAction")
               for selector in surfaces}
    assert all("pan-y" in action.split() and "pinch-zoom" not in action.split()
               for action in actions.values()), actions
    assert page.locator(".cards-grid").evaluate("""node =>
      ['gesturestart', 'gesturechange'].every(type =>
        !node.dispatchEvent(new Event(type, {bubbles: true, cancelable: true})))
    """), "WebKit gesture events must cancel page zoom"


def inline_review_above_hand(page: Page, evidence: Path) -> None:
    restore_deal(page, ["5c", "Jh", "Qh", "Ks", "Ah"], 0)
    cards = page.locator("#cardsGrid")
    start = bookend(page, cards)
    draw = page.get_by_role("button", name="DRAW", exact=True)
    draw_box = draw.bounding_box()
    assert draw_box and page.viewport_size
    assert draw_box["y"] + draw_box["height"] >= page.viewport_size["height"] * 0.88
    page.screenshot(path=evidence / "ungraded.png")
    viewport_tap(page, draw, minimum_height=56)
    expect(page.locator("#checkBtn")).to_have_text("DEAL")
    expect(page.locator("#checkBtn")).to_be_in_viewport(ratio=1)
    assert bookend(page, cards) == start, "Cards moved when the EV review appeared"
    comparison = page.locator(".ev-comparison")
    expect(comparison.locator("[data-your-payout]")).to_have_text("Your EV $1.54 / hand")
    expect(comparison.locator("[data-best-payout]")).to_have_text("Best EV $7.10 / hand ($70.95 / 10 plays)")
    explanation = page.locator(".inline-review")
    expect(explanation).to_contain_text("keeps a live royal and 44 regular flush draws")
    cards_box = cards.bounding_box()
    assert cards_box
    for panel in (comparison, explanation):
        expect(panel).to_be_in_viewport(ratio=1)
        box = panel.bounding_box()
        assert box and box["y"] + box["height"] <= cards_box["y"], "Review must be above the cards"
    page.screenshot(path=evidence / "graded-review-above-hand.png")


def checker_keyboard_focus(page: Page, evidence: Path) -> None:
    viewport_tap(page, page.get_by_role("tab", name="Checker", exact=True))
    page.locator("#checkerGrid .picker-card").first.focus()
    for _ in range(5):
        page.keyboard.press("Enter")
    opener = page.locator("#checkerEvsBtn")
    expect(opener).to_be_focused()
    expect(opener).to_be_in_viewport(ratio=1)
    page.keyboard.press("Enter")
    expect(page.get_by_role("dialog", name="Exact Hold EVs")).to_be_visible()
    page.keyboard.press("Escape")
    expect(opener).to_be_focused()
    expect(opener).to_be_in_viewport(ratio=1)
    page.screenshot(path=evidence / "checker-keyboard-focus.png")


def large_text_progress(page: Page, evidence: Path) -> None:
    page.add_init_script("""window.VpTrainerDevice = {
      systemFontScale: () => 2, readState: () => null, writeState: () => true
    };""")
    page.wait_for_function("() => localStorage.getItem('vp_hold_trainer_state_v1') !== null")
    page.evaluate("""() => {
      const key = 'vp_hold_trainer_state_v1';
      const state = JSON.parse(localStorage.getItem(key));
      state.denom = 10000;
      state.stats['stp_jacks::trainer'] = {
        hands: 14, streak: 13, bestStreak: 13,
        evAccuracy: {hands: 14, bestEv: 100, lostEv: 0.0001}
      };
      localStorage.setItem(key, JSON.stringify(state));
    }""")
    page.reload()
    page.locator("body").evaluate("node => { node.style.webkitTextSizeAdjust = '200%'; }")
    expect(page.locator("#playEvAccuracy")).to_have_text(">99.99%")
    drawn = page.get_by_role("button", name="DRAW", exact=True)
    drawn.scroll_into_view_if_needed()
    expect(drawn).to_be_in_viewport(ratio=1)
    assert page.locator(".machine-readout").evaluate("""row => {
      const accuracy = row.querySelector('#playEvAccuracy').getBoundingClientRect();
      const bet = row.querySelector('#mrBet').getBoundingClientRect();
      const denom = row.querySelector('#mrDenom').getBoundingClientRect();
      return accuracy.bottom <= Math.min(bet.top, denom.top) && row.scrollWidth <= row.clientWidth;
    }"""), "Enlarged EV accuracy overlaps the wager"
    page.screenshot(path=evidence / "large-text-progress.png")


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


def hand_position(page: Page) -> dict[str, object]:
    return page.locator("#cardsGrid .card-slot").evaluate_all("""cards => ({
      pageScroll: window.scrollY,
      cards: cards.map(card => {
        const {x, y, width, height} = card.getBoundingClientRect();
        return [card.dataset.cardKey, card.getAttribute('aria-pressed'), x, y, width, height];
      })
    })""")


def inline_feedback_above_cards(page: Page, *, allow_adjacent: bool = False) -> Locator:
    verdict = page.locator("#verdictBox")
    feedback = verdict.locator(".inline-review")
    expect(feedback).to_have_count(1)
    reason = feedback.locator("p")
    expect(reason).to_contain_text(re.compile(r"^Why\s+\S"))
    expect(feedback).to_be_in_viewport(ratio=1)
    assert reason.evaluate("node => node.scrollHeight <= node.clientHeight + 1 && node.scrollWidth <= node.clientWidth + 1"), (
        "Inline Why text is clipped inside its panel"
    )
    assert verdict.evaluate("node => node.scrollTop") == 0, "Reading inline Why required scrolling the verdict"
    note = feedback.bounding_box()
    cards = page.locator("#cardsGrid").bounding_box()
    assert note and cards
    assert note["y"] + note["height"] <= cards["y"] or (
        allow_adjacent and note["x"] + note["width"] <= cards["x"]
    ), "Inline Why overlaps the cards"
    return feedback


def open_review(page: Page, opener: Locator, title: str) -> tuple[Locator, dict[str, object]]:
    panel = page.get_by_role("dialog", name=title, exact=True)
    expect(panel).to_be_hidden()
    before = hand_position(page)
    viewport_tap(page, opener)
    expect(panel).to_be_in_viewport(ratio=1)
    assert panel.evaluate("node => node.matches(':modal')")
    expect(panel.get_by_role("heading", name=title, exact=True)).to_be_focused()
    expect(panel.get_by_role("button", name="Back to hand", exact=True)).to_be_in_viewport(ratio=1)
    assert hand_position(page) == before, "Opening the review moved the hand or page"
    return panel, before


def check_review_closed(page: Page, panel: Locator, opener: Locator, before: dict[str, object]) -> None:
    expect(panel).to_be_hidden()
    expect(opener).to_be_focused()
    assert hand_position(page) == before, "Closing the review did not return to the same hand position"


def ordinary_quiz_review(page: Page, evidence: Path) -> None:
    quiz_entry(page, evidence, "Middle Holds", "DRAW")
    position = hand_position(page)
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    expect(page.locator("#verdictBox .verdict-title")).to_contain_text("Incorrect")
    assert hand_position(page) == position, "Ordinary quiz grading moved the hand or page"
    expect(inline_feedback_above_cards(page)).to_contain_text(re.compile(r"high pair", re.IGNORECASE))
    page.screenshot(path=evidence / "ordinary-quiz-inline-review.png")

    why = page.get_by_role("button", name="Why?", exact=True)
    panel, before = open_review(page, why, "Why this hold wins")
    expect(panel).to_contain_text("0.943536")
    viewport_tap(page, panel.get_by_role("button", name="Back to hand", exact=True), minimum_height=44)
    check_review_closed(page, panel, why, before)


def cross_trainer_review(page: Page, evidence: Path) -> None:
    viewport_tap(page, page.get_by_role("tab", name="Quiz", exact=True))
    page.locator("#crossKnownSelect").select_option("job_9_5")
    page.locator("#crossTargetSelect").select_option("stp_jacks")
    page.get_by_role("button", name="Start Cross Trainer", exact=True).tap()
    position = hand_position(page)
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    assert hand_position(page) == position, "Cross Trainer grading moved the hand or page"
    expect(inline_feedback_above_cards(page)).to_contain_text(re.compile(r"target-hold edge", re.IGNORECASE))
    page.screenshot(path=evidence / "cross-inline-review.png")

    why = page.get_by_role("button", name="Why?", exact=True)
    panel, before = open_review(page, why, "Why this hold wins")
    expect(panel).to_contain_text("Target-hold edge")
    expect(panel).to_contain_text("Largest EV swing")
    page.screenshot(path=evidence / "cross-why-panel.png")
    page.keyboard.press("Escape")
    check_review_closed(page, panel, why, before)


def inline_wager_review(page: Page, evidence: Path, denomination: float, your_ev: str, best_ev: str,
                        *, allow_adjacent: bool = False) -> None:
    restore_deal(page, ["Ad", "3s", "Kh", "2s", "Tc"], 1, denomination)
    position = hand_position(page)
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    expect(page.get_by_role("button", name="DEAL", exact=True)).to_be_in_viewport(ratio=1)
    assert hand_position(page) == position, "Grading moved the hand or page"
    inline_feedback_above_cards(page, allow_adjacent=allow_adjacent)
    comparison = page.locator("#verdictBox .ev-comparison")
    for selector, label in (("[data-your-payout]", f"Your EV {your_ev}"),
                            ("[data-best-payout]", f"Best EV {best_ev}")):
        value = comparison.locator(selector)
        expect(value).to_contain_text(label)
        expect(value).to_be_in_viewport(ratio=1)
        assert value.evaluate("node => node.scrollWidth <= node.clientWidth + 1"), "EV text is clipped"
    page.screenshot(path=evidence / "inline-why-and-ev.png")


def large_wager_inline_review(page: Page, evidence: Path) -> None:
    inline_wager_review(page, evidence, 10000, "$24,243.83", "$24,297.65")


def landscape_inline_review(page: Page, evidence: Path) -> None:
    inline_wager_review(page, evidence, 1, "$2.42", "$2.43", allow_adjacent=True)


def pair_gate(page: Page, evidence: Path) -> None:
    quiz_entry(page, evidence, "Single-Discard Flips", "LOCK HAND A")
    locked = page.get_by_role("button", name="LOCK HAND A", exact=True)
    viewport_tap(page, locked, minimum_height=44)
    expect(page.get_by_role("button", name="Show EVs", exact=True)).to_have_count(0)
    expect(page.get_by_role("button", name="Review pair EVs", exact=True)).to_have_count(0)
    expect(page.locator("#verdictBox .inline-review")).to_have_count(0)
    open_pays_before_grade(page)
    page.wait_for_timeout(270)
    viewport_tap(page, page.get_by_role("button", name="HAND B", exact=True), minimum_height=44)
    expect(page.get_by_role("button", name="Show EVs", exact=True)).to_have_count(0)
    expect(page.locator("#verdictBox .inline-review")).to_have_count(0)
    page.wait_for_timeout(270)
    position = hand_position(page)
    viewport_tap(page, page.get_by_role("button", name="GRADE PAIR", exact=True), minimum_height=44)
    assert hand_position(page) == position, "Grading the pair moved the hand or page"
    rule = inline_feedback_above_cards(page).locator("p").inner_text().removeprefix("Why ")
    page.screenshot(path=evidence / "pair-inline-review.png")
    review = page.get_by_role("button", name="Review pair EVs", exact=True)
    expect(review).to_be_in_viewport(ratio=1)
    chart = page.get_by_role("button", name=re.compile(r"^Show (?:Hand B )?EVs$"))
    check_chart(page, chart, evidence / "pair-chart.png")
    panel, before = open_review(page, review, "Pair comparison")
    expect(panel).to_contain_text(rule)
    page.screenshot(path=evidence / "pair-review.png")
    exact_values = panel.locator(".pair-factors tbody td:last-child")
    expect(exact_values).to_have_count(2)
    assert exact_values.evaluate_all("""cells => cells.every(cell => {
      const range = document.createRange();
      range.selectNodeContents(cell);
      const rects = [...range.getClientRects()].filter(rect => rect.width > 0);
      const bounds = cell.getBoundingClientRect();
      return rects.length === 1 && rects[0].left >= bounds.left - 0.5 && rects[0].right <= bounds.right + 0.5;
    })"""), "Exact pair EV values wrapped or overflowed their cells"
    back = panel.get_by_role("button", name="Back to hand", exact=True)
    if page.viewport_size and page.viewport_size["height"] <= 500:
        scrolled = panel.evaluate("""dialog => {
          const scroller = [dialog, ...dialog.querySelectorAll('*')].find(element =>
            /auto|scroll/.test(getComputedStyle(element).overflowY) && element.scrollHeight > element.clientHeight
          );
          if (!scroller) return false;
          scroller.scrollTop = scroller.scrollHeight;
          return scroller.scrollTop > 0;
        }""")
        assert scrolled, "Long pair comparison must scroll within the compact dialog"
        expect(panel.get_by_role("table", name="Discard impact by payout category").get_by_role("row").last).to_be_in_viewport()
        expect(back).to_be_in_viewport(ratio=1)
        assert hand_position(page) == before, "Scrolling the review moved the hand or play screen"
        page.screenshot(path=evidence / "pair-review-scrolled.png")
    viewport_tap(page, back, minimum_height=44)
    check_review_closed(page, panel, review, before)


def check_why(page: Page, evidence: Path) -> None:
    why = page.get_by_role("button", name=re.compile(r"Why\?$"))
    page.screenshot(path=evidence / "before-why.png")
    expect(why).to_have_count(1)
    explanation, before = open_review(page, why, "Why this hold wins")
    expect(explanation.get_by_text(re.compile(r"\+0\.005382 cr/hand"))).to_be_visible()
    expect(explanation).to_contain_text(re.compile(r"wheel", re.IGNORECASE))
    page.screenshot(path=evidence / "why-open.png")
    page.keyboard.press("Escape")
    check_review_closed(page, explanation, why, before)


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
    check_why(page, evidence)


def royal_hint(page: Page, evidence: Path) -> None:
    restore_deal(page, ["5c", "Jh", "Qh", "Ks", "Ah"], 0)
    why = page.get_by_role("button", name="Why?", exact=True)
    expect(why).to_have_count(0)
    for name in ("Jack of hearts", "Queen of hearts", "Ace of hearts"):
        viewport_tap(page, page.get_by_role("button", name=name, exact=True))
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    expect(page.get_by_text("Correct", exact=True)).to_be_visible()
    expect(page.locator("#verdictBox [data-best-payout]")).to_have_text("Best EV $7.10 / hand ($70.95 / 10 plays)")
    expect(page.locator("#verdictBox [data-best-payout]")).to_be_in_viewport(ratio=1)
    expect(page.get_by_text("3-royal vs 4-Broadway · +4.116559 cr/hand", exact=True)).to_be_in_viewport(ratio=1)
    page.screenshot(path=evidence / "royal-graded.png")
    page.reload()
    explanation, before = open_review(page, why, "Why this hold wins")
    expect(explanation).to_contain_text("+4.116559 cr/hand")
    expect(explanation).to_contain_text("10 of hearts and King of hearts make the only royal")
    expect(explanation).to_contain_text("King of spades removes 4 ordinary straight completions")
    expect(explanation).to_contain_text("44 regular flushes")
    expect(explanation).to_contain_text("4 of 47 draws")
    expect(explanation).to_contain_text("keep three to a live royal with an ace over four mixed-suit cards to Broadway")
    page.screenshot(path=evidence / "royal-explanation.png")
    viewport_tap(page, explanation.get_by_role("button", name="Back to hand", exact=True), minimum_height=44)
    check_review_closed(page, explanation, why, before)


def royal_actual_loss(page: Page, evidence: Path) -> None:
    restore_deal(page, ["5c", "Jh", "Qh", "Ks", "Ah"], 0)
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    expect(page.get_by_text("Incorrect", exact=True)).to_be_visible()
    why = page.get_by_role("button", name="Why?", exact=True)
    explanation, _ = open_review(page, why, "Why this hold wins")
    expect(explanation).to_contain_text("+4.116559 cr/hand")
    expect(explanation).to_contain_text("Your choice (Discard all) gives up 5.556733 credits per hand.")
    expect(explanation).to_contain_text("keep three to a live royal with an ace over four mixed-suit cards to Broadway")
    page.screenshot(path=evidence / "curated-actual-loss.png")


def ordinary_hint(page: Page, evidence: Path) -> None:
    restore_deal(page, ["2s", "4h", "Ah", "Js", "Jc"], 0)
    why = page.get_by_role("button", name="Why?", exact=True)
    expect(why).to_have_count(0)
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    explanation, _ = open_review(page, why, "Why this hold wins")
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
    why = page.get_by_role("button", name="Why?", exact=True)
    explanation, _ = open_review(page, why, "Why this hold wins")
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
    explain = page.get_by_role("button", name="Explain hold", exact=True)
    expect(explain).to_be_hidden()
    for picked, name in enumerate(("Ace of diamonds", "3 of spades", "2 of spades", "10 of clubs", "King of hearts"), start=1):
        card = deck.get_by_role("button", name=name, exact=True)
        card.evaluate("node => node.scrollIntoView({block: 'center'})")
        viewport_tap(page, card)
        expect(page.get_by_role("group", name="Dealt 5-card hand").get_by_role("button", name=name, exact=True)).to_be_visible()
        expect(page.get_by_role("button", name=re.compile(r"^Empty slot"))).to_have_count(5 - picked)
        if picked < 5:
            expect(explain).to_be_hidden()
    panel, before = open_review(page, explain, "Why this hold wins")
    expect(panel).to_contain_text(re.compile(r"wheel", re.IGNORECASE))
    page.screenshot(path=evidence / "checker-review-from-deck.png")
    viewport_tap(page, panel.get_by_role("button", name="Back to hand", exact=True), minimum_height=44)
    check_review_closed(page, panel, explain, before)

    # Inspect the result above the cards separately from the scrollable picker.
    page.locator("#verdictBox").evaluate("node => node.scrollIntoView({block: 'center'})")
    inline_feedback_above_cards(page)
    page.screenshot(path=evidence / "checker-inline-review.png")
    check_why(page, evidence)
    show = page.get_by_role("button", name="Show EVs", exact=True)
    show.evaluate("node => node.scrollIntoView({block: 'center'})")
    check_chart(page, show, evidence / "checker-chart.png")


def replay_empty(page: Page, evidence: Path) -> None:
    viewport_tap(page, page.get_by_role("tab", name="Replay", exact=True))
    page.screenshot(path=evidence / "replay-empty.png")
    expect(page.get_by_text("No saved mistakes to replay", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="Change wager", exact=True)).to_be_hidden()
    viewport_tap(page, page.get_by_role("button", name="Go to Trainer", exact=True))
    expect(page.get_by_role("button", name="DRAW", exact=True)).to_be_in_viewport(ratio=1)


def populated_replay(page: Page, evidence: Path) -> None:
    restore_deal(page, ["Ad", "3s", "Kh", "2s", "Tc"], 0)
    cards = card_buttons(page)
    original_cards = sorted(cards.evaluate_all("slots => slots.map(slot => slot.dataset.cardKey)"))
    draw = page.get_by_role("button", name="DRAW", exact=True)
    deal = page.get_by_role("button", name="DEAL", exact=True)
    verdict = page.locator("#verdictBox")
    streak = page.locator("#playStreak")
    accuracy = page.locator("#playEvAccuracy")
    badge = page.locator("#replayBadge")

    viewport_tap(page, page.get_by_role("button", name="Ace of diamonds", exact=True))
    viewport_tap(page, draw, minimum_height=44)
    expect(verdict).to_contain_text("Close miss")
    expect(accuracy).to_have_text("99.78%")
    expect(badge).to_have_text("1")

    replay = page.get_by_role("tab", name=re.compile(r"^Replay\s+1$", re.IGNORECASE))
    viewport_tap(page, replay)
    expect(replay).to_have_attribute("aria-selected", "true")
    assert sorted(cards.evaluate_all("slots => slots.map(slot => slot.dataset.cardKey)")) == original_cards
    expect(accuracy).to_have_text("—")
    expect(streak).to_have_text("0")
    open_pays_before_grade(page)
    for count in (1, 2):
        viewport_tap(page, page.get_by_role("button", name="King of hearts", exact=True))
        page.wait_for_timeout(270)  # Respect the hand-action double-tap guard between deals and grades.
        viewport_tap(page, draw, minimum_height=44)
        inline_feedback_above_cards(page)
        retest = verdict.get_by_text("Retests 1/2" if count == 1 else "Retest complete", exact=True)
        expect(retest).to_be_in_viewport(ratio=1)
        expect(accuracy).to_have_text("100%")
        expect(streak).to_have_text(str(count))
        if count == 1:
            check_chart(page, page.get_by_role("button", name="Show EVs", exact=True), evidence / "replay-chart.png")
        page.wait_for_timeout(270)
        viewport_tap(page, deal, minimum_height=44)

    expect(badge).to_be_hidden()
    expect(page.get_by_text("No saved mistakes to replay", exact=True)).to_be_visible()
    viewport_tap(page, page.get_by_role("button", name="Go to Trainer", exact=True))
    expect(accuracy).to_have_text("99.78%")
    expect(streak).to_have_text("0")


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
    if (width, height) in PORTRAIT + LANDSCAPE:
        collect(checks, f"{tag} title, spacing, progress and Draw tap area", lambda: phone_layout(page, width, height))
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
        (320, 488, "Ordinary Quiz inline Why and review", ordinary_quiz_review),
        (320, 488, "Cross Trainer inline Why and review", cross_trainer_review),
        (320, 488, "Large wager inline Why and EV above cards", large_wager_inline_review),
        (320, 488, "Three to a royal explanation after reload", royal_hint),
        (1280, 900, "Three to a royal explanation after reload", royal_hint),
        (390, 844, "Royal rule and actual wrong-hold loss", royal_actual_loss),
        (390, 844, "Ordinary hold explanation", ordinary_hint),
        (390, 844, "Tied holds explanation", tied_hint),
        (320, 488, "Checker deck and hint", checker_hint),
        (360, 640, "Checker deck and hint", checker_hint),
        (375, 667, "Checker deck and hint", checker_hint),
        (390, 844, "Checker deck and hint", checker_hint),
        (320, 488, "Checker keeps keyboard focus visible", checker_keyboard_focus),
        (320, 488, "Compact incorrect hold correction and badges", compact_correction),
        (320, 488, "Rapid Deal and first-tap Draw with and without holds", first_tap_draw),
        (390, 844, "Edge taps on Hold and Draw", edge_taps),
        (390, 844, "Pinch policy on playfield and scroll panels", pinch_policy),
        (320, 488, "Inline EV and explanation above cards", inline_review_above_hand),
        (390, 844, "Inline EV and explanation above cards", inline_review_above_hand),
        (430, 932, "Inline EV and explanation above cards", inline_review_above_hand),
        (320, 488, "Enlarged practice progress and wager", large_text_progress),
        (390, 844, "Empty Replay actions", replay_empty),
        (320, 488, "Populated Replay, chart, retests and isolated progress", populated_replay),
    ]
    if landscape:
        detail_cases.append((653, 280, "Landscape inline Why and EV visible", landscape_inline_review))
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
