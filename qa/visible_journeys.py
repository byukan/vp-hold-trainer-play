"""Check primary poker actions from the first visible screen, before scrolling."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import re
from pathlib import Path
from time import monotonic
from typing import Callable, Iterator, TypedDict

from playwright.sync_api import Browser, Error, Locator, Page, expect, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
import visible_plan as plan

HTML_LOADS: ContextVar[list[str] | None] = ContextVar("HTML_LOADS", default=None)
DEAL_SEED = """(() => {
  let seed = 94127;
  Math.random = () => {
    seed = (1664525 * seed + 1013904223) >>> 0;
    return seed / 4294967296;
  };
})();"""
ROYAL_REVIEW_DEAL = ["5c", "Jh", "Qh", "Ks", "Ah"]
OBSERVE_WEB_AUDIO = """(() => {
  const Audio = window.AudioContext || window.webkitAudioContext;
  const createOscillator = Audio.prototype.createOscillator;
  window.testOscillators = [];
  window.testAudioContexts = [];
  Audio.prototype.createOscillator = function () {
    if (!window.testAudioContexts.includes(this)) window.testAudioContexts.push(this);
    const oscillator = createOscillator.call(this);
    const frequency = oscillator.frequency;
    const set = frequency.setValueAtTime.bind(frequency);
    const sweep = frequency.exponentialRampToValueAtTime.bind(frequency);
    const start = oscillator.start.bind(oscillator);
    const stop = oscillator.stop.bind(oscillator);
    const tone = {stops: []};
    frequency.setValueAtTime = (hz, time) => {
      tone.frequency = hz;
      return set(hz, time);
    };
    frequency.exponentialRampToValueAtTime = (hz, time) => {
      tone.sweepTo = hz;
      return sweep(hz, time);
    };
    oscillator.start = time => {
      start(time);
      tone.type = oscillator.type;
      tone.start = time;
      window.testOscillators.push(tone);
    };
    oscillator.stop = time => {
      stop(time);
      tone.stops.push(time);
    };
    return oscillator;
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


def freeze_hand_clock(page: Page) -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    page.clock.install(time=start)
    page.clock.pause_at(start + timedelta(minutes=1))
    page.reload()


def rapid_deal_cycle(page: Page, action: Locator, activate: Callable[[], None]) -> dict:
    cards = card_buttons(page)
    before = cards.evaluate_all("slots => slots.map(slot => slot.dataset.cardKey)")
    assert len(before) == 5
    assert action.inner_text() == "DRAW"
    activate()
    assert action.inner_text() == "DEAL", "Draw must leave its result visible for the rest of the contact."
    assert cards.evaluate_all("slots => slots.map(slot => slot.dataset.cardKey)") == before
    result_visible_at = monotonic()
    application_time = page.evaluate("performance.now()")
    activate()
    elapsed = (monotonic() - result_visible_at) * 1000
    assert page.evaluate("performance.now()") == application_time, "App time advanced between Draw and Deal."
    return {
        "after_fresh_press": action.inner_text(),
        "new_hand": cards.evaluate_all("slots => slots.map(slot => slot.dataset.cardKey)") != before,
        "elapsed_since_visible_deal_ms": round(elapsed, 1),
    }


def rapid_deal_sequence(page: Page, evidence: Path, mode: str) -> None:
    freeze_hand_clock(page)
    action = page.locator("#checkBtn")
    activate = {
        "touch": lambda: viewport_tap(page, action, minimum_height=44),
        "mouse": action.click,
        "keyboard": lambda: action.press("Space"),
    }[mode]
    observations = []
    for _ in range(3):
        observations.append(rapid_deal_cycle(page, action, activate))
        (evidence / "activation-timing.json").write_text(json.dumps(observations, indent=2) + "\n")
        assert observations[-1]["after_fresh_press"] == "DRAW", "Fresh activation left the completed hand on DEAL."
        assert observations[-1]["new_hand"], "Fresh DEAL kept the previous hand."
        assert_held_cards(card_buttons(page), [])
    assert_saved_hold(page, 0, checked=False, grades=3)
    expect(action).to_be_in_viewport(ratio=1)
    page.screenshot(path=evidence / "three-rapid-deals.png")


def rapid_deal_touch(page: Page, evidence: Path) -> None:
    rapid_deal_sequence(page, evidence, "touch")


def rapid_deal_mouse(page: Page, evidence: Path) -> None:
    rapid_deal_sequence(page, evidence, "mouse")


def rapid_deal_keyboard(page: Page, evidence: Path) -> None:
    rapid_deal_sequence(page, evidence, "keyboard")


def first_tap_draw(page: Page, evidence: Path) -> None:
    freeze_hand_clock(page)
    draw = page.get_by_role("button", name="DRAW", exact=True)
    deal = page.get_by_role("button", name="DEAL", exact=True)
    viewport_tap(page, draw, minimum_height=44)
    expect(deal).to_be_in_viewport(ratio=1)

    viewport_tap(page, deal, minimum_height=44)
    expect(draw).to_be_in_viewport(ratio=1)
    card = card_buttons(page).first
    viewport_tap(page, card)
    expect(card).to_have_attribute("aria-pressed", "true")
    viewport_tap(page, draw, minimum_height=44)
    expect(deal).to_be_in_viewport(ratio=1)
    expect(card).to_have_attribute("aria-pressed", "true")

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


def overlapping_hold_draw(page: Page, evidence: Path) -> None:
    card = card_buttons(page).nth(2)
    action = page.locator("#checkBtn")
    expect(card).to_be_in_viewport(ratio=1)
    expect(action).to_have_text("DRAW")
    expect(action).to_be_in_viewport(ratio=1)
    card_box, action_box = card.bounding_box(), action.bounding_box()
    assert card_box and action_box
    card_key = card.get_attribute("data-card-key")
    hands = page.evaluate("""() => JSON.parse(localStorage.getItem('vp_hold_trainer_state_v1'))
      ?.stats?.['stp_jacks::trainer']?.hands || 0""")
    field = {"x": card_box["x"] + card_box["width"] / 2,
             "y": card_box["y"] + card_box["height"] / 2, "id": 0}
    draw = {"x": action_box["x"] + action_box["width"] / 2,
            "y": action_box["y"] + action_box["height"] / 2, "id": 1}
    if page.context.browser.browser_type.name == "chromium":
        client = page.context.new_cdp_session(page)
        try:
            client.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [field]})
            client.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [field, draw]})
            client.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": [field]})
            expect(card).to_have_attribute("aria-pressed", "true")
            expect(action).to_have_text("DRAW")
            client.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        finally:
            client.detach()
    else:
        touch = {"pointerType": "touch", "button": 0, "bubbles": True}
        hold_pointer = {**touch, "pointerId": 17, "isPrimary": True,
                        "clientX": field["x"], "clientY": field["y"]}
        draw_pointer = {**touch, "pointerId": 18, "isPrimary": False,
                        "clientX": draw["x"], "clientY": draw["y"]}
        card.dispatch_event("pointerdown", {**hold_pointer, "buttons": 1})
        action.dispatch_event("pointerdown", {**draw_pointer, "buttons": 1})
        card.dispatch_event("pointerup", {**hold_pointer, "buttons": 0})
        expect(card).to_have_attribute("aria-pressed", "true")
        expect(action).to_have_text("DRAW")
        action.dispatch_event("pointerup", {**draw_pointer, "buttons": 0})
    page.screenshot(path=evidence / "overlapping-hold-draw.png")
    expect(action).to_have_text("DEAL")
    expect(card).to_have_attribute("data-card-key", card_key)
    expect(page.locator("#cardsGrid .held")).to_have_count(1)
    page.wait_for_function("""hands => {
      const state = JSON.parse(localStorage.getItem('vp_hold_trainer_state_v1'));
      return state?.trainerCheckpoint?.checked && state.trainerCheckpoint.heldMask === 4 &&
        state.stats['stp_jacks::trainer']?.hands === hands + 1;
    }""", arg=hands)


class Contact(TypedDict):
    id: int
    x: float
    y: float


def contact_on(control: Locator, contact_id: int, *, left_edge: bool = False) -> Contact:
    expect(control).to_be_in_viewport(ratio=1)
    box = control.bounding_box()
    assert box
    point: Contact = {"id": contact_id, "x": box["x"] + (2 if left_edge else box["width"] / 2),
                      "y": box["y"] + box["height"] / 2}
    assert control.evaluate("(node, p) => node.contains(document.elementFromPoint(p.x, p.y))", point), point
    return point


def stale_draw_contact(page: Page, evidence: Path) -> None:
    freeze_hand_clock(page)
    action = page.locator("#checkBtn")
    first = contact_on(action, 0)
    second = contact_on(action, 1, left_edge=True)
    cards = card_buttons(page)
    before = cards.evaluate_all("slots => slots.map(slot => slot.dataset.cardKey)")
    with card_contacts(page) as send:
        send("touchStart", [first])
        send("touchStart", [first, second])
        send("touchEnd", [first])
        expect(action).to_have_text("DEAL")
        send("touchEnd", [])
    assert action.inner_text() == "DEAL", "A contact that began on Draw dealt a new hand."
    assert cards.evaluate_all("slots => slots.map(slot => slot.dataset.cardKey)") == before
    assert_saved_hold(page, 0, checked=True, grades=1)
    page.screenshot(path=evidence / "stale-contact-kept-grade.png")
    viewport_tap(page, action, minimum_height=44)
    expect(action).to_have_text("DRAW")
    assert_saved_hold(page, 0, checked=False, grades=1)


def stale_draw_key(page: Page, evidence: Path) -> None:
    freeze_hand_clock(page)
    action = page.locator("#checkBtn")
    action.focus()
    page.keyboard.down("Space")
    expect(action).to_have_text("DRAW")
    action.click()
    expect(action).to_have_text("DEAL")
    page.keyboard.up("Space")
    assert action.inner_text() == "DEAL", "A Space press begun on Draw dealt a new hand after a mouse grade."
    page.screenshot(path=evidence / "stale-key-kept-grade.png")
    action.evaluate("button => button.blur()")
    page.keyboard.down("Space")
    expect(action).to_have_text("DRAW")
    page.keyboard.down("Space")  # Playwright sets repeat on a second keydown without a keyup.
    page.keyboard.up("Space")
    assert action.inner_text() == "DRAW", "Holding Space graded the newly dealt hand."
    assert_saved_hold(page, 0, checked=False, grades=1)


def dispatch_webkit_contacts(page: Page) -> Callable[[str, list[Contact]], None]:
    # Playwright WebKit exposes taps but no native multi-contact or drag injection.
    # Send the pointer events at the same hit coordinates and retain the starting target.
    active: dict[int, tuple[Contact, Contact]] = {}

    def send(phase: str, points: list[Contact]) -> None:
        event_type = {"touchStart": "pointerdown", "touchMove": "pointermove",
                      "touchEnd": "pointerup", "touchCancel": "pointercancel"}[phase]
        points = points or [latest for _, latest in active.values()]
        if phase == "touchStart":
            points = [point for point in points if point["id"] not in active]
            active.update((point["id"], (point, point)) for point in points)
        changes = [{"point": point, "origin": active[point["id"]][0]} for point in points]
        page.evaluate("""([type, changes]) => {
          const pressed = type === 'pointerdown' || type === 'pointermove';
          for (const {point, origin} of changes) {
            const target = document.elementFromPoint(origin.x, origin.y);
            if (!target) throw new Error('Contact origin is outside the document');
            target.dispatchEvent(new PointerEvent(type, {
              bubbles: true, cancelable: true, pointerType: 'touch',
              pointerId: point.id + 17, isPrimary: point.id === 0,
              button: type === 'pointermove' ? -1 : 0, buttons: pressed ? 1 : 0,
              clientX: point.x, clientY: point.y
            }));
          }
        }""", [event_type, changes])
        if phase == "touchEnd" or phase == "touchCancel":
            for point in points:
                del active[point["id"]]
        elif phase == "touchMove":
            for point in points:
                active[point["id"]] = active[point["id"]][0], point

    return send


@contextmanager
def card_contacts(page: Page) -> Iterator[Callable[[str, list[Contact]], None]]:
    if page.context.browser.browser_type.name == "webkit":
        yield dispatch_webkit_contacts(page)
        return
    client = page.context.new_cdp_session(page)
    try:
        def send(phase: str, points: list[Contact]) -> None:
            client.send("Input.dispatchTouchEvent", {"type": phase, "touchPoints": points})
            if phase == "touchMove":
                # Chromium may deliver a coalesced move in the next frame after one contact lifts.
                page.evaluate("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
        yield send
    finally:
        client.detach()


def assert_held_cards(cards: Locator, expected_indexes: list[int], stage: str = "") -> None:
    announced, visible = cards.evaluate_all("""slots => [
      slots.flatMap((slot, index) => slot.getAttribute('aria-pressed') === 'true' ? [index] : []),
      slots.flatMap((slot, index) => slot.classList.contains('held') ? [index] : [])
    ]""")
    prefix = f"{stage}: " if stage else ""
    assert announced == visible == expected_indexes, (
        f"{prefix}Held cards announced {announced}, visible {visible}, expected {expected_indexes}"
    )


def assert_saved_hold(page: Page, expected_mask: int, checked: bool, grades: int) -> None:
    saved_checkpoint = """() => {
        const state = JSON.parse(localStorage.getItem('vp_hold_trainer_state_v1'));
        const checkpoint = state?.trainerCheckpoint;
        return [checkpoint?.heldMask, checkpoint?.checked, state?.stats?.['stp_jacks::trainer']?.hands ?? 0];
    }"""
    expected = [expected_mask, checked, grades]
    # The UI updates on input. The cross-tab save lock can make durable storage follow a frame later.
    try:
        page.wait_for_function(f"expected => ({saved_checkpoint})().every((value, i) => value === expected[i])",
                               arg=expected)
    except PlaywrightTimeoutError as error:
        actual = page.evaluate(saved_checkpoint)
        raise AssertionError(f"Saved [hold mask, checked, practice count] was {actual}, expected {expected}") from error


def oscillator_signature(tone: dict) -> tuple:
    return tone["type"], tone["frequency"], tone.get("sweepTo")


def hold_release_audio(page: Page, evidence: Path) -> None:
    page.add_init_script(OBSERVE_WEB_AUDIO)
    page.reload()
    cards = card_buttons(page)
    traces = {}
    screenshots = []

    def capture(stage: str) -> list[dict]:
        tones = page.evaluate("window.testOscillators.splice(0)")
        traces[stage] = tones
        return tones

    def verify_cues(stage: str, expected: list[tuple]) -> None:
        tones = capture(stage)
        assert [oscillator_signature(tone) for tone in tones] == expected, f"{stage} sounded the wrong transitions."
        assert [tone["start"] for tone in tones] == sorted(tone["start"] for tone in tones)

    # Only a first card contact supplies activation. There is no warm-up click.
    assert capture("beforeFirstPress") == []
    viewport_tap(page, cards.first, minimum_height=44)
    assert_held_cards(cards, [0])
    page.wait_for_function("""() => window.testOscillators.length > 0 &&
      window.testAudioContexts.some(context => context.state === 'running')""")
    held = capture("hold")
    viewport_tap(page, cards.first, minimum_height=44)
    assert_held_cards(cards, [])
    released = capture("release")
    write_play_trace(page, evidence, "hold-release-audio.json", {"cues": traces}, screenshots)
    assert len(held) == len(released) == 1, "Each complete touch should schedule one oscillator."
    hold, release = oscillator_signature(held[0]), oscillator_signature(released[0])
    assert hold != release, "Hold and Release rendered the same audio cue."
    assert hold[2] and hold[2] > hold[1], "Hold did not give a rising cue."
    assert release[2] and release[2] < release[1], "Release did not give a falling cue."
    assert hold[0] != release[0] and hold[1] - release[1] >= 100, "The two cues were too similar."
    for tone in held + released:
        assert 0.015 <= tone["stops"][-1] - tone["start"] <= 0.25, "A touch cue was cut short or too long."

    first = contact_on(cards.nth(0), 0)
    second = contact_on(cards.nth(1), 1)
    third = contact_on(cards.nth(2), 0)
    with card_contacts(page) as send:
        send("touchStart", [first, second])
        assert_held_cards(cards, [0, 1])
        verify_cues("simultaneousHold", [hold, hold])
        screenshots.append("held.png")
        page.screenshot(path=evidence / screenshots[-1])
        send("touchMove", [third, second])
        assert_held_cards(cards, [0, 2])
        verify_cues("mixedSwipe", [release, hold])
        send("touchMove", [{**second, "id": 0}, second])
        assert_held_cards(cards, [0, 1, 2])
        verify_cues("rapidReentry", [hold])
        send("touchEnd", [])
        verify_cues("fingersUp", [])
    cards.nth(1).focus()
    page.keyboard.press("Space")
    assert_held_cards(cards, [0, 2])
    verify_cues("keyboardRelease", [release])

    menu = page.get_by_role("button", name="MENU", exact=True)
    viewport_tap(page, menu)
    settings = page.get_by_role("dialog", name="Game & settings")
    settings.get_by_role("button", name="SOUND ON", exact=True).tap()
    muted = settings.get_by_role("button", name="SOUND OFF", exact=True)
    expect(muted).to_have_attribute("aria-pressed", "false")
    page.keyboard.press("Escape")
    expect(settings).to_be_hidden()
    capture("menu")
    viewport_tap(page, cards.first, minimum_height=44)
    viewport_tap(page, cards.nth(3), minimum_height=44)
    assert_held_cards(cards, [2, 3])
    verify_cues("mutedHoldAndRelease", [])
    assert_saved_hold(page, 12, checked=False, grades=0)
    page.reload()
    assert_held_cards(cards, [2, 3])
    viewport_tap(page, cards.nth(2), minimum_height=44)
    assert_held_cards(cards, [3])
    verify_cues("mutedAfterReload", [])
    assert_saved_hold(page, 8, checked=False, grades=0)
    screenshots.append("muted.png")
    page.screenshot(path=evidence / screenshots[-1])
    write_play_trace(page, evidence, "hold-release-audio.json", {"cues": traces}, screenshots)


def hold_on_contact(page: Page, evidence: Path) -> None:
    cards = card_buttons(page)
    action = page.get_by_role("button", name="DRAW", exact=True)
    card = contact_on(cards.first, 0, left_edge=True)
    draw = contact_on(action, 1)
    with card_contacts(page) as send:
        send("touchStart", [card])
        assert_held_cards(cards, [0])
        send("touchStart", [card, draw])
        send("touchEnd", [draw])
        # Grade while the other contact is still down.
        expect(page.get_by_role("button", name="DEAL", exact=True)).to_be_visible()
        send("touchEnd", [])
    assert_held_cards(cards, [0])
    assert_saved_hold(page, 1, checked=True, grades=1)
    page.screenshot(path=evidence / "draw-while-card-down.png")


def simultaneous_card_contacts(page: Page, evidence: Path) -> None:
    cards = card_buttons(page)
    first, last = contact_on(cards.first, 0), contact_on(cards.last, 1)
    first_drift, last_drift = {**first, "x": first["x"] + 12}, {**last, "x": last["x"] - 12}
    with card_contacts(page) as send:
        send("touchStart", [first, last])
        assert_held_cards(cards, [0, 4])
        send("touchMove", [first_drift, last_drift])
        assert_held_cards(cards, [0, 4])
        page.screenshot(path=evidence / "both-fingers-down.png")
        send("touchEnd", [last_drift])
        assert_held_cards(cards, [0, 4])
        send("touchEnd", [])
    assert_held_cards(cards, [0, 4])
    cards.last.press("Space")
    assert_held_cards(cards, [0])


def swipe_visible_cards(page: Page, start_index: int, end_index: int,
                        on_press: list[int], after_crossing: list[int],
                        stage: str = "During the swipe", capture: Path | None = None) -> None:
    cards = card_buttons(page)
    start = contact_on(cards.nth(start_index), 0, left_edge=start_index == 0)
    end = contact_on(cards.nth(end_index), 0)
    with card_contacts(page) as send:
        send("touchStart", [start])
        assert_held_cards(cards, on_press, "On the starting card")
        send("touchMove", [end])
        if capture:
            page.screenshot(path=capture)
        assert_held_cards(cards, after_crossing, stage)
        send("touchEnd", [])
    assert_held_cards(cards, after_crossing, "After lifting")


def sparse_card_swipe(page: Page, evidence: Path) -> None:
    swipe_visible_cards(page, 0, 4, [0], [0, 1, 2, 3, 4])
    page.screenshot(path=evidence / "five-cards-held.png")
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    expect(page.get_by_role("button", name="DEAL", exact=True)).to_be_visible()
    assert_held_cards(card_buttons(page), [0, 1, 2, 3, 4])
    assert_saved_hold(page, 31, checked=True, grades=1)


def two_finger_card_swipe(page: Page, evidence: Path) -> None:
    hand = ["5c", "Jh", "Qh", "Ks", "Ah"]
    all_cards = [0, 1, 2, 3, 4]
    for first_lift in (0, 1):
        restore_deal(page, hand, 0)
        cards = card_buttons(page)
        starts = [contact_on(cards.first, 0), contact_on(cards.last, 1)]
        ends = [contact_on(cards.nth(2), 0), contact_on(cards.nth(3), 1)]
        with card_contacts(page) as send:
            send("touchStart", starts)
            assert_held_cards(cards, [0, 4], "Before moving either finger")
            send("touchMove", ends)
            page.screenshot(path=evidence / f"two-finger-swipe-first-lift-{first_lift}.png")
            assert_held_cards(cards, all_cards, "After the two fingers move")
            assert_saved_hold(page, 31, checked=False, grades=0)
            send("touchEnd", [ends[first_lift]])
            assert_held_cards(cards, all_cards, "After the first finger lifts")
            send("touchEnd", [])
        assert_held_cards(cards, all_cards, "After both fingers lift")
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    expect(page.get_by_role("button", name="DEAL", exact=True)).to_be_visible()
    assert_saved_hold(page, 31, checked=True, grades=1)


def reversible_card_swipe(page: Page, evidence: Path) -> None:
    swipe_visible_cards(page, 0, 1, [0], [0, 1], capture=evidence / "first-swipe.png")
    swipe_visible_cards(page, 1, 0, [0], [], "During the second swipe", evidence / "second-swipe.png")
    assert_saved_hold(page, 0, checked=False, grades=0)
    swipe_visible_cards(page, 1, 0, [1], [0, 1])
    swipe_visible_cards(page, 1, 0, [0], [])
    page.reload()
    assert_held_cards(card_buttons(page), [])


def mixed_card_swipe(page: Page, evidence: Path) -> None:
    restore_deal(page, ["5c", "Jh", "Qh", "Ks", "Ah"], 21)
    assert_held_cards(card_buttons(page), [0, 2, 4])
    swipe_visible_cards(page, 3, 1, [0, 2, 3, 4], [0, 1, 3, 4],
                        capture=evidence / "mixed-holds.png")
    assert_saved_hold(page, 27, checked=False, grades=0)
    page.reload()
    assert_held_cards(card_buttons(page), [0, 1, 3, 4])


def retrace_card_swipe(page: Page, evidence: Path) -> None:
    restore_deal(page, ["5c", "Jh", "Qh", "Ks", "Ah"], 16)
    cards = card_buttons(page)
    second, third = (contact_on(cards.nth(index), 0) for index in (1, 2))
    with card_contacts(page) as send:
        send("touchStart", [second])
        assert_held_cards(cards, [1, 4], "Before the first crossing")
        send("touchMove", [third])
        assert_held_cards(cards, [1, 2, 4], "After entering the third card")
        send("touchMove", [{**third, "x": third["x"] + 10}])
        assert_held_cards(cards, [1, 2, 4], "Moving within the same card")
        send("touchMove", [second])
        page.screenshot(path=evidence / "retrace-still-down.png")
        assert_held_cards(cards, [2, 4], "During the same-contact return")
        send("touchEnd", [])
    assert_held_cards(cards, [2, 4], "After lifting from the return")
    assert_saved_hold(page, 20, checked=False, grades=0)
    swipe_visible_cards(page, 2, 1, [4], [1, 4])
    assert_saved_hold(page, 18, checked=False, grades=0)
    page.reload()
    assert_held_cards(cards, [1, 4], "After reopening the hand")


def independent_card_reentry(page: Page, evidence: Path) -> None:
    for lift_first, destination, selected in ((0, 0, [2, 3, 4]), (1, 4, [0, 1, 2])):
        restore_deal(page, ["5c", "Jh", "Qh", "Ks", "Ah"], 0)
        cards = card_buttons(page)
        starts = [contact_on(cards.first, 0), contact_on(cards.last, 1)]
        crossed = [contact_on(cards.nth(1), 0), contact_on(cards.nth(3), 1)]
        survivor = contact_on(cards.nth(destination), 1 - lift_first)
        with card_contacts(page) as send:
            send("touchStart", [starts[0]])
            assert_held_cards(cards, [0], "Before putting the second finger down")
            send("touchStart", starts)
            assert_held_cards(cards, [0, 4], "Before moving either finger")
            send("touchMove", crossed)
            assert_held_cards(cards, [0, 1, 3, 4], "After both fingers move inward")
            send("touchEnd", [crossed[lift_first]])
            assert_held_cards(cards, [0, 1, 3, 4], "After lifting one finger")
            send("touchMove", [survivor])
            page.screenshot(path=evidence / f"surviving-finger-{lift_first}.png")
            assert_held_cards(cards, selected, "After the surviving finger moves")
            send("touchEnd", [])
        assert_held_cards(cards, selected, "After both fingers lift")
        assert_saved_hold(page, sum(1 << index for index in selected), checked=False, grades=0)

    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    expect(page.get_by_role("button", name="DEAL", exact=True)).to_be_visible()
    assert_saved_hold(page, 7, checked=True, grades=1)


def same_card_contacts(page: Page, evidence: Path) -> None:
    for initially_held in (False, True):
        restore_deal(page, ["5c", "Jh", "Qh", "Ks", "Ah"], 2 if initially_held else 0)
        cards = card_buttons(page)
        center = contact_on(cards.nth(1), 0)
        first = {**center, "x": center["x"] - 12}
        second = {**center, "id": 1, "x": center["x"] + 12}
        third = contact_on(cards.nth(2), 1)
        expected = [1, 2] if initially_held else [2]
        with card_contacts(page) as send:
            send("touchStart", [first])
            assert_held_cards(cards, [] if initially_held else [1], "After the first contact")
            send("touchStart", [first, second])
            page.screenshot(path=evidence / f"same-card-both-down-{int(initially_held)}.png")
            assert_held_cards(cards, [1] if initially_held else [], "After a second contact on the same card")
            send("touchMove", [first, third])
            assert_held_cards(cards, expected, "After only the second contact moves")
            send("touchEnd", [first])
            assert_held_cards(cards, expected, "After lifting the stationary contact")
            send("touchEnd", [])
        assert_held_cards(cards, expected, "After both contacts lift")
        assert_saved_hold(page, 6 if initially_held else 4, checked=False, grades=0)


def active_card_swipe_outside_row(page: Page, evidence: Path) -> None:
    restore_deal(page, ["5c", "Jh", "Qh", "Ks", "Ah"], 0)
    cards = card_buttons(page)
    second, fourth = (contact_on(cards.nth(index), 0) for index in (1, 3))
    box = cards.nth(1).bounding_box()
    assert box and box["y"] > 20
    above_second = {**second, "y": box["y"] - 18}
    above_fourth = {**fourth, "y": above_second["y"]}
    assert page.evaluate("p => !document.elementFromPoint(p.x, p.y)?.closest('#cardsGrid, button')", above_second)
    with card_contacts(page) as send:
        send("touchStart", [above_second])
        send("touchMove", [fourth])
        assert_held_cards(cards, [], "A contact that started above the row")
        send("touchEnd", [])
        send("touchStart", [second])
        send("touchMove", [above_second])
        assert_held_cards(cards, [1], "Leaving the row in the same card column")
        send("touchMove", [above_fourth])
        assert_held_cards(cards, [1, 2, 3], "Moving across columns above the row")
        send("touchMove", [fourth])
        assert_held_cards(cards, [1, 2, 3], "Returning to the row in the same card column")
        send("touchEnd", [])
    assert_saved_hold(page, 14, checked=False, grades=0)
    page.screenshot(path=evidence / "continued-outside-row.png")


def mouse_and_keyboard_holds(page: Page, evidence: Path) -> None:
    restore_deal(page, ["5c", "Jh", "Qh", "Ks", "Ah"], 21)
    cards = card_buttons(page)
    start = contact_on(cards.nth(3), 0)
    end = contact_on(cards.nth(1), 0)
    page.mouse.move(start["x"], start["y"])
    page.mouse.down()
    page.mouse.move(end["x"], end["y"])
    page.mouse.move(start["x"], start["y"])
    page.mouse.up()
    assert_held_cards(cards, [0, 1, 2, 4], "After a mouse swipe retraces its path")
    cards.nth(1).press("Space")
    assert_held_cards(cards, [0, 2, 4], "After keyboard release")
    assert_saved_hold(page, 21, checked=False, grades=0)
    cards.nth(1).click()
    assert_held_cards(cards, [0, 1, 2, 4], "After a mouse click")
    assert_saved_hold(page, 23, checked=False, grades=0)
    page.reload()
    assert_held_cards(cards, [0, 1, 2, 4], "After restoring the saved hand")
    page.screenshot(path=evidence / "mouse-and-keyboard-holds.png")


def pinch_policy(page: Page, _evidence: Path) -> None:
    surfaces = ["html", "body", ".app", ".settings-panel", "#evPanel .panel-body", ".verdict", ".hand-review",
                ".log-list", ".selftest-list"]
    actions = {selector: page.locator(selector).first.evaluate("node => getComputedStyle(node).touchAction")
               for selector in surfaces}
    assert all("pan-y" in action.split() and "pinch-zoom" not in action.split()
               for action in actions.values()), actions
    assert page.locator("#cardsGrid").evaluate("node => getComputedStyle(node).touchAction") == "none"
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


def stub_enlarged_system_font(page: Page) -> None:
    page.add_init_script("""(() => {
      window.VpTrainerDevice = {
        systemFontScale: () => 2, readState: () => null, writeState: () => true
      };
      window.addEventListener('DOMContentLoaded', () => {
        document.body.style.webkitTextSizeAdjust = '200%';
      }, {once: true});
    })();""")


def large_text_progress(page: Page, evidence: Path) -> None:
    stub_enlarged_system_font(page)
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


def enlarged_grade_review(page: Page, evidence: Path) -> None:
    stub_enlarged_system_font(page)
    restore_deal(page, ["5c", "Jh", "Qh", "Ks", "Ah"], 0)
    expect(page.locator("body")).to_have_class(re.compile(r"\bsystem-large-text\b"))
    action = page.locator("#checkBtn")
    initial_scroll = page.evaluate("scrollY")
    action.scroll_into_view_if_needed()
    scroll_before = page.evaluate("scrollY")
    viewport_tap(page, action, minimum_height=56)
    expect(action).to_have_text("DEAL")

    report = page.locator("#verdictBox")
    title = report.locator(".verdict-title > span:first-child")
    expect(title).to_have_text("Incorrect")
    expect(report.locator("[data-your-payout]")).to_contain_text("Your EV $1.54 / hand")
    expect(report.locator("[data-best-payout]")).to_contain_text("Best EV $7.10 / hand")
    note = report.locator(".inline-review")
    expect(note).to_contain_text("keeps a live royal")
    assert report.evaluate("""report => {
      const bounds = report.getBoundingClientRect();
      const fields = report.querySelectorAll(
        '.verdict-title > span:first-child, .why-hold, .show-hold-evs, .best-hold, .ev-comparison > *, .inline-review'
      );
      return report.scrollHeight <= report.clientHeight + 1 &&
        report.scrollWidth <= report.clientWidth + 1 &&
        [...fields].every(element => {
          const range = document.createRange();
          range.selectNodeContents(element);
          return element.scrollWidth <= element.clientWidth + 1 &&
            [...range.getClientRects()].every(line => line.width === 0 ||
              (line.left >= bounds.left && line.right <= bounds.right &&
                line.top >= bounds.top && line.bottom <= bounds.bottom));
        });
    }"""), "Enlarged grade text is clipped or requires an inner scroll"
    assert initial_scroll == scroll_before, "Enlarged Draw required a page scroll"
    expect(action).to_be_in_viewport(ratio=1)
    expect(report.locator(".graded-verdict-heading .verdict-title > span + span")).to_be_hidden()
    expect(report.locator(".best-ev-ten")).to_be_hidden()
    expect(report.locator("[data-cost]")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    expect(note).to_be_in_viewport(ratio=1)
    note_box, action_box = note.bounding_box(), action.bounding_box()
    assert note_box and action_box
    assert note_box["y"] + note_box["height"] <= action_box["y"], "Pinned Deal covers the inline explanation"
    page.screenshot(path=evidence / "enlarged-inline-why.png")

    why = report.get_by_role("button", name="Why?", exact=True)
    title.scroll_into_view_if_needed()
    expect(title).to_be_in_viewport(ratio=1)
    expect(report.get_by_role("button", name="Show EVs", exact=True)).to_be_in_viewport(ratio=1)
    page.screenshot(path=evidence / "enlarged-grade-heading.png")
    panel, before = open_review(page, why, "Why this hold wins")
    expect(panel.locator("#holdExplanationDetail")).to_contain_text("gives up 5.556733 credits per hand")
    expect(panel.locator("#holdExplanationRule")).to_contain_text("keep three to a live royal")
    expect(panel.locator("#holdExplanationPayout")).to_contain_text("$70.95 / 10 plays")
    back = panel.get_by_role("button", name="Back to hand", exact=True)
    # WebKit's default Tab skips buttons unless Option is held.
    focus_next = "Alt+Tab" if page.context.browser.browser_type.name == "webkit" else "Tab"
    page.keyboard.press(focus_next)
    expect(back).to_be_focused()
    expect(back).to_be_in_viewport(ratio=1)
    page.screenshot(path=evidence / "enlarged-why-dialog.png")
    page.keyboard.press("Enter")
    check_review_closed(page, panel, why, before)

    expect(action).to_be_in_viewport(ratio=1)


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


def rapid_quiz_deal(page: Page, evidence: Path) -> None:
    freeze_hand_clock(page)
    quiz_entry(page, evidence, "Middle Holds", "DRAW")
    action = page.locator("#checkBtn")
    progress = page.locator("#quizRunMeta")
    board = card_buttons(page)
    expect(progress).to_have_text(re.compile(r"^1/"))
    before = board.evaluate_all("slots => slots.map(slot => slot.dataset.cardKey)")
    viewport_tap(page, action, minimum_height=44)
    expect(action).to_have_text("DEAL")
    assert board.evaluate_all("slots => slots.map(slot => slot.dataset.cardKey)") == before
    viewport_tap(page, action, minimum_height=44)
    expect(action).to_have_text("DRAW")
    expect(progress).to_have_text(re.compile(r"^2/"))
    second = board.evaluate_all("slots => slots.map(slot => slot.dataset.cardKey)")
    assert second != before
    page.screenshot(path=evidence / "rapid-quiz-second-hand.png")
    viewport_tap(page, page.locator("#quizBackBtn"))
    page.get_by_role("button", name=re.compile(r"^Resume Middle Holds")).tap()
    expect(action).to_have_text("DRAW")
    expect(progress).to_have_text(re.compile(r"^2/"))
    assert board.evaluate_all("slots => slots.map(slot => slot.dataset.cardKey)") == second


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


def dealt_card_names(page: Page) -> list[str]:
    return card_buttons(page).evaluate_all(
        """cards => cards.map(card => card.getAttribute('aria-label').replace(/(?: held)?(?:, best hold)?$/, ''))"""
    )


def review_card_names(result: Locator) -> list[str]:
    return result.get_by_role("group", name="Dealt cards").get_by_role("img").evaluate_all(
        "cards => cards.map(card => card.alt)"
    )


def saved_practice(page: Page) -> dict:
    return page.evaluate("JSON.parse(localStorage.getItem('vp_hold_trainer_state_v1'))")


def last_hand_after_deal(page: Page, evidence: Path) -> None:
    freeze_hand_clock(page)
    cards = card_buttons(page)
    action = page.locator("#checkBtn")
    opener = page.get_by_role("button", name="Last hand", exact=True)
    expect(opener).to_be_hidden()
    viewport_tap(page, action, minimum_height=56)
    assert_saved_hold(page, 0, checked=True, grades=1)
    prior_practice = saved_practice(page)
    assert len(prior_practice["mistakes"]) == 1, "The fixture did not create earlier practice history."
    viewport_tap(page, action, minimum_height=56)
    expect(action).to_have_text("DRAW")
    assert_saved_hold(page, 0, checked=False, grades=1)
    restore_deal(page, ROYAL_REVIEW_DEAL, 0)
    previous_cards = ["5 of clubs", "Jack of hearts", "Queen of hearts", "King of spades", "Ace of hearts"]
    assert dealt_card_names(page) == previous_cards, "The restored cards did not match the review fixture."
    application_time = page.evaluate("performance.now()")
    viewport_tap(page, action, minimum_height=56)
    assert action.inner_text() == "DEAL", "Draw did not leave the grade visible for the rest of its contact."
    viewport_tap(page, action, minimum_height=56)
    assert action.inner_text() == "DRAW", "A fresh Deal did not advance immediately."
    assert page.evaluate("performance.now()") == application_time, "App time advanced between Draw and Deal."
    next_cards = dealt_card_names(page)
    assert next_cards != previous_cards
    assert_held_cards(cards, [])
    assert_saved_hold(page, 0, checked=False, grades=2)
    screenshots = ["after-deal.png"]
    page.screenshot(path=evidence / screenshots[0])
    trace = {"originalCards": previous_cards, "newCards": next_cards, "gradesBefore": 1, "gradesAfter": 2}
    write_play_trace(page, evidence, "last-hand-trace.json", trace, screenshots)
    assert opener.is_visible(), "Last hand is unavailable after a new Deal."
    expect(opener).to_be_in_viewport(ratio=1)
    viewport_tap(page, cards.nth(2), minimum_height=44)
    assert_held_cards(cards, [2])
    assert_saved_hold(page, 4, checked=False, grades=2)
    before_review = saved_practice(page)
    older_stats = prior_practice["stats"]["stp_jacks::trainer"]
    latest_stats = before_review["stats"]["stp_jacks::trainer"]
    assert latest_stats["hands"] == older_stats["hands"] + 1
    assert latest_stats["evAccuracy"]["hands"] == older_stats["evAccuracy"]["hands"] + 1
    assert all(mistake in before_review["mistakes"] for mistake in prior_practice["mistakes"])

    dialog, before = open_review(page, opener, "Last hand")
    expect(dialog.locator("#lastHandContext")).to_contain_text("Trainer")
    expect(dialog.locator("#lastHandContext")).to_contain_text("6 coins")
    expect(dialog.locator("#lastHandContext")).to_contain_text("$1.00 per coin")
    result = dialog.locator(".last-hand-result")
    expect(result).to_have_count(1)
    expect(result.get_by_role("heading", name="Incorrect")).to_be_visible()
    assert review_card_names(result) == previous_cards
    expect(result.locator(".last-hand-choices > div").first).to_contain_text("Your hold")
    expect(result.locator(".last-hand-choices > div").first).to_contain_text("Discard all")
    expect(result.locator(".last-hand-choices > div").first).to_contain_text("$1.54 / hand")
    best = result.locator(".last-hand-choices > div").last
    expect(best).to_contain_text("Best hold")
    expect(best).to_contain_text("$7.10 / hand")
    assert best.get_by_role("img").evaluate_all("cards => cards.map(card => card.getAttribute('aria-label'))") == [
        "Jack of hearts", "Queen of hearts", "Ace of hearts"
    ]
    why = dialog.locator("#lastHandExplanation")
    expect(why).to_contain_text("Your choice (Discard all) gives up 5.556733 credits per hand.")
    expect(why).to_contain_text("King of spades removes 4 ordinary straight completions")
    expect(dialog.locator("#lastHandRemember")).to_contain_text("keep three to a live royal")
    modal_text = dialog.inner_text()
    assert dialog.evaluate("node => node.scrollWidth <= node.clientWidth")
    assert not action.evaluate("button => { button.focus(); return document.activeElement === button; }"), (
        "The modal allowed focus behind the review."
    )
    back = dialog.get_by_role("button", name="Back to hand", exact=True)
    page.keyboard.press("Alt+Tab" if page.context.browser.browser_type.name == "webkit" else "Tab")
    expect(back).to_be_focused()
    screenshots.append("review.png")
    page.screenshot(path=evidence / screenshots[-1])
    if page.viewport_size["height"] <= 488:
        remember = dialog.locator("#lastHandRemember")
        if page.context.browser.browser_type.name == "webkit":
            # Playwright's mobile WebKit has no wheel input.
            remember.scroll_into_view_if_needed()
        else:
            bounds = dialog.bounding_box()
            assert bounds
            page.mouse.move(bounds["x"] + bounds["width"] / 2, bounds["y"] + bounds["height"] * 0.75)
            page.mouse.wheel(0, 575)
        expect(remember).to_be_in_viewport(ratio=1)
        expect(back).to_be_in_viewport(ratio=1)
        assert hand_position(page) == before, "Scrolling Last hand moved the current hand."
        screenshots.append("review-scrolled.png")
        page.screenshot(path=evidence / screenshots[-1])
    page.keyboard.press("Escape")
    check_review_closed(page, dialog, opener, before)
    assert saved_practice(page) == before_review, "Reviewing the prior hand modified saved practice."

    page.reload()
    expect(action).to_have_text("DRAW")
    assert dealt_card_names(page) == next_cards
    assert_held_cards(cards, [2])
    dialog, before = open_review(page, opener, "Last hand")
    assert dialog.inner_text() == modal_text, "Reload changed the prior hand review."
    screenshots.append("reopened-review.png")
    page.screenshot(path=evidence / screenshots[-1])
    viewport_tap(page, back, minimum_height=44)
    check_review_closed(page, dialog, opener, before)
    assert_saved_hold(page, 4, checked=False, grades=2)
    assert saved_practice(page) == before_review, "Reload or review modified saved practice."
    trace.update({"review": modal_text, "persistedHoldMask": 4, "practiceUnchanged": True, "focusRestored": True})
    write_play_trace(page, evidence, "last-hand-trace.json", trace, screenshots)


def paired_last_hand(page: Page, evidence: Path) -> None:
    opener = page.get_by_role("button", name="Last hand", exact=True)
    quiz_entry(page, evidence, "Single-Discard Flips", "LOCK HAND A")
    a_cards = dealt_card_names(page)
    action = page.locator("#checkBtn")
    expect(opener).to_be_hidden()
    viewport_tap(page, action, minimum_height=44)
    expect(action).to_have_text("HAND B")
    expect(opener).to_be_hidden()
    viewport_tap(page, action, minimum_height=44)
    expect(action).to_have_text("GRADE PAIR")
    b_cards = dealt_card_names(page)
    assert a_cards != b_cards
    expect(opener).to_be_hidden()
    viewport_tap(page, action, minimum_height=44)
    expect(action).to_have_text("NEXT PAIR")
    rule = inline_feedback_above_cards(page).locator("p").inner_text().removeprefix("Why ")
    viewport_tap(page, action, minimum_height=44)
    expect(action).to_have_text("LOCK HAND A")
    dialog, before = open_review(page, opener, "Last hand")
    expect(dialog.locator("#lastHandContext")).to_contain_text("Quiz")
    results = dialog.locator(".last-hand-result")
    expect(results).to_have_count(2)
    expect(results.first.get_by_role("heading")).to_contain_text("Hand A")
    expect(results.last.get_by_role("heading")).to_contain_text("Hand B")
    assert review_card_names(results.first) == a_cards
    assert review_card_names(results.last) == b_cards
    expect(dialog.locator(".last-hand-why")).to_contain_text(rule)
    page.screenshot(path=evidence / "paired-last-hand.png")
    viewport_tap(page, dialog.get_by_role("button", name="Back to hand", exact=True), minimum_height=44)
    check_review_closed(page, dialog, opener, before)
    expect(action).to_have_text("LOCK HAND A")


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


def fresh_quiz_start(page: Page, evidence: Path) -> None:
    quiz_entry(page, evidence, "Middle Holds", "DRAW")
    cards = page.locator("#cardsGrid .card-slot")
    back = page.locator("#quizBackBtn")
    viewport_tap(page, cards.first)
    held = page.locator('#cardsGrid .card-slot[aria-pressed="true"]')
    expect(held).to_have_count(1)
    viewport_tap(page, back)
    resume = page.get_by_role("button", name=re.compile(r"^Resume Middle Holds"))
    resume.tap()
    expect(held).to_have_count(1)
    viewport_tap(page, back)
    expect(resume).to_be_visible()

    page.get_by_role("button", name=re.compile(r"^Middle Holds")).tap()
    expect(page.locator("#quizRunTitle")).to_be_focused()
    expect(page.locator("#quizRunMeta")).to_have_text(re.compile(r"^1/\d+ · 0✓$"))
    expect(page.get_by_role("button", name="DRAW", exact=True)).to_be_in_viewport(ratio=1)
    expect(held).to_have_count(0)
    expect(page.get_by_role("region", name="Replace saved quiz")).to_have_count(0)
    page.screenshot(path=evidence / "fresh-quiz-first-screen.png")


def cross_trainer_review(page: Page, evidence: Path) -> None:
    viewport_tap(page, page.get_by_role("tab", name="Quiz", exact=True))
    page.locator("#crossKnownSelect").select_option("job_9_5")
    page.locator("#crossTargetSelect").select_option("stp_jacks")
    page.get_by_role("button", name="Start Cross Trainer", exact=True).tap()
    page.evaluate("window.scrollTo(0, 0)")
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


def text_spacing_review(page: Page, evidence: Path) -> None:
    restore_deal(page, ["5c", "Jh", "Qh", "Ks", "Ah"], 0, 10000)
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    page.add_style_tag(content="""
      * { line-height: 1.5 !important; letter-spacing: .12em !important; word-spacing: .16em !important; }
      p { margin-block-end: 2em !important; }
    """)
    report = page.locator("#verdictBox")
    title = report.locator(".graded-verdict-heading .verdict-title > span:first-child")
    expect(title).to_have_text("Incorrect")
    expect(page.locator("#replayBadge")).to_have_text("1")
    for label in (title, page.locator("#replayTab")):
        assert label.evaluate("""element => {
          const range = document.createRange();
          range.selectNodeContents(element);
          const left = element.getBoundingClientRect().left + element.clientLeft;
          const right = left + element.clientWidth;
          return [...range.getClientRects()].every(rect =>
            rect.left >= left - 1 && rect.right <= right + 1);
        }"""), f"Text spacing clips {label.inner_text()}"

    explanation = report.locator(".inline-review p")
    explanation.scroll_into_view_if_needed()
    assert explanation.evaluate("""element => {
      const range = document.createRange();
      range.selectNodeContents(element);
      const {left, right, top, bottom} = element.closest(".verdict").getBoundingClientRect();
      return [...range.getClientRects()].every(rect =>
        rect.left >= left - 1 && rect.right <= right + 1 &&
        rect.top >= top - 1 && rect.bottom <= bottom + 1);
    }"""), "The inline explanation must be readable by scrolling the grade"
    page.screenshot(path=evidence / "text-spacing-explanation.png")

    why = report.get_by_role("button", name="Why?")
    why.scroll_into_view_if_needed()
    viewport_tap(page, why)
    expect(page.get_by_role("dialog", name="Why this hold wins")).to_be_visible()
    page.keyboard.press("Escape")
    expect(why).to_be_focused()


def landscape_inline_review(page: Page, evidence: Path) -> None:
    inline_wager_review(page, evidence, 1, "$2.42", "$2.43", allow_adjacent=True)


def compact_landscape_review(page: Page, evidence: Path) -> None:
    inline_wager_review(page, evidence, 10000, "$24,243.83", "$24,297.65", allow_adjacent=True)
    title = page.locator(".graded-verdict-heading .verdict-title > span:first-child")
    assert title.evaluate("node => node.scrollWidth <= node.clientWidth + 1"), "Landscape grade title is clipped"
    assert page.locator(".machine-readout").evaluate("""row => {
      const controls = [...row.querySelectorAll('.play-progress > span, #mrBet, #mrDenom')];
      const boxes = controls.map(control => control.getBoundingClientRect());
      const bounds = row.getBoundingClientRect();
      return boxes.every((box, index) =>
        box.width > 0 && box.height > 0 && box.top >= bounds.top && box.bottom <= bounds.bottom &&
        box.left >= bounds.left && box.right <= bounds.right &&
        boxes.slice(index + 1).every(next => box.right <= next.left + 1 || next.right <= box.left + 1 ||
          box.bottom <= next.top + 1 || next.bottom <= box.top + 1)
      );
    }"""), "Landscape streak, accuracy or wager text overlaps"


def compact_pair_review(page: Page, evidence: Path) -> None:
    quiz_entry(page, evidence, "Single-Discard Flips", "LOCK HAND A")
    page.evaluate("window.scrollTo(0, 0)")
    action = page.locator("#checkBtn")
    for label in ("LOCK HAND A", "HAND B"):
        expect(action).to_have_text(label)
        viewport_tap(page, action, minimum_height=44)
    expect(action).to_have_text("GRADE PAIR")
    position = hand_position(page)
    viewport_tap(page, action, minimum_height=44)
    assert hand_position(page) == position, "Grading the pair moved the hand or page"
    inline_feedback_above_cards(page)
    expect(action).to_be_in_viewport(ratio=1)
    page.screenshot(path=evidence / "very-short-pair-grade.png")


def pair_gate(page: Page, evidence: Path) -> None:
    quiz_entry(page, evidence, "Single-Discard Flips", "LOCK HAND A")
    locked = page.get_by_role("button", name="LOCK HAND A", exact=True)
    viewport_tap(page, locked, minimum_height=44)
    expect(page.get_by_role("button", name="Show EVs", exact=True)).to_have_count(0)
    expect(page.get_by_role("button", name="Review pair EVs", exact=True)).to_have_count(0)
    expect(page.locator("#verdictBox .inline-review")).to_have_count(0)
    open_pays_before_grade(page)
    viewport_tap(page, page.get_by_role("button", name="HAND B", exact=True), minimum_height=44)
    expect(page.get_by_role("button", name="Show EVs", exact=True)).to_have_count(0)
    expect(page.locator("#verdictBox .inline-review")).to_have_count(0)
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
    viewport_tap(page, page.get_by_role("button", name="NEXT PAIR", exact=True), minimum_height=44)
    expect(page.get_by_role("button", name="LOCK HAND A", exact=True)).to_be_in_viewport(ratio=1)
    expect(page.locator("#quizRunMeta")).to_have_text(re.compile(r"^2/\d+ · A$"))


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


def cabinet_portrait(page: Page, evidence: Path) -> None:
    restore_deal(page, ["6c", "3c", "Ad", "Qs", "4s"], 0)
    expect(page.locator(".app")).to_have_css("background-color", "rgb(9, 9, 143)")
    action = page.locator("#checkBtn")
    expect(action).to_have_css("color", "rgb(21, 17, 6)")
    expect(action).to_have_css("background-image", re.compile(r"linear-gradient.*255, 223, 38"))
    expect(action).to_have_css("box-shadow", re.compile(r"inset"))

    backs = page.locator(".cabinet-backs")
    if page.viewport_size["height"] >= 821:
        expect(backs).to_be_visible()
        expect(backs).to_have_attribute("aria-hidden", "true")
        expect(backs).to_have_css("pointer-events", "none")
        mini_pays = page.locator("#machinePays")
        expect(mini_pays).to_have_css("border-top-color", "rgb(255, 98, 70)")
        expect(mini_pays.get_by_role("cell").first).to_have_css("background-color", "rgb(244, 203, 45)")
    else:
        expect(backs).to_be_hidden()

    cards = page.locator("#cardsGrid .card-slot")
    card_images = cards.locator(".card-img")
    expect(card_images).to_have_count(5)
    page.wait_for_function("""() => [...document.querySelectorAll('#cardsGrid .card-img')].every(
      card => card.complete && card.naturalWidth === 240 && card.naturalHeight === 349
    )""")
    position = hand_position(page)
    action_box = action.bounding_box()
    page.screenshot(path=evidence / "cabinet-before.png")

    pays = page.locator("#evsBtn")
    viewport_tap(page, pays, minimum_height=44)
    row = page.locator("#payMarquee .pt-row").filter(has_text="ROYAL FLUSH").first
    payout = row.get_by_role("cell")
    expect(payout).to_have_text("4000")
    expect(payout).to_have_css("background-color", "rgb(244, 203, 45)")
    expect(payout).to_have_css("color", "rgb(21, 17, 6)")
    page.screenshot(path=evidence / "cabinet-paytable.png")
    page.keyboard.press("Escape")
    expect(pays).to_be_focused()

    viewport_tap(page, cards.nth(0))
    viewport_tap(page, cards.nth(2))
    expect(page.locator("#cardsGrid .held")).to_have_count(2)
    page.screenshot(path=evidence / "cabinet-held.png")
    viewport_tap(page, action, minimum_height=56)
    expect(action).to_have_text("DEAL")
    expect(backs).to_have_count(0)
    inline_feedback_above_cards(page)
    graded = hand_position(page)
    assert graded["pageScroll"] == position["pageScroll"]
    assert [card[2:] for card in graded["cards"]] == [card[2:] for card in position["cards"]]
    assert action.bounding_box() == action_box, "The cabinet moved Draw while grading"
    if page.viewport_size["width"] <= 359:
        report = page.locator("#verdictBox")
        expect(report.locator(".review-extra:not([data-cost])")).to_be_hidden()
        report_bottom = report.bounding_box()["y"] + report.bounding_box()["height"]
        cost = report.locator("[data-cost]").bounding_box()
        assert cost and cost["y"] + cost["height"] <= report_bottom, "Compact grade cost clips"
    page.screenshot(path=evidence / "cabinet-graded.png")


def deck_art_portrait(page: Page, evidence: Path) -> None:
    restore_deal(page, ["Jd", "Qh", "Kc", "As", "5c"], 0)
    cards = page.locator("#cardsGrid .card-slot")
    names = ["Jack of diamonds", "Queen of hearts", "King of clubs", "Ace of spades", "5 of clubs"]
    for card, name in zip(cards.all(), names, strict=True):
        expect(card).to_have_accessible_name(name)
        expect(card).to_be_in_viewport(ratio=1)

    page.wait_for_function("""() => {
      const images = [...document.querySelectorAll('#cardsGrid .card-img')];
      return images.length === 5 && images.every(image =>
        image.complete && image.naturalWidth === 240 && image.naturalHeight === 349);
    }""")
    artwork = cards.evaluate_all("""cards => cards.map((card, index) => {
      const canvas = document.createElement("canvas");
      canvas.width = 240;
      canvas.height = 349;
      const ctx = canvas.getContext("2d", {willReadFrequently: true});
      ctx.drawImage(card.querySelector(".card-img"), 0, 0);
      const suitColor = index < 2 ? [201, 24, 19] : [8, 8, 9];
      const portraitGold = index === 3 ? [249, 206, 56] : [255, 209, 59];
      function countColor(x, y, width, height, [r, g, b]) {
        const pixels = ctx.getImageData(x, y, width, height).data;
        let count = 0;
        for (let i = 0; i < pixels.length; i += 4) {
          if (pixels[i] === r && pixels[i + 1] === g && pixels[i + 2] === b) count++;
        }
        return count;
      }
      return {
        corner: countColor(12, 12, 64, 76, suitColor),
        pip: countColor(36, 180, 175, 159, suitColor),
        gold: countColor(94, 14, 134, 160, portraitGold)
      };
    })""")
    assert all(card["corner"] > 900 and card["pip"] > 6000 for card in artwork), artwork
    assert all(card["gold"] > 25 for card in artwork[:4]) and artwork[4]["gold"] == 0, artwork
    action = page.locator("#checkBtn")
    hand = hand_position(page)
    action_box = action.bounding_box()
    page.screenshot(path=evidence / "deck-ready.png")

    viewport_tap(page, cards.nth(3))
    expect(page.get_by_role("button", name="Ace of spades held")).to_be_in_viewport(ratio=1)
    expect(page.locator("#cardsGrid .held")).to_have_count(1)
    page.screenshot(path=evidence / "deck-held.png")
    viewport_tap(page, action, minimum_height=56)
    expect(action).to_have_text("DEAL")
    inline_feedback_above_cards(page)
    grade = hand_position(page)
    assert grade["pageScroll"] == hand["pageScroll"]
    assert [card[2:] for card in grade["cards"]] == [card[2:] for card in hand["cards"]]
    assert action_box == action.bounding_box(), "The deck artwork moved Draw while grading"
    page.screenshot(path=evidence / "deck-graded.png")


def wider_portrait_cards(page: Page, evidence: Path) -> None:
    restore_deal(page, ["5c", "Jh", "Qh", "Ks", "Ah"], 0)
    slots = card_buttons(page)
    faces = slots.locator(".card-face")
    expect(faces).to_have_count(5)
    viewport = page.viewport_size
    assert viewport is not None
    width, height = viewport["width"], viewport["height"]
    draw = page.get_by_role("button", name="DRAW", exact=True)
    action_box = draw.bounding_box()
    boxes = [face.bounding_box() for face in faces.all()]
    assert all(box is not None for box in boxes)
    assert all(box["y"] >= 0 and box["y"] + box["height"] <= height for box in boxes)
    assert boxes[0]["x"] <= 4 and boxes[-1]["x"] + boxes[-1]["width"] >= width - 4
    assert all(box["width"] >= (width - 28) / 5 for box in boxes)
    gaps = [right["x"] - left["x"] - left["width"] for left, right in zip(boxes, boxes[1:])]
    assert all(4.95 <= gap <= 5.05 for gap in gaps), gaps
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    art_widths = faces.locator("img").evaluate_all("images => images.map(image => image.getBoundingClientRect().width)")
    assert all(art >= box["width"] - 2.1 for art, box in zip(art_widths, boxes))
    page.screenshot(path=evidence / "wider-cards-ready.png")

    # Inside the playable row, a visual gutter belongs to the card on its left.
    y = boxes[0]["y"] + boxes[0]["height"] / 2
    for i, box in enumerate(boxes[:-1]):
        for offset in (0.75, gaps[i] / 2, gaps[i] - 0.75):
            x = box["x"] + box["width"] + offset
            page.touchscreen.tap(x, y)
            assert_held_cards(slots, [i], f"Touch in gutter {i + 1}")
            page.touchscreen.tap(x, y)
            assert_held_cards(slots, [], f"Second touch in gutter {i + 1}")
    second = boxes[1]
    center = second["x"] + second["width"] / 2
    page.touchscreen.tap(center, second["y"] - 15)
    assert_held_cards(slots, [], "Outside the upper card tap band")
    page.touchscreen.tap(center, second["y"] - 13)
    assert_held_cards(slots, [1], "Inside the upper card tap band")
    page.touchscreen.tap(center, second["y"] - 13)
    assert_held_cards(slots, [], "Second touch in the upper card tap band")
    page.touchscreen.tap(center, second["y"] + second["height"] + 1.5)
    assert_held_cards(slots, [], "Just below the card face")
    expect(draw).to_be_visible()
    for index, box in enumerate(boxes):
        page.touchscreen.tap(box["x"] + 2, y)
        expect(slots.nth(index)).to_have_attribute("aria-pressed", "true")
        expect(page.locator("#cardsGrid .held")).to_have_count(index + 1)
    page.screenshot(path=evidence / "wider-cards-held.png")
    for index, box in enumerate(boxes):
        page.touchscreen.tap(box["x"] + box["width"] - 2, y)
        expect(slots.nth(index)).to_have_attribute("aria-pressed", "false")
        expect(page.locator("#cardsGrid .held")).to_have_count(4 - index)

    page.touchscreen.tap(boxes[0]["x"] + 2, y)
    viewport_tap(page, draw, minimum_height=56)
    deal = page.get_by_role("button", name="DEAL", exact=True)
    expect(deal).to_be_in_viewport(ratio=1)
    expect(slots.first).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#cardsGrid .held")).to_have_count(1)
    inline_feedback_above_cards(page)
    assert deal.bounding_box() == action_box
    assert [face.bounding_box() for face in faces.all()] == boxes, "The wider faces moved when grading"
    page.screenshot(path=evidence / "wider-cards-graded.png")


def write_play_trace(page: Page, evidence: Path, name: str, observations: dict, screenshots: list[str]) -> None:
    loads = HTML_LOADS.get()
    report = {
        "htmlSha256": loads[0] if loads else None,
        "engine": page.context.browser.browser_type.name,
        "viewport": page.viewport_size,
        **observations,
        "screenshotsSha256": {image: sha256((evidence / image).read_bytes()).hexdigest() for image in screenshots},
    }
    (evidence / name).write_text(json.dumps(report, indent=2) + "\n")


def playfield_geometry(page: Page) -> dict:
    return page.evaluate("""() => {
      const box = (selector) => {
        const {x, y, width, height} = selector.getBoundingClientRect();
        return {x, y, width, height};
      };
      return {
        draw: box(document.querySelector('#checkBtn')),
        cards: [...document.querySelectorAll('#cardsGrid .card-face')].map(box),
        scrollY,
      };
    }""")


def phone_reach_flow(page: Page, evidence: Path, *, tall: bool) -> None:
    restore_deal(page, ROYAL_REVIEW_DEAL, 0)
    width, height = page.viewport_size["width"], page.viewport_size["height"]
    action = page.locator("#checkBtn")
    cards = card_buttons(page)
    expect(action).to_have_text("DRAW")
    expect(action).to_be_in_viewport(ratio=1)
    for card in cards.all():
        expect(card).to_be_in_viewport(ratio=1)
    frames = {"ready": playfield_geometry(page)}
    ready = frames["ready"]
    draw = ready["draw"]
    draw_inset = height - draw["y"] - draw["height"]
    face = ready["cards"][0]
    card_gap = draw["y"] - face["y"] - face["height"]
    minimum_height = 44 if width > height else 88 if height >= 800 else 56
    observations = {"frames": frames, "drawBottomInsetPx": draw_inset, "cardToDrawGapPx": card_gap}
    screenshots = ["ready.png"]
    page.screenshot(path=evidence / screenshots[0])
    write_play_trace(page, evidence, "reach-metrics.json", observations, screenshots)
    assert draw["height"] >= minimum_height and draw["width"] >= width - (50 if width > height else 24)
    assert len(ready["cards"]) == 5 and all(
        card["width"] >= ((width - 28) / 5 if width < height else 44) and
        abs(card["height"] / card["width"] - 349 / 240) <= 0.02 for card in ready["cards"]
    ), "A card face was made smaller or distorted."
    assert ready["scrollY"] == 0, "The playfield required an initial scroll."
    if tall:
        minimum_lift = {800: 8, 812: 12, 844: 18, 932: 20}[height]
        lifted = draw_inset - 12  # The exact mobile predecessor leaves a 12px bottom inset on these screens.
        assert lifted >= minimum_lift, f"Tall portrait Draw remained within the pre-lift bottom region (inset {draw_inset:.2f}px)."
        assert lifted <= 32, f"Draw moved too far upward ({lifted:.2f}px)."
        original_gap = 9 if height <= 820 else 14
        assert abs(card_gap - original_gap) <= 1, f"The cards did not move together with Draw (gap {card_gap:.2f}px)."
    else:
        expected = 6 if width > height or height <= 570 else 12
        assert abs(draw_inset - expected) <= 0.5, f"Draw moved outside its usual edge inset ({draw_inset:.2f}px)."

    for index in (0, 4):
        viewport_tap(page, cards.nth(index), minimum_height=44)
    assert_held_cards(cards, [0, 4])
    frames["held"] = playfield_geometry(page)
    screenshots.append("held.png")
    page.screenshot(path=evidence / screenshots[-1])
    viewport_tap(page, action, minimum_height=minimum_height)
    expect(action).to_have_text("DEAL")
    inline_feedback_above_cards(page, allow_adjacent=width > height)
    frames["graded"] = playfield_geometry(page)
    screenshots.append("graded.png")
    page.screenshot(path=evidence / screenshots[-1])
    viewport_tap(page, action, minimum_height=minimum_height)
    expect(action).to_have_text("DRAW")
    assert_held_cards(cards, [])
    frames["next"] = playfield_geometry(page)
    screenshots.append("next.png")
    page.screenshot(path=evidence / screenshots[-1])
    write_play_trace(page, evidence, "reach-metrics.json", observations, screenshots)
    for phase, geometry in frames.items():
        assert geometry == ready, f"The playfield moved or resized in the {phase} state."


def tall_phone_reach(page: Page, evidence: Path) -> None:
    phone_reach_flow(page, evidence, tall=True)


def standard_phone_reach(page: Page, evidence: Path) -> None:
    phone_reach_flow(page, evidence, tall=False)


def enlarged_phone_reach(page: Page, evidence: Path) -> None:
    stub_enlarged_system_font(page)
    restore_deal(page, ROYAL_REVIEW_DEAL, 0)
    expect(page.locator("body")).to_have_class(re.compile(r"\bsystem-large-text\b"))
    action = page.locator("#checkBtn")
    first = card_buttons(page).first
    ready = playfield_geometry(page)
    bottom = page.viewport_size["height"] - ready["draw"]["y"] - ready["draw"]["height"]
    assert 3.5 <= bottom <= 4.5 and ready["draw"]["height"] >= 88, "Enlarged Draw lost its pinned placement."
    for card in card_buttons(page).all():
        expect(card).to_be_in_viewport(ratio=1)
    viewport_tap(page, first, minimum_height=44)
    assert_held_cards(card_buttons(page), [0])
    viewport_tap(page, action, minimum_height=88)
    expect(action).to_have_text("DEAL")
    expect(action).to_be_in_viewport(ratio=1)
    assert action.bounding_box() == ready["draw"], "Grading moved pinned Draw with enlarged text."
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    explanation = page.locator("#verdictBox .inline-review")
    explanation.scroll_into_view_if_needed()
    expect(explanation).to_be_in_viewport(ratio=1)
    assert explanation.evaluate("""element => element.getBoundingClientRect().bottom <=
      document.querySelector('#checkBtn').getBoundingClientRect().top""")
    page.screenshot(path=evidence / "enlarged-grade.png")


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
    highlight = page.locator("#cardsGrid .best-outline")
    expect(highlight).to_have_count(1)
    expect(highlight).to_have_attribute("aria-label", "Ace of spades held, best hold")
    expect(page.locator("#playStreak")).to_have_text("1")
    expect(page.locator("#playEvAccuracy")).to_have_text("100%")
    why = page.get_by_role("button", name="Why?", exact=True)
    explanation, _ = open_review(page, why, "Why this hold wins")
    expect(explanation).to_contain_text("2 holds tie for best")
    exact = f"{86677 / 35673:.6f}"
    expect(explanation).to_contain_text(f"A♠ averages {exact} credits per hand")
    expect(explanation).to_contain_text(f"K♥ averages {exact}")
    page.screenshot(path=evidence / "tied-explanation.png")


def tied_wrong_hold(page: Page, evidence: Path) -> None:
    restore_deal(page, ["2s", "6s", "Ts", "Kh", "Ad"], 0)
    for name in ("King of hearts", "Ace of diamonds"):
        viewport_tap(page, page.get_by_role("button", name=name, exact=True))
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    expect(page.get_by_text("Close miss", exact=True)).to_be_visible()
    expect(page.locator("#cardsGrid .best-outline")).to_have_count(1)
    expect(page.locator("#cardsGrid .close-outline")).to_have_count(1)
    expect(page.locator("#cardsGrid .best-outline.close-outline")).to_have_count(0)
    expect(page.locator("#playStreak")).to_have_text("0")
    expect(page.locator("#playEvAccuracy")).to_have_text("99.74%")
    show = page.get_by_role("button", name="Show EVs", exact=True)
    viewport_tap(page, show)
    chart = page.get_by_role("dialog", name="Exact Hold EVs")
    expect(chart.get_by_role("row")).to_have_count(33)
    best = chart.locator("tr.is-best")
    expect(best).to_have_count(2)
    for name in ("King of hearts", "Ace of diamonds"):
        row = best.filter(has=page.get_by_role("img", name=name, exact=True))
        expect(row.get_by_role("img")).to_have_count(1)
        expect(row).to_contain_text("0.4050")
    expect(chart.locator("tr.is-user")).to_have_class(re.compile(r"\bis-close\b"))
    expect(chart.locator("tr.is-user")).to_contain_text("-0.0011")
    page.screenshot(path=evidence / "non-nested-tied-evs.png")


def checker_tied_holds(page: Page, evidence: Path) -> None:
    viewport_tap(page, page.get_by_role("tab", name="Checker", exact=True))
    deck = page.get_by_role("group", name="Full deck, pick five cards")
    for name in ("2 of spades", "6 of spades", "10 of spades", "King of hearts", "Ace of diamonds"):
        card = deck.get_by_role("button", name=name, exact=True)
        card.evaluate("node => node.scrollIntoView({block: 'center'})")
        viewport_tap(page, card)
    verdict = page.locator("#verdictBox")
    expect(verdict.get_by_role("img", name="King of hearts", exact=True)).to_be_visible()
    expect(verdict.get_by_role("img", name="Ace of diamonds", exact=True)).to_be_visible()
    expect(verdict).to_contain_text("2 holds have the same EV")
    expect(page.locator("#cardsGrid .best-outline")).to_have_count(1)
    verdict.evaluate("node => node.scrollIntoView({block: 'center'})")
    page.screenshot(path=evidence / "checker-non-nested-tie.png")


def standard_wager_estimates(page: Page, evidence: Path) -> None:
    viewport_tap(page, page.get_by_role("button", name="MENU", exact=True))
    settings = page.get_by_role("dialog", name="Game & settings")
    aggregate = settings.locator("#rtpLine")
    expect(aggregate).to_contain_text("Return 98.7864%")
    expect(aggregate).to_contain_text("SD $32.29/hand")
    settings.locator("#gameSelect").select_option("bp_8_5")
    settings.get_by_role("button", name="Bet Max", exact=True).tap()
    expect(aggregate).to_contain_text("Return 99.17%")
    expect(aggregate).to_contain_text("SD $22.86/hand")
    settings.locator("#gameSelect").select_option("job_9_5")
    expect(aggregate).to_contain_text("Return 98.45%")
    expect(aggregate).to_contain_text("SD $22.08/hand")
    expect(aggregate).to_contain_text("Optimal play at 5 coins")
    settings.get_by_role("button", name="1 coin", exact=True).tap()
    expect(aggregate).to_contain_text("Return 97.22%")
    expect(aggregate).to_contain_text("SD $2.20/hand")
    expect(aggregate).to_contain_text("Net EV -$0.03/hand")
    expect(aggregate).to_contain_text("Optimal play at 1 coin with the reduced royal payout")
    aggregate.scroll_into_view_if_needed()
    page.screenshot(path=evidence / "reduced-royal-aggregate.png")


def custom_wager_summary(page: Page, evidence: Path) -> None:
    viewport_tap(page, page.get_by_role("button", name="MENU", exact=True))
    settings = page.get_by_role("dialog", name="Game & settings")
    settings.locator(".custom-pt-editor > summary").tap()
    for payout in settings.locator("#customPtBox input[type=number]").all():
        payout.fill("0")
    settings.locator("#pt_rf").fill("25000")
    settings.get_by_role("button", name="Save & Apply", exact=True).tap()
    expect(settings.locator("#customPtSavedMsg")).to_have_text("Paytable applied.")
    aggregate = settings.locator("#rtpLine")
    expect(aggregate).to_contain_text("Custom return, SD and net EV require a full strategy calculation")
    expect(aggregate.locator("b")).to_have_count(0)
    settings.get_by_role("button", name="Close", exact=True).tap()
    restore_deal(page, ["Ts", "Js", "Qs", "Ks", "As"], 31, 0.25)
    viewport_tap(page, page.get_by_role("button", name="DRAW", exact=True), minimum_height=44)
    expect(page.locator("[data-best-payout]")).to_have_attribute("data-best-payout", "125000")
    expect(page.locator("[data-best-payout]")).to_contain_text("$31,250.00 / hand")
    show = page.get_by_role("button", name="Show EVs", exact=True)
    viewport_tap(page, show)
    chart = page.get_by_role("dialog", name="Exact Hold EVs")
    best = chart.locator("tr.is-best")
    expect(best.get_by_role("img")).to_have_count(5)
    expect(best).to_contain_text("$31,250.00")
    page.screenshot(path=evidence / "custom-royal-evs.png")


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
        accessible_name = f"{name}, best hold" if picked == 5 else name
        expect(page.get_by_role("group", name="Dealt 5-card hand").get_by_role(
            "button", name=accessible_name, exact=True)).to_be_visible()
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
        viewport_tap(page, draw, minimum_height=44)
        inline_feedback_above_cards(page)
        retest = verdict.get_by_text("Retests 1/2" if count == 1 else "Retest complete", exact=True)
        expect(retest).to_be_in_viewport(ratio=1)
        expect(accuracy).to_have_text("100%")
        expect(streak).to_have_text(str(count))
        if count == 1:
            check_chart(page, page.get_by_role("button", name="Show EVs", exact=True), evidence / "replay-chart.png")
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
    response = page.goto(url)
    loads = HTML_LOADS.get()
    if loads is not None:
        if response is None or not response.ok:
            raise RuntimeError(f"Cannot identify the tested HTML at {url}")
        digest = sha256(response.body()).hexdigest()
        if loads and digest != loads[0]:
            raise RuntimeError(f"The trainer HTML changed during the browser suite at {url}")
        loads.append(digest)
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
    if (width, height) in plan.PORTRAIT + plan.LANDSCAPE:
        collect(checks, f"{tag} {plan.TITLE_LAYOUT}", lambda: phone_layout(page, width, height))
    if collect(checks, f"{tag} {plan.TRAINER_FIRST_FOLD}", lambda: trainer_journey(page, evidence)):
        if not collect(checks, f"{tag} {plan.TRAINER_REVIEW}", lambda: review_trainer(page, evidence)):
            if page.get_by_role("button", name="Show EVs", exact=True).count() == 0:
                pays = page.get_by_role("button", name="SEE PAYS / EVs", exact=True)
                collect(checks, f"{tag} legacy paytable route to 32 EV rows", lambda: check_chart(page, pays, evidence / "legacy-chart.png"))
    page.close()


def collect_quizzes(browser: Browser, url: str, dest: Path, checks: list[dict[str, str]]) -> None:
    engine = browser.browser_type.name
    for width, height in plan.PAIRED_QUIZ_SIZES:
        evidence = dest / f"{engine}-quiz-{width}x{height}"
        evidence.mkdir(parents=True, exist_ok=True)
        page = new_page(browser, width, height, url)
        collect(checks, plan.name(engine, width, height, plan.PAIRED_QUIZ), lambda: pair_gate(page, evidence))
        page.close()
    evidence = dest / f"{engine}-quiz-middle-320x488"
    evidence.mkdir(parents=True, exist_ok=True)
    page = new_page(browser, *plan.NORMAL_QUIZ_SIZE, url)
    collect(checks, plan.name(engine, *plan.NORMAL_QUIZ_SIZE, plan.NORMAL_QUIZ),
            lambda: quiz_entry(page, evidence, "Middle Holds", "DRAW"))
    page.close()


def collect_details(browser: Browser, url: str, dest: Path, checks: list[dict[str, str]], *, landscape: bool) -> None:
    engine = browser.browser_type.name
    hint_cases = plan.HINT_CASES + (plan.LANDSCAPE_HINT_CASES if landscape else [])
    for width, height, denom in hint_cases:
        evidence = dest / f"{engine}-{width}x{height}-why-{denom}"
        evidence.mkdir(parents=True, exist_ok=True)
        page = new_page(browser, width, height, url)
        collect(checks, plan.name(engine, width, height, plan.hint_label(denom)),
                lambda: trainer_hint(page, evidence, denom))
        page.close()
    detail_cases = plan.DETAIL_CASES + (plan.LANDSCAPE_DETAILS if landscape else [])
    collect_detail_cases(browser, url, dest, checks, detail_cases)


def collect_detail_cases(browser: Browser, url: str, dest: Path, checks: list[dict[str, str]],
                         detail_cases: list[tuple[int, int, str, str]]) -> None:
    engine = browser.browser_type.name
    for width, height, label, handler in detail_cases:
        journey = globals()[handler]
        evidence = dest / f"{engine}-{width}x{height}-{label.lower().replace(' ', '-')}"
        evidence.mkdir(parents=True, exist_ok=True)
        page = new_page(browser, width, height, url)
        collect(checks, plan.name(engine, width, height, label), lambda: journey(page, evidence))
        page.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("target", help="Live URL or path to an exact HTML artifact")
    parser.add_argument("--evidence", required=True, type=Path)
    profiles = parser.add_mutually_exclusive_group()
    profiles.add_argument("--portrait-only", dest="profile", action="store_const", const="portrait-only")
    profiles.add_argument("--hold-gesture-baseline", dest="profile", action="store_const", const="hold-gesture-baseline",
                          help="Run the two Hold regressions against the previous release.")
    profiles.add_argument("--browser-selection-parity-baseline", dest="profile", action="store_const",
                          const="browser-selection-parity-baseline",
                          help="Run the observed Perfect Draw selection cases against the trainer.")
    profiles.add_argument("--rapid-deal-baseline", dest="profile", action="store_const",
                          const="rapid-deal-baseline",
                          help="Run immediate next-hand cases against the shipped timing guard.")
    profiles.add_argument("--finish-three-baseline", dest="profile", action="store_const",
                          const="finish-three-baseline",
                          help="Run reach, Last hand and sound cases against the pre-update trainer.")
    parser.set_defaults(profile="full")
    args = parser.parse_args()
    portrait_only = args.profile == "portrait-only"
    focused = {
        "hold-gesture-baseline": plan.GESTURE_REGRESSION_CASES,
        "browser-selection-parity-baseline": plan.SELECTION_PARITY_REGRESSION_CASES,
        "rapid-deal-baseline": plan.RAPID_DEAL_REGRESSION_CASES,
        "finish-three-baseline": plan.FINISH_THREE_REGRESSION_CASES,
    }.get(args.profile)
    expect.set_options(timeout=1800)
    dest = args.evidence.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    url = args.target if "://" in args.target else Path(args.target).resolve().as_uri()
    checks: list[dict[str, str]] = []
    runner = Path(__file__)
    case_plan = Path(plan.__file__)
    runner_sha = sha256(runner.read_bytes()).hexdigest()
    plan_sha = sha256(case_plan.read_bytes()).hexdigest()
    loads: list[str] = []
    token = HTML_LOADS.set(loads)
    try:
        with sync_playwright() as playwright:
            for engine_name in plan.ENGINES:
                engine = getattr(playwright, engine_name)
                browser = engine.launch()
                if focused:
                    collect_detail_cases(browser, url, dest, checks, focused)
                    browser.close()
                    continue
                shapes = plan.PORTRAIT if portrait_only else plan.PORTRAIT + plan.LANDSCAPE + plan.DESKTOP
                for width, height in shapes:
                    collect_trainer(browser, url, dest / f"{engine.name}-{width}x{height}", width, height, checks)
                collect_quizzes(browser, url, dest, checks)
                collect_details(browser, url, dest, checks, landscape=not portrait_only)
                browser.close()
    finally:
        HTML_LOADS.reset(token)
    if not loads or sha256(runner.read_bytes()).hexdigest() != runner_sha or sha256(case_plan.read_bytes()).hexdigest() != plan_sha:
        raise RuntimeError("The browser suite did not identify one stable runner and HTML artifact")
    results = dest / "results.json"
    results_bytes = (json.dumps(checks, indent=2) + "\n").encode()
    results.write_bytes(results_bytes)
    provenance = {
        "schemaVersion": 2,
        "profile": args.profile,
        "htmlSha256": loads[0],
        "resultsSha256": sha256(results_bytes).hexdigest(),
        "runnerSha256": runner_sha,
        "planSha256": plan_sha,
        "checkCount": len(checks),
        "documentsLoaded": len(loads),
    }
    results.with_suffix(".provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    failures = sum(check["result"] == "FAIL" for check in checks)
    print(f"{len(checks) - failures} passed, {failures} failed")
    if focused:
        expected = {plan.name(engine, width, height, label) for engine in plan.ENGINES
                    for width, height, label, _ in focused}
        if len(checks) != len(expected) or {check["name"] for check in checks} != expected:
            raise RuntimeError("The focused browser suite did not run every planned case")
    elif not failures and not portrait_only and {check["name"] for check in checks} != plan.plan_names():
        raise RuntimeError("The browser suite did not run every planned case")
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
