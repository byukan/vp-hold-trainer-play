"""Validate evidence for the Hold sequences that regressed in 1.8.15."""

from hashlib import sha256
import json
from pathlib import Path

from visible_plan import name

QA = Path(__file__).resolve().parent
HOLD_GESTURE_BASELINE_HTML = "cc3efa518a238afb3977e0a3566e55776ee5806520027a63c848502c7e930c9d"
HOLD_GESTURE_BASELINE_APK = "d1ea0ef243eca403fbe919c3168d58c8124ee7467912fec4cb0e916095867c61"
BROWSER_BASELINE_REPORT = "browser-hold-gesture-baseline.json"
NATIVE_STROKE_RUNNER = "audit_native_toggle_gestures.py"
NATIVE_STROKE_REPORT = "native-stroke-result.json"
NATIVE_STROKE_BASELINE = "baseline-stroke-result.json"
NATIVE_STROKE_API36_REPORT = "native-api36-stroke-result.json"
NATIVE_STROKE_API36_BASELINE = "native-api36-baseline-stroke-result.json"
HOLD_GESTURE_REPORTS = {
    "--browser-hold-gesture-baseline": BROWSER_BASELINE_REPORT,
    "--native-stroke-results": NATIVE_STROKE_REPORT,
    "--native-stroke-baseline": NATIVE_STROKE_BASELINE,
    "--native-api36-stroke-results": NATIVE_STROKE_API36_REPORT,
    "--native-api36-stroke-baseline": NATIVE_STROKE_API36_BASELINE,
}
HOLD_GESTURE_SUPPLEMENTAL_SUITE = "test_card_stroke_matrix.py"
PARITY_BASELINE_HTML = "ab31dec361e411c6c4277f9ab601f60eac1ed911c2440c5b04a9ef3d5b1927a3"
PARITY_BASELINE_APK = "4786ea32f1690f23025f5a1382ec8af185544e10196e6ae557d9dc94058b4a2c"
BROWSER_PARITY_BASELINE = "browser-selection-parity-baseline.json"
NATIVE_PARITY_RUNNER = "audit_native_card_reentry.py"
NATIVE_PARITY_BASELINE = "baseline-card-reentry-result.json"
NATIVE_PARITY_REPORT = "native-card-reentry-result.json"
NATIVE_API36_PARITY_BASELINE = "native-api36-baseline-card-reentry-result.json"
NATIVE_API36_PARITY_REPORT = "native-api36-card-reentry-result.json"
SELECTION_PARITY_REPORTS = {
    "--browser-selection-parity-baseline": BROWSER_PARITY_BASELINE,
    "--native-selection-parity-baseline": NATIVE_PARITY_BASELINE,
    "--native-selection-parity-results": NATIVE_PARITY_REPORT,
    "--native-api36-selection-parity-baseline": NATIVE_API36_PARITY_BASELINE,
    "--native-api36-selection-parity-results": NATIVE_API36_PARITY_REPORT,
}

# These reports were checked by the 1.8.16 release gate. Keep the exact
# published receipts after that release's gesture rules are superseded.
HISTORICAL_HOLD_REPORT_DIGESTS = {
    BROWSER_BASELINE_REPORT: "b8981a8c9a1ddec183d0e7e26763d472abebb70c5d74352aef91908d57796f81",
    Path(BROWSER_BASELINE_REPORT).with_suffix(".provenance.json").name:
        "0a94fb88a271b9c594651587b3004b17fe3baa9896ee5b690aae66deeef85c63",
    NATIVE_STROKE_BASELINE: "15cb7fa3b73bd1a984d49a22e5aac03a9dbeab701e32bf7fe9ca5427a38b1f4f",
    NATIVE_STROKE_REPORT: "8ac837a5970931546f2485088e1a0929f1a0d3db7acd21fcce2b00af03eef23b",
    NATIVE_STROKE_API36_BASELINE: "c2180446c90d724bc66eb47d805d3418264adb0c2a3e388eb1d8f3bb9d826363",
    NATIVE_STROKE_API36_REPORT: "b007cdb3e41180267ad721139f0ef6f8653fb8f8ee4b6fa7d56254b49436796d",
}

_BROWSER_FAILURES = (
    (
        390, 844, "Two-finger drag retains holds and selects crossed cards",
        "After the two fingers move: Held cards announced [], visible [], expected [0, 1, 2, 3, 4]",
    ),
    (
        320, 488, "A second swipe releases cards held by the first swipe",
        "During the second swipe: Held cards announced [0, 1], visible [0, 1], expected []",
    ),
)
_BROWSER_PARITY_FAILURES = (
    (
        320, 488, "Retracing a swipe toggles only the card re-entered",
        "During the same-contact return: Held cards announced [1, 2, 4], visible [1, 2, 4], expected [2, 4]",
    ),
    (
        390, 844, "A surviving finger toggles each card it enters",
        "After the surviving finger moves: Held cards announced [0, 1, 2, 3, 4], visible [0, 1, 2, 3, 4], expected [2, 3, 4]",
    ),
    (
        390, 844, "Two touches on the same card each take effect",
        "After a second contact on the same card: Held cards announced [1], visible [1], expected []",
    ),
)
_NATIVE_CANDIDATE_MASKS = {
    "twoFingerDragFirstRelease": [0, 17, 27, 27, 27],
    "twoFingerDragSecondRelease": [0, 17, 27, 27, 27],
    "repeatDragUnholds": [16, 22, 16],
    "mixedStrokeAndRevisit": [5, 10],
    "continueAfterPartialRelease": [0, 17, 23, 23, 31, 31],
    "twoTapsThenSeparateDrag": [0, 17, 31],
}
_NATIVE_BASELINE_FAILURES = {
    "twoFingerDragFirstRelease": [0, 17, 0, 0, 0],
    "twoFingerDragSecondRelease": [0, 17, 0, 0, 0],
    "repeatDragUnholds": [16, 22, 22],
}
_NATIVE_PARITY_PRIOR_MASKS = {
    "continuousReturn": [0, 3],
    "mixedReturn": [5, 10],
    "continueSecondAfterFirstLift": [0, 17, 27, 27, 31, 31],
    "continueFirstAfterSecondLift": [0, 17, 27, 27, 31, 31],
    "sameCardFromEmpty": [0, 2, 6, 6, 6],
    "sameCardFromHeld": [2, 0, 4, 4, 4],
    "repeatDragUnholds": [16, 22, 16],
}
_NATIVE_PARITY_CANDIDATE_MASKS = {
    "continuousReturn": [0, 2],
    "mixedReturn": [5, 13],
    "continueSecondAfterFirstLift": [0, 17, 27, 27, 28, 28],
    "continueFirstAfterSecondLift": [0, 17, 27, 27, 7, 7],
    "sameCardFromEmpty": [0, 0, 4, 4, 4],
    "sameCardFromHeld": [2, 2, 6, 6, 6],
    "repeatDragUnholds": [16, 22, 16],
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def requires_hold_gesture_results(version: str) -> bool:
    return tuple(map(int, version.split("."))) >= (1, 8, 16)


def requires_selection_parity(version: str) -> bool:
    return tuple(map(int, version.split("."))) >= (1, 8, 17)


def expected_browser_failures(*, selection_parity: bool = False) -> dict[str, str]:
    cases = _BROWSER_PARITY_FAILURES if selection_parity else _BROWSER_FAILURES
    return {
        name(engine, width, height, label): observation
        for engine in ("chromium", "webkit")
        for width, height, label, observation in cases
    }


def verify_historical_hold_reports(reports: dict[str, Path]) -> None:
    for name, expected in HISTORICAL_HOLD_REPORT_DIGESTS.items():
        report = reports[name]
        require(report.is_file() and sha256(report.read_bytes()).hexdigest() == expected,
                f"Keep the exact published 1.8.16 historical Hold evidence for {name}.")


def verify_browser_hold_baseline(report: Path, *, selection_parity: bool = False) -> None:
    sidecar = report.with_suffix(".provenance.json")
    require(report.is_file() and sidecar.is_file(), "Include the browser Hold baseline report and its provenance.")
    data = report.read_bytes()
    provenance = json.loads(sidecar.read_bytes())
    expected = expected_browser_failures(selection_parity=selection_parity)
    profile = "browser-selection-parity-baseline" if selection_parity else "hold-gesture-baseline"
    html_sha = PARITY_BASELINE_HTML if selection_parity else HOLD_GESTURE_BASELINE_HTML
    version = "1.8.16" if selection_parity else "1.8.15"
    require(
        isinstance(provenance, dict) and provenance.get("schemaVersion") == 2
        and provenance.get("profile") == profile
        and provenance.get("htmlSha256") == html_sha
        and provenance.get("resultsSha256") == sha256(data).hexdigest()
        and provenance.get("runnerSha256") == sha256((QA / "visible_journeys.py").read_bytes()).hexdigest()
        and provenance.get("planSha256") == sha256((QA / "visible_plan.py").read_bytes()).hexdigest()
        and provenance.get("checkCount") == len(expected)
        and provenance.get("documentsLoaded") == len(expected),
        f"The browser Hold baseline must use the exact {version} HTML and the current runner and plan.",
    )
    rows = json.loads(data)
    require(
        isinstance(rows, list) and len(rows) == len(expected)
        and all(isinstance(row, dict) and isinstance(row.get("name"), str) for row in rows)
        and {row["name"] for row in rows} == expected.keys()
        and all(row.get("result") == "FAIL" and row.get("evidence") == expected[row["name"]] for row in rows),
        ("The 1.8.16 browser parity control must reproduce the measured prior selection outcomes in Chromium and WebKit."
         if selection_parity else
         "The 1.8.15 browser control must reproduce both incorrect Hold outcomes in Chromium and WebKit."),
    )


def verify_native_stroke_identity(report: dict, sdk: int, *, selection_parity: bool = False) -> None:
    android = QA / "android"
    webview = report.get("webViewVersion") if isinstance(report, dict) else None
    prior_sha = PARITY_BASELINE_APK if selection_parity else HOLD_GESTURE_BASELINE_APK
    runner_name = NATIVE_PARITY_RUNNER if selection_parity else NATIVE_STROKE_RUNNER
    version = "1.8.16" if selection_parity else "1.8.15"
    require(
        isinstance(webview, str) and bool(webview.strip())
        and type(report.get("schemaVersion")) is int and report["schemaVersion"] == 1
        and type(report.get("sdkInt")) is int and report["sdkInt"] == sdk
        and report.get("apkBeforeSha256") == prior_sha
        and report.get("runnerSha256") == sha256((android / runner_name).read_bytes()).hexdigest()
        and report.get("inputSourceSha256") == sha256((android / "NativeTouches.java").read_bytes()).hexdigest(),
        f"The Android API {sdk} Hold evidence must identify the exact {version} APK, WebView, runner, and input source.",
    )


def verify_native_stroke_cases(observed: object, expected: dict[str, list[int]], description: str,
                               case_shapes: dict[str, list[int]] = _NATIVE_CANDIDATE_MASKS) -> None:
    require(
        isinstance(observed, dict) and observed.keys() == case_shapes.keys()
        and all(isinstance(masks, list) and len(masks) == len(case_shapes[case])
                and all(type(mask) is int and 0 <= mask <= 31 for mask in masks) for case, masks in observed.items()),
        f"The {description} must record all {len(case_shapes)} Hold sequences at every checkpoint.",
    )
    for case, masks in expected.items():
        require(observed[case] == masks, f"The {description} recorded incorrect Hold checkpoints for {case}.")


def verify_native_hold_strokes(baseline: Path, report: Path, apk_sha: str, *, sdk: int,
                               selection_parity: bool = False) -> None:
    require(baseline.is_file() and report.is_file(), f"Include baseline and candidate Hold evidence for Android API {sdk}.")
    baseline_bytes = baseline.read_bytes()
    prior = json.loads(baseline_bytes)
    candidate = json.loads(report.read_bytes())
    verify_native_stroke_identity(prior, sdk, selection_parity=selection_parity)
    verify_native_stroke_identity(candidate, sdk, selection_parity=selection_parity)
    require(candidate.get("apkAfterSha256") == apk_sha and "apkAfterSha256" not in prior
            and candidate.get("baselineResultsSha256") == sha256(baseline_bytes).hexdigest()
            and candidate["webViewVersion"] == prior["webViewVersion"]
            and candidate.get("baselineCases") == prior.get("cases"),
            f"The Android API {sdk} Hold evidence must match the exact signed candidate and its recorded baseline run.")
    if selection_parity:
        prior_masks, candidate_masks = _NATIVE_PARITY_PRIOR_MASKS, _NATIVE_PARITY_CANDIDATE_MASKS
        version = "1.8.16"
    else:
        prior_masks, candidate_masks = _NATIVE_BASELINE_FAILURES, _NATIVE_CANDIDATE_MASKS
        version = "1.8.15"
    verify_native_stroke_cases(prior.get("cases"), prior_masks, f"Android API {sdk} {version} control", candidate_masks)
    verify_native_stroke_cases(candidate.get("cases"), candidate_masks, f"Android API {sdk} candidate", candidate_masks)
    grade = candidate.get("gradedAfterRepeat")
    require(isinstance(grade, dict) and type(grade.get("heldMask")) is int and grade["heldMask"] == 16
            and type(grade.get("gradeDelta")) is int and grade["gradeDelta"] == 1,
            f"The Android API {sdk} candidate must grade the remaining Hold exactly once after reversal.")
