"""Verify the older Android WebView viewport compatibility release."""

from collections.abc import Callable
from hashlib import sha256
import json
from math import isfinite
from os.path import commonprefix
from pathlib import Path
import re

from verify_offline_web_app import (
    OFFLINE_WEB_APP_PREDECESSOR_APK, OFFLINE_WEB_APP_PREDECESSOR_HTML, requires_offline_web_app_regression_results,
)


LEGACY_VIEWPORT_RELEASE = "1.8.25"
LEGACY_VIEWPORT_PREDECESSOR_VERSION = "1.8.24"
LEGACY_VIEWPORT_PREDECESSOR_COMMIT = "8feddbe8509a8e09d5cd1d231d5ef10cc50f2f3f"
LEGACY_VIEWPORT_PREDECESSOR_HTML = "299f7135cce1c0cc713f805b1682451b62284b88db4e21b1300e38751166fa1a"
LEGACY_VIEWPORT_PREDECESSOR_APK = "09c42d397eae4e09c5d0ce7bdcdd2432e8bd43e61f775919e37b2b479bcd65e3"
LEGACY_VIEWPORT_NATIVE_PREDECESSOR = (LEGACY_VIEWPORT_PREDECESSOR_VERSION, LEGACY_VIEWPORT_PREDECESSOR_APK)
LEGACY_VIEWPORT_RUNNER = "audit_legacy_viewport.py"
LEGACY_NATIVE_RUNNER = "android/audit_legacy_webview.py"
LEGACY_NATIVE_UPGRADE_RUNNER = "android/audit_legacy_webview_upgrade.py"
LEGACY_NATIVE_UPGRADE_EVIDENCE = "legacy-native-upgrade"
LEGACY_VIEWPORT_PROOF_SOURCES = (LEGACY_VIEWPORT_RUNNER, LEGACY_NATIVE_RUNNER)
LEGACY_NATIVE_EVIDENCE = "legacy-native"
LEGACY_ANDROID_API = 31
LEGACY_WEBVIEW_VERSION = "91.0.4472.114"
LEGACY_AVD = "VPBudgetLegacyAudit"
ANDROID_PACKAGE = "com.vphold.trainer.ev"
LEGACY_BASELINE_EVIDENCE = "legacy-viewport-baseline"
LEGACY_CANDIDATE_EVIDENCE = "legacy-viewport"

QA = Path(__file__).resolve().parent
PNG = b"\x89PNG\r\n\x1a\n"
BROWSERS = ("chromium", "webkit")
CASE_SIZES = {
    "legacy": ((240, 400), (280, 360), (320, 560), (360, 640)),
    "modern": ((320, 560), (390, 844)),
}
EXPECTED_CASES = {
    (engine, f"{mode}-{width}x{height}"): (mode, width, height)
    for engine in BROWSERS for mode, sizes in CASE_SIZES.items() for width, height in sizes
}

LEGACY_ARRAY_SUBSTITUTIONS = tuple(
    (name + b".at(-1)", name + b"[" + name + b".length - 1]")
    for name in (b"names", b"factors", b"quizRunEntries")
)


def require(condition: bool, detail: str) -> None:
    if not condition:
        raise ValueError(detail)


def digest(content: bytes) -> str:
    return sha256(content).hexdigest()


def requires_legacy_viewport_results(version: str) -> bool:
    return version == LEGACY_VIEWPORT_RELEASE


def requires_legacy_viewport_regression_results(version: str) -> bool:
    return requires_legacy_viewport_results(version) or requires_offline_web_app_regression_results(version)


def verify_legacy_viewport_predecessor(commit: str, html: bytes) -> None:
    require(commit == LEGACY_VIEWPORT_PREDECESSOR_COMMIT and digest(html) == LEGACY_VIEWPORT_PREDECESSOR_HTML,
            "The older WebView layout gate must use the exact published 1.8.24 predecessor.")


def split_trainer_style(html: bytes) -> tuple[bytes, bytes, bytes]:
    require(html.count(b"<style>") == html.count(b"</style>") == 1,
            "The trainer must include exactly one inline stylesheet.")
    before, style = html.split(b"<style>", 1)
    css, after = style.split(b"</style>", 1)
    return before, css, after


def verify_css_only_fallback(previous: bytes, candidate: bytes) -> None:
    old_head, old_css, old_body = split_trainer_style(previous)
    head, css, body = split_trainer_style(candidate)
    old_version = b'<meta name="vp-trainer-version" content="1.8.24" />'
    release_version = b'<meta name="vp-trainer-version" content="1.8.25" />'
    require(old_head.count(old_version) == 1 and old_head.replace(old_version, release_version, 1) == head,
            "The older WebView release must preserve the document head and advance only the version marker.")
    verify_legacy_array_compatibility(old_body, body)
    verify_fallback_stylesheet(old_css, css)


def verify_legacy_array_compatibility(before: bytes, after: bytes) -> None:
    expected = before
    for modern, legacy in LEGACY_ARRAY_SUBSTITUTIONS:
        require(before.count(modern) == 1 and before.count(legacy) == 0,
                "The older WebView release must identify the original indexed access.")
        if legacy in after:
            expected = expected.replace(modern, legacy, 1)
    require(after == expected, "The older WebView release must preserve the markup, audio and grading code except for the three equivalent array reads.")


def verify_fallback_stylesheet(before: bytes, after: bytes) -> None:
    start = len(commonprefix((before, after)))
    length = len(after) - len(before)
    inserted = after[start:start + length]
    require(length > 0 and after[:start] + after[start + length:] == before and
            inserted.count(b"@supports not (height: 100svh)") == 1,
            "The older WebView release must add one targeted viewport fallback and preserve the original stylesheet.")


def read_report(content: bytes) -> dict:
    report = json.loads(content)
    require(isinstance(report, dict), "Legacy viewport evidence must be a JSON object.")
    return report


def is_digest(value: str) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{64}", value))


def number(value: float) -> bool:
    return type(value) in (int, float) and isfinite(value)


def dimensions(box: list) -> bool:
    return isinstance(box, list) and len(box) == 4 and all(number(value) for value in box)


def geometry_boxes(layout: dict) -> list[list]:
    require(isinstance(layout, dict) and all(
        isinstance(layout.get(name), list) and len(layout[name]) == 5 for name in ("faces", "slots")),
        "The viewport report must identify the five card faces and five touch slots.")
    boxes = [layout.get("tabs"), layout.get("modePanel"), *layout["faces"], *layout["slots"], layout.get("draw")]
    require(all(dimensions(box) for box in boxes), "The legacy viewport proof must include complete measured bounds.")
    return boxes


def check_painted_layout(state: dict, width: int, height: int) -> None:
    require(isinstance(state, dict), "The legacy viewport proof must include the rendered playfield.")
    layout = state.get("geometry")
    boxes = geometry_boxes(layout)
    x, y, draw_width, draw_height = layout["draw"]
    visible = [*layout["faces"], *layout["slots"], [x, y, draw_width, draw_height]]
    scroll_y = layout.get("scrollY")
    white = state.get("faceWhiteFractions")
    require(layout.get("viewport") == [width, height] and number(scroll_y) and
            number(layout.get("scrollWidth")) and layout["scrollWidth"] <= width + 1 and
            all(box[2] > 0 and box[3] > 0 for box in boxes) and
            all(-.5 <= left and left + w <= width + .5 and -.5 <= top - scroll_y and
                top - scroll_y + h <= height + .5 for left, top, w, h in visible),
            "The legacy viewport must fully show the five cards and Draw in one playable viewport.")
    require(isinstance(white, list) and len(white) == 5 and all(number(fraction) and .2 <= fraction <= 1 for fraction in white) and
            state.get("paintedFaces") == state.get("hittableCards") == 5 and
            state.get("allControlsInViewport") is True and state.get("drawHittable") is True,
            "Five painted cards and Draw must accept real viewport touches.")
    require(draw_width >= width - 30 and draw_height >= 48 and
            all(card[2] >= 40 and card[3] >= 48 and card[1] + card[3] <= y + .5 for card in layout["slots"]) and
            all(left[0] + left[2] <= right[0] + .5 for left, right in zip(layout["slots"], layout["slots"][1:])),
            "The legacy viewport must keep large and separate card targets and Draw below the hand.")


def verify_broken_playfield(observed: dict, width: int, height: int) -> None:
    require(observed.get("drawGradeDelta") == 1 and observed.get("dealRestoredHand") is True,
            "The original layout failure must leave real Draw and Deal functional.")
    for phase in ("initial", "graded"):
        captured = observed.get(phase, {})
        layout = captured.get("geometry")
        geometry_boxes(layout)
        require(layout.get("viewport") == [width, height] and captured.get("paintedFaces") == captured.get("hittableCards") == 0,
                "The exact older WebView control must reproduce unpainted and unavailable cards.")
    initial = observed["initial"]
    tabs, draw = (initial["geometry"][key] for key in ("tabs", "draw"))
    require(initial.get("drawHittable") is True and -1 <= draw[1] - (tabs[1] + tabs[3]) <= 25,
            "The original blank playfield must reproduce Draw misplaced directly below the mode tabs.")


def verify_working_playfield(observed: dict, mode: str, width: int, height: int) -> None:
    require(observed.get("heldMaskAfterTap") == 1 and observed.get("paysBeforeDraw") is True and
            observed.get("drawGradeDelta") == 1 and observed.get("holdEvsAfterDraw") == 32 and
            observed.get("dealRestoredHand") is True and observed.get("gradeCountAfterDeal") == 1,
            "The fixed playfield must retain Hold, payouts, one grade, all Hold EVs and immediate Deal.")
    for phase in ("playable", "graded"):
        check_painted_layout(observed.get(phase), width, height)
    if mode == "modern" or height >= 500:
        check_painted_layout(observed.get("initial"), width, height)
    if mode == "modern":
        prior = geometry_boxes(observed.get("modernBaselineGeometry"))
        current = geometry_boxes(observed["initial"].get("geometry"))
        require(observed.get("modernGeometryMatchesBaseline") is True and all(
            all(abs(a - b) <= .5 for a, b in zip(before, after, strict=True))
            for before, after in zip(prior, current, strict=True)
        ), "Modern WebView geometry must stay identical to the exact 1.8.24 layout.")


def verify_viewport_case(case: dict, profile: str, html_sha: str) -> tuple[str, ...]:
    mode, width, height = EXPECTED_CASES[case["engine"], case["id"]]
    rendered = case.get("renderedHtmlSha256")
    observed = case.get("observed")
    require(case.get("mode") == mode and case.get("viewport") == {"width": width, "height": height} and
            is_digest(rendered) and (rendered == html_sha) is (mode == "modern") and isinstance(observed, dict),
            "Legacy evidence must distinguish the transformed CSS model from exact unmodified modern rendering.")
    if profile == "baseline" and mode == "legacy":
        require(case.get("result") == "FAIL" and case.get("error") == "legacy-mode-panel-clipped",
                "The exact 1.8.24 control must reproduce the older WebView blank playfield.")
        verify_broken_playfield(observed, width, height)
        return ("ready", "graded")
    require(case.get("result") == "PASS", f"The viewport check {case['engine']} {case['id']} must pass.")
    verify_working_playfield(observed, mode, width, height)
    return ("ready", "playable", "pays", "graded")


def validate_report(report: dict, profile: str, html_sha: str, runner_sha: str) -> None:
    require(report.get("schemaVersion") == 1 and report.get("profile") == profile and report.get("htmlSha256") == html_sha and
            report.get("baselineSha256") == LEGACY_VIEWPORT_PREDECESSOR_HTML and report.get("runnerSha256") == runner_sha and
            report.get("playwrightVersion") == "1.58.0" and isinstance(report.get("browsers"), dict) and
            report["browsers"].keys() == set(BROWSERS) and all(
                isinstance(version, str) and bool(version.strip()) for version in report["browsers"].values()
            ), "The legacy viewport proof must identify the exact HTML, original control, runner and both engines.")
    checks = report.get("checks")
    require(isinstance(checks, list) and len(checks) == len(EXPECTED_CASES) and all(isinstance(case, dict) for case in checks) and
            {(case.get("engine"), case.get("id")) for case in checks} == EXPECTED_CASES.keys(),
            "Legacy viewport evidence must cover every modeled and modern case on both engines exactly once.")
    modeled = {check.get("renderedHtmlSha256") for check in checks if check.get("mode") == "legacy"}
    require(len(modeled) == 1, "All legacy cases must render the same modeled stylesheet.")


def add_pictures(read: Callable[[str], bytes], directory: str, row: dict, stages: tuple[str, ...],
                 evidence: dict[str, bytes]) -> None:
    stem = f"{row['engine']}-{row['id']}"
    names = {f"{stem}-{stage}.png" for stage in stages}
    shots = row.get("screenshots")
    require(isinstance(shots, list) and len(shots) == len(names) and all(isinstance(shot, dict) for shot in shots) and
            {shot.get("name") for shot in shots} == names, "Each viewport case must include all required screenshots.")
    for shot in shots:
        path = f"{directory}/{shot['name']}"
        data = read(path)
        require(data.startswith(PNG) and digest(data) == shot.get("sha256"), f"Viewport screenshot {path} differs from its receipt.")
        evidence[path] = data


def legacy_viewport_evidence(read: Callable[[str], bytes], html_sha: str) -> dict[str, bytes]:
    evidence = {}
    runner_sha = digest((QA / LEGACY_VIEWPORT_RUNNER).read_bytes())
    versions = []
    for profile, directory, exact in (
        ("baseline", LEGACY_BASELINE_EVIDENCE, LEGACY_VIEWPORT_PREDECESSOR_HTML),
        ("candidate", LEGACY_CANDIDATE_EVIDENCE, html_sha),
    ):
        report_path = f"{directory}/results.json"
        evidence[report_path] = read(report_path)
        report = read_report(evidence[report_path])
        validate_report(report, profile, exact, runner_sha)
        versions.append(report["browsers"])
        for row in report["checks"]:
            stages = verify_viewport_case(row, profile, exact)
            add_pictures(read, directory, row, stages, evidence)
    require(versions[0] == versions[1], "The before and after viewport comparisons must use the same browser engines.")
    return evidence


def native_box(value: list) -> bool:
    return isinstance(value, list) and len(value) == 4 and all(type(item) is int for item in value) and (
        0 <= value[0] < value[2] and 0 <= value[1] < value[3]
    )


def fits_inside(viewport: list[int], target: list[int]) -> bool:
    return viewport[0] <= target[0] < target[2] <= viewport[2] and viewport[1] <= target[1] < target[3] <= viewport[3]


def center(box: list[int]) -> list[int]:
    return [(box[0] + box[2]) // 2, (box[1] + box[3]) // 2]


def native_phase(state: dict, action: str, face_count: int) -> None:
    viewport, draw, cards = (state.get(name) for name in ("viewportBounds", "actionBounds", "cardBounds"))
    require(native_box(viewport) and native_box(draw) and fits_inside(viewport, draw) and
            isinstance(cards, list) and len(cards) == 5 and all(native_box(card) for card in cards),
            "Older WebView native evidence must include the rendered viewport, five card bounds and Draw.")
    white = state.get("cardWhiteFractions")
    require(isinstance(white, list) and len(white) == 5 and all(number(value) and 0 <= value <= 1 for value in white) and
            sum(value > .12 for value in white) == state.get("visibleFaceCount") == face_count and
            state.get("action") == action and isinstance(state.get("cardLabels"), list) and
            len(set(state["cardLabels"])) == 5 and all(isinstance(name, str) and " of " in name for name in state["cardLabels"]),
            "Older WebView native screenshots must reproduce the exact painted card count and visible action.")
    if face_count == 5:
        require(all(fits_inside(viewport, card) and card[3] <= draw[1] for card in cards) and
                all(left[2] <= right[0] for left, right in zip(cards, cards[1:])),
                "The legacy Android layout must put Draw below five separate in-viewport cards.")


def read_native_receipt(read: Callable[[str], bytes], profile: str, apk_sha: str, html_sha: str, *,
                        directory: str = LEGACY_NATIVE_EVIDENCE, runner: str = LEGACY_NATIVE_RUNNER) -> tuple[dict, bytes]:
    raw = read(f"{directory}/{profile}.json")
    report = read_report(raw)
    require(report.get("schemaVersion") == 1 and report.get("profile") == profile and
            report.get("apkSha256") == apk_sha and report.get("htmlSha256") == html_sha and
            report.get("packageName") == ANDROID_PACKAGE and report.get("androidApi") == LEGACY_ANDROID_API and
            report.get("avdName") == LEGACY_AVD and report.get("webviewVersion") == LEGACY_WEBVIEW_VERSION and
            report.get("viewportDensityDpi") == 160 and report.get("runnerSha256") == digest((QA / runner).read_bytes()),
            "Actual legacy Android evidence must identify the exact APK and HTML on the stock API 31 WebView 91 guest.")
    require(isinstance(report.get("states"), dict), "Include every older WebView rendered checkpoint.")
    return report, raw


def verify_native_red(receipt: dict) -> None:
    states = receipt["states"]
    require(states.keys() == {"ready", "graded"}, "The Android control must show the old playfield before and after Draw.")
    ready, graded = states["ready"], states["graded"]
    native_phase(ready, "DRAW", 0)
    native_phase(graded, "DEAL", 0)
    require(ready["actionBounds"][1] < ready["cardBounds"][0][1] and receipt.get("drawTap") == center(ready["actionBounds"]) and
            receipt.get("gradesAdded") == 1 and is_digest(receipt.get("savedGradeSha256")),
            "The exact older Android control must reproduce blank cards, misplaced Draw and one persisted grade.")


def verify_native_green(receipt: dict, baseline: dict, prior_apk: str = LEGACY_VIEWPORT_PREDECESSOR_APK) -> None:
    states = receipt["states"]
    actions = {"reopened": "DEAL", "nextFromOld": "DRAW", "ready": "DRAW", "held": "DRAW", "graded": "DEAL", "next": "DRAW"}
    require(states.keys() == actions.keys(), "The older Android candidate must reopen, Hold, Draw and Deal.")
    for state, action in actions.items():
        native_phase(states[state], action, 5)
        require(states[state]["viewportBounds"] == baseline["states"]["ready"]["viewportBounds"] and
                states[state]["screenPixels"] == baseline["states"]["ready"]["screenPixels"],
                "Older Android before and after comparisons must use the same emulated screen.")
    saved = baseline["savedGradeSha256"]
    require(receipt.get("priorApkSha256") == prior_apk and
            saved == receipt.get("saveBeforeInstallSha256") == receipt.get("saveAfterInstallSha256") and
            receipt.get("keptOldGrade") is True and receipt.get("heldMask") == 1 and
            receipt.get("savedStateCheckedBeforeReopen") is True and
            receipt.get("gradesAdded") == 1 and receipt.get("nextGradesAdded") == 0,
            "Updating the older WebView must preserve the prior practice exactly and grade only the first Draw.")
    taps = {
        "previousDealTap": states["reopened"]["actionBounds"], "holdTap": states["ready"]["cardBounds"][0],
        "drawTap": states["ready"]["actionBounds"], "nextTap": states["graded"]["actionBounds"],
    }
    require(all(receipt.get(name) == center(bounds) for name, bounds in taps.items()),
            "The older Android proof must exercise the measured card, Draw and Deal with visible touches.")


def native_viewport_evidence(read: Callable[[str], bytes], html_sha: str, apk_sha: str) -> dict[str, bytes]:
    baseline, old_raw = read_native_receipt(read, "baseline", LEGACY_VIEWPORT_PREDECESSOR_APK, LEGACY_VIEWPORT_PREDECESSOR_HTML)
    current, new_raw = read_native_receipt(read, "candidate", apk_sha, html_sha)
    verify_native_red(baseline)
    verify_native_green(current, baseline)
    evidence = collect_native_states(read, LEGACY_NATIVE_EVIDENCE, baseline, current, old_raw, new_raw)
    require(baseline.get("drawTapScreenshot") == "baseline-draw-tap.png",
            "Include the original legacy Android Draw frame captured before reopening.")
    record_native_picture(read, evidence, LEGACY_NATIVE_EVIDENCE, "baseline-draw-tap.png", baseline.get("drawTapScreenshotSha256"))
    return evidence


def collect_native_states(read: Callable[[str], bytes], directory: str, baseline: dict, current: dict,
                          old_raw: bytes, new_raw: bytes) -> dict[str, bytes]:
    evidence = {f"{directory}/baseline.json": old_raw, f"{directory}/candidate.json": new_raw}
    for receipt in (baseline, current):
        for phase, state in receipt["states"].items():
            expected = phase.replace("nextFromOld", "next-from-old")
            prefix = f"{receipt['profile']}-{expected}"
            filename = state.get("screenshot")
            require(filename == f"{prefix}.png", "Name each older Android screenshot by its observed state.")
            record_native_picture(read, evidence, directory, filename, state.get("screenshotSha256"))
            live_required = receipt["profile"] == "candidate" and phase not in {"reopened", "ready"}
            if live_required or directory == LEGACY_NATIVE_UPGRADE_EVIDENCE and prefix == "baseline-graded":
                live = f"{prefix}-live.png"
                require(state.get("nativeTapScreenshot") == live,
                        "Keep the legacy Android frame captured after the native tap and before reopening.")
                record_native_picture(read, evidence, directory, live, state.get("nativeTapScreenshotSha256"))
    return evidence


def record_native_picture(read: Callable[[str], bytes], evidence: dict[str, bytes], directory: str,
                          filename: str, expected_sha: str) -> None:
    path = f"{directory}/{filename}"
    content = read(path)
    require(content.startswith(PNG) and digest(content) == expected_sha,
            f"Older Android viewport screenshot {path} differs from its receipt.")
    evidence[path] = content


def native_offline_upgrade_evidence(read: Callable[[str], bytes], html_sha: str, apk_sha: str, *,
                                    predecessor_apk: str = OFFLINE_WEB_APP_PREDECESSOR_APK,
                                    predecessor_html: str = OFFLINE_WEB_APP_PREDECESSOR_HTML) -> dict[str, bytes]:
    directory, runner = LEGACY_NATIVE_UPGRADE_EVIDENCE, LEGACY_NATIVE_UPGRADE_RUNNER
    baseline, old_raw = read_native_receipt(read, "baseline", predecessor_apk, predecessor_html,
                                           directory=directory, runner=runner)
    current, new_raw = read_native_receipt(read, "candidate", apk_sha, html_sha, directory=directory, runner=runner)
    require(all(report.get("offline") is True and report.get("apkAssets") == ["assets/index.html"] for report in (baseline, current)),
            "The legacy Android upgrade proof must exercise the isolated HTML asset without the web worker.")
    states = baseline["states"]
    require(states.keys() == {"ready", "graded"}, "Show both original playfield states before the offline release update.")
    native_phase(states["ready"], "DRAW", 5)
    native_phase(states["graded"], "DEAL", 5)
    require(baseline.get("drawTap") == center(states["ready"]["actionBounds"]) and
            baseline.get("gradesAdded") == 1 and baseline.get("savedStateCheckedBeforeReopen") is True and
            is_digest(baseline.get("savedGradeSha256")), "The exact native predecessor must persist one grade on tap.")
    verify_native_green(current, baseline, predecessor_apk)
    for receipt in (baseline, current):
        for state in receipt["states"].values():
            draw, viewport = state["actionBounds"], state["viewportBounds"]
            require(draw[3] - draw[1] >= 52 and viewport[3] - draw[3] <= 16,
                    "The legacy Android upgrade must keep the large primary action within thumb reach.")
    return collect_native_states(read, directory, baseline, current, old_raw, new_raw)
