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


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def requires_hold_gesture_results(version: str) -> bool:
    return tuple(map(int, version.split("."))) >= (1, 8, 16)


def expected_browser_failures() -> dict[str, str]:
    return {
        name(engine, width, height, label): observation
        for engine in ("chromium", "webkit")
        for width, height, label, observation in _BROWSER_FAILURES
    }


def verify_browser_hold_baseline(report: Path) -> None:
    sidecar = report.with_suffix(".provenance.json")
    require(report.is_file() and sidecar.is_file(), "Include the browser Hold baseline report and its provenance.")
    data = report.read_bytes()
    provenance = json.loads(sidecar.read_bytes())
    expected = expected_browser_failures()
    require(
        isinstance(provenance, dict) and provenance.get("schemaVersion") == 2
        and provenance.get("profile") == "hold-gesture-baseline"
        and provenance.get("htmlSha256") == HOLD_GESTURE_BASELINE_HTML
        and provenance.get("resultsSha256") == sha256(data).hexdigest()
        and provenance.get("runnerSha256") == sha256((QA / "visible_journeys.py").read_bytes()).hexdigest()
        and provenance.get("planSha256") == sha256((QA / "visible_plan.py").read_bytes()).hexdigest()
        and provenance.get("checkCount") == len(expected)
        and provenance.get("documentsLoaded") == len(expected),
        "The browser Hold baseline must use the exact 1.8.15 HTML and the current runner and plan.",
    )
    rows = json.loads(data)
    require(
        isinstance(rows, list) and len(rows) == len(expected)
        and all(isinstance(row, dict) and isinstance(row.get("name"), str) for row in rows)
        and {row["name"] for row in rows} == expected.keys()
        and all(row.get("result") == "FAIL" and row.get("evidence") == expected[row["name"]] for row in rows),
        "The 1.8.15 browser control must reproduce both incorrect Hold outcomes in Chromium and WebKit.",
    )


def verify_native_stroke_identity(report: dict, sdk: int) -> None:
    android = QA / "android"
    webview = report.get("webViewVersion") if isinstance(report, dict) else None
    require(
        isinstance(webview, str) and bool(webview.strip())
        and type(report.get("schemaVersion")) is int and report["schemaVersion"] == 1
        and type(report.get("sdkInt")) is int and report["sdkInt"] == sdk
        and report.get("apkBeforeSha256") == HOLD_GESTURE_BASELINE_APK
        and report.get("runnerSha256") == sha256((android / NATIVE_STROKE_RUNNER).read_bytes()).hexdigest()
        and report.get("inputSourceSha256") == sha256((android / "NativeTouches.java").read_bytes()).hexdigest(),
        f"The Android API {sdk} Hold evidence must identify the exact 1.8.15 APK, WebView, runner, and input source.",
    )


def verify_native_stroke_cases(observed: object, expected: dict[str, list[int]], description: str) -> None:
    require(
        isinstance(observed, dict) and observed.keys() == _NATIVE_CANDIDATE_MASKS.keys()
        and all(isinstance(masks, list) and len(masks) == len(_NATIVE_CANDIDATE_MASKS[case])
                and all(type(mask) is int and 0 <= mask <= 31 for mask in masks) for case, masks in observed.items()),
        f"The {description} must record all six Hold sequences at every checkpoint.",
    )
    for case, masks in expected.items():
        require(observed[case] == masks, f"The {description} recorded incorrect Hold checkpoints for {case}.")


def verify_native_hold_strokes(baseline: Path, report: Path, apk_sha: str, *, sdk: int) -> None:
    require(baseline.is_file() and report.is_file(), f"Include baseline and candidate Hold evidence for Android API {sdk}.")
    baseline_bytes = baseline.read_bytes()
    prior = json.loads(baseline_bytes)
    candidate = json.loads(report.read_bytes())
    verify_native_stroke_identity(prior, sdk)
    verify_native_stroke_identity(candidate, sdk)
    require(candidate.get("apkAfterSha256") == apk_sha and "apkAfterSha256" not in prior
            and candidate.get("baselineResultsSha256") == sha256(baseline_bytes).hexdigest()
            and candidate["webViewVersion"] == prior["webViewVersion"]
            and candidate.get("baselineCases") == prior.get("cases"),
            f"The Android API {sdk} Hold evidence must match the exact signed candidate and its recorded baseline run.")
    verify_native_stroke_cases(prior.get("cases"), _NATIVE_BASELINE_FAILURES, f"Android API {sdk} 1.8.15 control")
    verify_native_stroke_cases(candidate.get("cases"), _NATIVE_CANDIDATE_MASKS, f"Android API {sdk} candidate")
    grade = candidate.get("gradedAfterRepeat")
    require(isinstance(grade, dict) and type(grade.get("heldMask")) is int and grade["heldMask"] == 16
            and type(grade.get("gradeDelta")) is int and grade["gradeDelta"] == 1,
            f"The Android API {sdk} candidate must grade the remaining Hold exactly once after reversal.")
