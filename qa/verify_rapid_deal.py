"""Validate release evidence for a fresh Deal immediately after Draw."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any

import visible_plan as plan


QA = Path(__file__).resolve().parent
RAPID_DEAL_BASELINE_HTML = "36ef79757efdc38457a6fced7ce0b533c2023d2ca31ff30cb27fccbb9e813139"
RAPID_DEAL_BASELINE_APK = "455cab5f9ff2542c53489c515f666ec76719d45cc84b48996b12b1aa4d7eaa8e"
RAPID_DEAL_BROWSER_BASELINE = "browser-rapid-deal-baseline.json"
RAPID_DEAL_NATIVE_RUNNER = "audit_native_rapid_deal.py"
RAPID_DEAL_NATIVE_BASELINE = "baseline-rapid-deal-result.json"
RAPID_DEAL_NATIVE_REPORT = "native-rapid-deal-result.json"
RAPID_DEAL_API36_BASELINE = "native-api36-baseline-rapid-deal-result.json"
RAPID_DEAL_API36_REPORT = "native-api36-rapid-deal-result.json"
HISTORICAL_TAP_REPORT = "historical-1.8.17-native-tap-results.json"
HISTORICAL_TAP_REPORT_DIGEST = "a05ec86f2e37a3a23990638cdeaadf5537c2feb0a069164abb0b9267ef01eb28"
RAPID_DEAL_REPORTS = {
    "--browser-rapid-deal-baseline": RAPID_DEAL_BROWSER_BASELINE,
    "--native-rapid-deal-baseline": RAPID_DEAL_NATIVE_BASELINE,
    "--native-rapid-deal-results": RAPID_DEAL_NATIVE_REPORT,
    "--native-api36-rapid-deal-baseline": RAPID_DEAL_API36_BASELINE,
    "--native-api36-rapid-deal-results": RAPID_DEAL_API36_REPORT,
    "--historical-native-tap-results": HISTORICAL_TAP_REPORT,
}
NATIVE_SAFETY_CASES = (
    "singlePhysicalTap", "staleOverlapFirstLifts", "staleOverlapSecondLifts",
)


def requires_rapid_deal_results(version: str) -> bool:
    return tuple(map(int, version.split("."))) >= (1, 8, 18)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def verify_historical_tap_report(path: Path) -> None:
    require(path.is_file() and sha256(path.read_bytes()).hexdigest() == HISTORICAL_TAP_REPORT_DIGEST,
            "Keep the exact published 1.8.17 native tap evidence for the previous repeat-tap behavior.")


def read_report(path: Path) -> dict[str, Any]:
    require(path.is_file(), f"Missing rapid Deal evidence {path.name}.")
    report = json.loads(path.read_bytes())
    require(isinstance(report, dict), f"Rapid Deal evidence {path.name} must contain a JSON object.")
    return report


def rapid_deal_browser_cases() -> set[str]:
    definitions = plan.RAPID_DEAL_REGRESSION_CASES
    require(len(definitions) == 3 and {case[3] for case in definitions} == {
        "rapid_deal_touch", "rapid_deal_mouse", "rapid_deal_keyboard",
    }, "Cover fresh touch, mouse, and keyboard activation in the rapid Deal browser plan.")
    return {
        plan.name(engine, width, height, label)
        for engine in ("chromium", "webkit")
        for width, height, label, _ in definitions
    }


def verify_browser_rapid_deal_baseline(report: Path) -> None:
    require(report.is_file(), "Include the 1.8.17 rapid Deal browser baseline.")
    baseline = report.read_bytes()
    provenance = read_report(report.with_suffix(".provenance.json"))
    names = rapid_deal_browser_cases()
    require(provenance.get("schemaVersion") == 2 and provenance.get("profile") == "rapid-deal-baseline" and
            provenance.get("htmlSha256") == RAPID_DEAL_BASELINE_HTML and
            provenance.get("resultsSha256") == sha256(baseline).hexdigest() and
            provenance.get("runnerSha256") == sha256((QA / "visible_journeys.py").read_bytes()).hexdigest() and
            provenance.get("planSha256") == sha256(Path(plan.__file__).read_bytes()).hexdigest() and
            provenance.get("documentsLoaded") == provenance.get("checkCount") == len(names),
            "The rapid Deal browser baseline must use the exact 1.8.17 HTML and current runner and plan.")
    rows = json.loads(baseline)
    require(isinstance(rows, list) and len(rows) == len(names) and
            all(isinstance(row, dict) and isinstance(row.get("name"), str) and row.get("result") == "FAIL" and
                row.get("evidence") == "Fresh activation left the completed hand on DEAL." for row in rows) and
            {row["name"] for row in rows} == names,
            "The browser control must reproduce the fresh Deal delay in Chromium and WebKit for each input.")


def verify_native_rapid_deal_identity(report: dict[str, Any], sdk: int) -> None:
    android = QA / "android"
    webview = report.get("webViewVersion")
    require(type(report.get("schemaVersion")) is int and report["schemaVersion"] == 1 and
            type(report.get("sdkInt")) is int and report["sdkInt"] == sdk and
            isinstance(webview, str) and bool(webview.strip()) and
            report.get("apkBeforeSha256") == RAPID_DEAL_BASELINE_APK and
            report.get("runnerSha256") == sha256((android / RAPID_DEAL_NATIVE_RUNNER).read_bytes()).hexdigest() and
            report.get("inputSourceSha256") == sha256((android / "NativeTapSequence.java").read_bytes()).hexdigest() and
            report.get("overlapInputSourceSha256") == sha256((android / "NativeTouches.java").read_bytes()).hexdigest(),
            f"The API {sdk} rapid Deal evidence must match the exact 1.8.17 APK, device runtime, and native input sources.")


def verify_native_case(case: Any, *, stays_graded: bool, context: str) -> None:
    action = "DEAL" if stays_graded else "DRAW"
    require(isinstance(case, dict) and case.get("finalAction") == action and
            case.get("checked") is stays_graded and case.get("sameHand") is stays_graded and
            type(case.get("heldMask")) is int and case["heldMask"] == 0 and
            type(case.get("gradeDelta")) is int and case["gradeDelta"] == 1,
            f"The {context} must record the expected hand and exactly one grade.")


def native_tap_interval(trace: Any) -> int | None:
    if not isinstance(trace, str):
        return None
    pairs = re.findall(r"down=(\d+) up=(\d+)", trace)
    if len(pairs) != 2:
        return None
    (first_down, first_up), (second_down, second_up) = (tuple(map(int, pair)) for pair in pairs)
    if first_down < first_up < second_down < second_up:
        return second_down - first_up
    return None


def verify_native_rapid_deal_cases(report: dict[str, Any], *, baseline: bool, sdk: int) -> None:
    context = f"API {sdk} {'1.8.17 control' if baseline else 'candidate'}"
    cases = report.get("cases")
    require(isinstance(cases, dict) and set(cases) == {"freshDrawThenDeal", *NATIVE_SAFETY_CASES},
            f"The {context} must cover a fresh Deal, a single physical tap, and both stale lift orders.")
    fresh = cases["freshDrawThenDeal"]
    verify_native_case(fresh, stays_graded=baseline, context=f"{context} fresh Draw then Deal")
    elapsed = fresh.get("freshOnsetMs")
    require(fresh.get("firstAction") == "DRAW" and fresh.get("buttonAfterDraw") == "DEAL" and
            type(elapsed) is int and 0 < elapsed < 250 and fresh.get("persistedAfterRestart") is True and
            elapsed == native_tap_interval(fresh.get("trace")),
            f"The {context} must observe Deal before a fresh activation within 250 ms and restore the result after restart.")
    for case in NATIVE_SAFETY_CASES:
        verify_native_case(cases[case], stays_graded=True, context=f"{context} {case}")


def verify_native_rapid_deal(baseline_path: Path, candidate_path: Path, apk_sha: str, *, sdk: int) -> None:
    baseline = read_report(baseline_path)
    candidate = read_report(candidate_path)
    verify_native_rapid_deal_identity(baseline, sdk)
    verify_native_rapid_deal_identity(candidate, sdk)
    require("apkAfterSha256" not in baseline and candidate.get("apkAfterSha256") == apk_sha and
            candidate.get("baselineResultsSha256") == sha256(baseline_path.read_bytes()).hexdigest() and
            candidate["webViewVersion"] == baseline["webViewVersion"],
            f"The API {sdk} rapid Deal evidence must match the exact signed candidate and its recorded 1.8.17 control.")
    verify_native_rapid_deal_cases(baseline, baseline=True, sdk=sdk)
    verify_native_rapid_deal_cases(candidate, baseline=False, sdk=sdk)
