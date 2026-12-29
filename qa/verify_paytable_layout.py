"""Verify the compact paytable release against the published 1.8.22 layout."""

from collections.abc import Callable
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

from verify_ios_audio import requires_ios_audio_regression_results


PAYTABLE_RELEASE = "1.8.23"
PAYTABLE_PREDECESSOR_VERSION = "1.8.22"
PAYTABLE_PREDECESSOR_COMMIT = "0367a206774e121c3098f7007fd38d688c160d18"
PAYTABLE_PREDECESSOR_HTML = "7c0957650f2469ef1611df8a4f32ee46d81b4fee286dc8a367b6de2fed875fa5"
PAYTABLE_PREDECESSOR_APK = "da5b85da791af9f89a9317e28e465d33e60c096f873df80fc866665ade2f3db4"
PAYTABLE_NATIVE_PREDECESSOR = (PAYTABLE_PREDECESSOR_VERSION, PAYTABLE_PREDECESSOR_APK)

QA = Path(__file__).resolve().parent
BROWSER_RUNNER = "audit_compact_paytable.py"
NATIVE_RUNNER = "android/audit_native_inline_paytable.py"
NATIVE_FACE_MEASURER = "android/measure_native_cards.py"
PAYTABLE_PROOF_SOURCES = (BROWSER_RUNNER, NATIVE_RUNNER, NATIVE_FACE_MEASURER)
PAYTABLE_WEB_REPORT = "paytable-layout/results.json"
NATIVE_PAYTABLE_REPORT = "compact-paytable-native-result.json"
NATIVE_PAYTABLE_BASELINE = "compact-paytable-native-baseline.json"
PNG = b"\x89PNG\r\n\x1a\n"
ENGINES = ("chromium", "webkit")


def require(condition: bool, explanation: str) -> None:
    if not condition:
        raise ValueError(explanation)


def digest(content: bytes) -> str:
    return sha256(content).hexdigest()


def requires_paytable_layout_results(version: str) -> bool:
    return version == PAYTABLE_RELEASE


def requires_paytable_regression_results(version: str) -> bool:
    return requires_paytable_layout_results(version) or requires_ios_audio_regression_results(version)


def verify_paytable_predecessor(commit: str, html: bytes) -> None:
    require(commit == PAYTABLE_PREDECESSOR_COMMIT and digest(html) == PAYTABLE_PREDECESSOR_HTML,
            "The compact paytable gate must use the exact published 1.8.22 predecessor.")


# The previous inline table was restricted to standard-text tall portrait.
# The compact matrix exercises the height and aspect bounds, split quads,
# and the separate Quiz and large-text sheet routes.
BROWSER_CASES = {
    "320x488-royal": (False, False),
    "390x680-royal": (False, False),
    "390x681-royal": (False, True),
    "430x681-royal": (False, False),
    "390x700-royal": (False, True),
    "390x700-bonus": (False, True),
    "384x780-royal": (False, True),
    "412x800-royal": (False, True),
    "412x820-royal": (False, True),
    "412x821-royal": (True, True),
    "390x844-royal": (True, True),
    "390x740-quiz": (False, False),
    "390x681-replay": (False, False),
    "390x844-replay": (True, True),
    "390x740-royal-text-1.20": (False, False),
    "390x741-royal-text-1.20": (False, False),
    "390x844-royal-text-1.20": (False, False),
    "390x844-royal-text-2.00": (False, False),
    "844x390-royal": (False, False),
}
BROWSER_SCREENSHOTS = ("control-ready.png", "candidate-ready.png", "candidate-graded.png", "candidate-evs.png")
ROYAL_STP_PAYS = ["4000", "300", "500", "50", "30", "20", "15", "10", "5"]
BONUS_85_PAYS = ["4000", "250", "400", "200", "125", "40", "25", "20", "15", "10", "5"]
BROWSER_ACTIONS = ("drawFirstTap", "dealNextTap", "focusRestored")
NATIVE_CASES = {
    "compact": (824, False, True),
    "tall": (824, True, True),
    "small": (640, False, False),
    "enlarged": (824, False, False),
}
NATIVE_ACTIONS = (
    "holdAndDrawPassed", "payoutsAccessibleBeforeDraw", "holdEvsAccessibleAfterDraw", "androidBackKeptGradedHand",
)
NATIVE_SCREENSHOTS = {"readyScreenshot": "ready", "paytableScreenshot": "paytable", "gradedScreenshot": "graded"}
NATIVE_PRIOR_FIELDS = (
    "paysVisible", "cardHitSizes", "cardFaceSizes", "drawSize", "drawBottomInset", "readyScreenshot",
)
PRIOR_READY_SHAPES = ("baselineGeometry", "readyGeometry", "gradedGeometry")


def browser_targets(geometry: dict) -> list[dict]:
    require(isinstance(geometry, dict) and isinstance(geometry.get("faces"), list) and len(geometry["faces"]) == 5 and
            isinstance(geometry.get("slots"), list) and len(geometry["slots"]) == 5, "Record all five cards and tap slots.")
    return [*geometry["faces"], *geometry["slots"], geometry.get("draw")]


def verify_browser_geometry(case: dict) -> None:
    prior, ready, graded = [browser_targets(case.get(name)) for name in PRIOR_READY_SHAPES]
    for original, first, after in zip(prior, ready, graded, strict=True):
        require(all(isinstance(rect, dict) and all(
            type(rect.get(key)) in (int, float) and isfinite(rect[key]) for key in ("x", "y", "width", "height")
        ) and rect["width"] > 0 and rect["height"] > 0 for rect in (original, first, after)),
                "The paytable proof must record measurable card, Hold target, and Draw bounds.")
        require(all(first[dim] >= original[dim] - .51 and after[dim] >= first[dim] - .51 for dim in ("width", "height")),
                "The paytable proof must preserve the card faces, Hold targets, and Draw dimensions.")
        if case["scenario"]["font_scale"] == 1:
            require(all(abs(first[dim] - after[dim]) <= .51 for dim in ("x", "y", "width", "height")),
                    "The paytable proof must keep the cards and Draw in position when grading.")


def verify_browser_case(case: dict, expected: tuple[bool, bool]) -> None:
    mode = case.get("scenario")
    require(isinstance(mode, dict), "Compact browser paytable evidence must describe each scenario.")
    game = mode.get("game")
    if mode.get("quiz"):
        game = "quiz"
    elif mode.get("replay"):
        game = "replay"
    scale = mode.get("font_scale")
    require(type(scale) in (int, float) and 1 <= scale <= 2, "Invalid browser paytable text scale.")
    suffix = "" if scale == 1 else f"-text-{scale:.2f}"
    require(case["name"] == f"{mode.get('width')}x{mode.get('height')}-{game}{suffix}" and
            case.get("status") == "pass" and case.get("baselineInline") is expected[0] and
            case.get("candidateInline") is expected[1],
            f"The exact browser paytable layout must pass {case['engine']} {case['name']}.")
    pays = BONUS_85_PAYS if game == "bonus" else ROYAL_STP_PAYS
    require(case.get("inlinePayouts") == (pays if expected[1] else []) and case.get("holdMask") == 17 and
            case.get("evRows") == 32 and all(case.get(name) is True for name in BROWSER_ACTIONS),
            "The exact browser paytable evidence must preserve payouts, first-tap Hold, Draw, Deal, focus, and Hold EVs.")
    verify_browser_geometry(case)


def add_image(evidence: dict[str, bytes], read: Callable[[str], bytes], path: str, expected: str) -> None:
    content = read(path)
    require(content.startswith(PNG) and digest(content) == expected,
            f"Compact paytable screenshot {path} must match the recorded PNG.")
    evidence[path] = content


def collect_browser(read: Callable[[str], bytes], html_sha: str) -> dict[str, bytes]:
    evidence = {PAYTABLE_WEB_REPORT: read(PAYTABLE_WEB_REPORT)}
    report = json.loads(evidence[PAYTABLE_WEB_REPORT])
    engines = report.get("browserVersions", {})
    require(report.get("candidateSha256") == html_sha and report.get("baselineSha256") == PAYTABLE_PREDECESSOR_HTML and
            report.get("runnerSha256") == digest((QA / BROWSER_RUNNER).read_bytes()) and
            report.get("playwrightVersion") == "1.58.0" and engines.keys() == set(ENGINES) and
            all(isinstance(value, str) and bool(value) for value in engines.values()),
            "Compact paytable browser evidence must identify the exact HTML, current runner, and both engines.")
    results = report.get("results", [])
    keys = {(engine, case) for engine in ENGINES for case in BROWSER_CASES}
    require(isinstance(results, list) and len(results) == len(keys) and all(isinstance(case, dict) for case in results) and
            {(case.get("engine"), case.get("name")) for case in results} == keys,
            "Compact paytable browser evidence must include both engines and every planned layout exactly once.")
    for case in results:
        verify_browser_case(case, BROWSER_CASES[case["name"]])
        add_browser_screens(evidence, read, case)
    return evidence


def add_browser_screens(evidence: dict[str, bytes], read: Callable[[str], bytes], case: dict) -> None:
    hashes = case.get("evidenceSha256", {})
    require(hashes.keys() == {*BROWSER_SCREENSHOTS, "layout.json"},
            "Every paytable browser case must include each screen and the measured layout.")
    prefix = f"paytable-layout/{case['engine']}/{case['name']}"
    for name in BROWSER_SCREENSHOTS:
        add_image(evidence, read, f"{prefix}/{name}", hashes[name])
    path = f"{prefix}/layout.json"
    layout = read(path)
    observation = json.loads(layout)
    require(digest(layout) == hashes["layout.json"] and all(case.get(key) == value for key, value in observation.items()) and
            {"baselineInline", "candidateInline", "inlinePayouts", "holdMask", "evRows",
             *BROWSER_ACTIONS, *PRIOR_READY_SHAPES} <= observation.keys(),
            "Compact paytable layout geometry must match the recorded rendered case.")
    evidence[path] = layout


def box(bounds: list) -> bool:
    return isinstance(bounds, list) and len(bounds) == 4 and all(type(value) is int for value in bounds) and (
        0 <= bounds[0] < bounds[2] and 0 <= bounds[1] < bounds[3]
    )


def box_sizes(sizes: list, count: int) -> bool:
    return isinstance(sizes, list) and len(sizes) == count and all(
        isinstance(size, list) and len(size) == 2 and all(type(value) is int and value > 0 for value in size)
        for size in sizes
    )


def within(outer: list[int], inner: list[int]) -> bool:
    return outer[0] <= inner[0] < inner[2] <= outer[2] and outer[1] <= inner[1] < inner[3] <= outer[3]


def verify_native_case(result: dict, expected_inline: bool, width: int) -> None:
    viewport, bounds = result.get("viewport"), result.get("drawBounds")
    hit_sizes, face_sizes = result.get("cardHitSizes"), result.get("cardFaceSizes")
    draw_size = result.get("drawSize")
    pays = result.get("paysBounds")
    require(box(viewport) and box(bounds) and within(viewport, bounds) and viewport[2] == width and
            box_sizes(hit_sizes, 5) and box_sizes(face_sizes, 5) and box_sizes([draw_size], 1) and
            draw_size == [bounds[2] - bounds[0], bounds[3] - bounds[1]] and
            result.get("drawBottomInset") == viewport[3] - bounds[3] and
            all(all(face <= target for face, target in zip(front, hit, strict=True))
                for front, hit in zip(face_sizes, hit_sizes, strict=True)),
            "Native paytable evidence must retain measured card faces, hit targets, Draw, and viewport.")
    require(result.get("paysVisible") is expected_inline and
            (box(pays) and within(viewport, pays) and pays[3] < bounds[1] if expected_inline else pays is None) and
            all(result.get(action) is True for action in NATIVE_ACTIONS),
            "Native paytable evidence must show the expected first-screen payouts and successful Hold, Draw, and Back.")


def verify_native_comparison(before: dict, after: dict) -> None:
    require(after.get("prior") == {key: before[key] for key in NATIVE_PRIOR_FIELDS} and
            before["viewport"] == after["viewport"] and abs(before["drawBottomInset"] - after["drawBottomInset"]) <= 2,
            "Native paytable comparisons must use the same viewports and preserve Draw reach.")
    old = [*before["cardFaceSizes"], *before["cardHitSizes"], before["drawSize"]]
    new = [*after["cardFaceSizes"], *after["cardHitSizes"], after["drawSize"]]
    require(all(all(current >= prior for prior, current in zip(baseline, sized, strict=True))
                for baseline, sized in zip(old, new, strict=True)),
            "Native paytable evidence must preserve the card faces, Hold targets, and Draw dimensions.")


def verify_native_identity(report: dict, sdk: int, candidate_apk: str, candidate_html: str) -> None:
    require(report.get("schemaVersion") == 1 and report.get("api") == sdk and report.get("networkOffline") is True and
            isinstance(report.get("webView"), str) and bool(report["webView"]) and
            report.get("predecessorApkSha256") == PAYTABLE_PREDECESSOR_APK and
            report.get("installedApkSha256") == candidate_apk and report.get("packagedHtmlSha256") == candidate_html and
            report.get("runnerSha256") == digest((QA / NATIVE_RUNNER).read_bytes()) and
            isinstance(report.get("checks"), dict) and report["checks"].keys() == NATIVE_CASES.keys(),
            f"Android API {sdk} paytable evidence must identify the exact APK, HTML, offline guest, and runner.")


def collect_native(read: Callable[[str], bytes], sdk: int, apk_sha: str, html_sha: str) -> dict[str, bytes]:
    root = f"native-paytable/api{sdk}"
    prior_path, current_path = f"{root}/{NATIVE_PAYTABLE_BASELINE}", f"{root}/{NATIVE_PAYTABLE_REPORT}"
    evidence = {prior_path: read(prior_path), current_path: read(current_path)}
    prior, current = json.loads(evidence[prior_path]), json.loads(evidence[current_path])
    verify_native_identity(prior, sdk, PAYTABLE_PREDECESSOR_APK, PAYTABLE_PREDECESSOR_HTML)
    verify_native_identity(current, sdk, apk_sha, html_sha)
    require(current.get("baselineSha256") == digest(evidence[prior_path]) and prior["webView"] == current["webView"],
            "The native paytable run must bind the original baseline on the same Android WebView.")
    for case, (width, old_visible, new_visible) in NATIVE_CASES.items():
        before, after = prior["checks"][case], current["checks"][case]
        verify_native_case(before, old_visible, width)
        verify_native_case(after, new_visible, width)
        verify_native_comparison(before, after)
        for phase, result in (("baseline", before), ("verify", after)):
            for key, suffix in NATIVE_SCREENSHOTS.items():
                filename, screenshot = f"{phase}-{case}-{suffix}.png", result.get(key, {})
                require(screenshot.get("file") == filename, "The paytable proof must name each native capture.")
                add_image(evidence, read, f"{root}/{filename}", screenshot.get("sha256", ""))
    return evidence


def compact_paytable_evidence(read: Callable[[str], bytes], html_sha: str, apk_sha: str) -> dict[str, bytes]:
    evidence = collect_browser(read, html_sha)
    for sdk in (34, 36):
        evidence.update(collect_native(read, sdk, apk_sha, html_sha))
    return evidence
