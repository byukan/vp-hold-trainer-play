"""Require first-tap regression evidence for the exact APK being released."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("tested_html", type=Path)
    parser.add_argument("browser_results", type=Path)
    parser.add_argument("native_results", type=Path)
    parser.add_argument("--edge-results", type=Path, required=True)
    parser.add_argument("--web-pinch-results", type=Path, required=True)
    parser.add_argument("--native-pinch-results", type=Path, required=True)
    args = parser.parse_args()

    html = args.tested_html.read_bytes()
    with ZipFile(args.apk) as apk:
        require(apk.read("assets/index.html") == html,
                "The APK does not contain the HTML tested in the browser suite.")

    browser = json.loads(args.browser_results.read_text())
    require(bool(browser) and all(check["result"] == "PASS" for check in browser),
            "The browser suite must pass before publishing.")
    rapid_checks = {
        f"{engine} 320×488 Rapid Deal and first-tap Draw with and without holds"
        for engine in ("chromium", "webkit")
    }
    require(rapid_checks <= {check["name"] for check in browser},
            "The browser results must include both first-tap checks with the clock paused.")
    layout_checks = {
        f"{engine} {viewport} Inline EV and explanation above cards"
        for engine in ("chromium", "webkit")
        for viewport in ("320×488", "390×844", "430×932")
    }
    require(layout_checks <= {check["name"] for check in browser},
            "The browser results must include compact, standard and tall inline-review checks.")
    edge_checks = {f"{engine} 390×844 Edge taps on Hold and Draw" for engine in ("chromium", "webkit")}
    require(edge_checks <= {check["name"] for check in browser},
            "The browser results must include the card edge, HELD label, and Draw edge checks in both engines.")
    policy_checks = {
        f"{engine} 390×844 Pinch policy on playfield and scroll panels" for engine in ("chromium", "webkit")
    }
    require(policy_checks <= {check["name"] for check in browser},
            "The browser results must include the pinch policy checks in both engines.")

    native = json.loads(args.native_results.read_text())
    apk_sha = sha256(args.apk.read_bytes()).hexdigest()
    require(apk_sha == native.get("apkAfterSha256"),
            "The native results must come from the exact signed APK being published.")
    rapid = native.get("rapid", {})
    require(0 < rapid.get("dealToDrawMs", 0) < 250 and
            rapid.get("cardHeldOnFirstTap") is True and rapid.get("gradedOnFirstTap") is True,
            "The first native Draw must grade a held hand within 250 ms of Deal.")
    require(native.get("dealOnly", {}).get("graded") is False and
            native.get("discardAll", {}).get("graded") is True,
            "One Deal must not grade the next hand. A separate fast Draw with no holds must grade.")
    require(native.get("vertical", {}).get("heldMask") == 1 and
            native.get("diagonal", {}).get("heldMask") == 1 and
            native.get("drawDrift", {}).get("gradedOnFirstTap") is True,
            "Small finger drift must not drop a native Hold or Draw tap.")
    duplicate = native.get("duplicate", {})
    require(duplicate.get("gradedOnce") is True and duplicate.get("sameHand") is True,
            "A rapid repeat tap must leave the same hand graded once.")
    require(native.get("savedPracticeBytesPreserved") is True and native.get("oldGradeAndStatsReopened") is True,
            "The in-place Android upgrade must preserve the existing practice.")
    edges = json.loads(args.edge_results.read_text())
    require(apk_sha == edges.get("apkAfterSha256") and
            all(edges.get(key) is True for key in (
                "cardEdgeHeld", "drawEdgeGradedOnce", "heldLabelReleased",
                "otherCardNotSelected", "drawReleaseOnCardIgnored", "canceledTouchIgnored",
            )),
            "The exact signed APK must pass edge taps, HELD label taps, and rejected touch releases.")
    web_pinch = json.loads(args.web_pinch_results.read_text())
    require(sha256(html).hexdigest() == web_pinch.get("htmlSha256") and
            all(web_pinch.get(key) is True for key in ("pinchAndSpreadFixed", "scrollWorks", "twoFingerHoldWorks",
                                                       "reloadRestoresScale")),
            "The exact browser HTML must pass pinch, spread, scroll, simultaneous holds, and zoomed-tab reload.")
    native_pinch = json.loads(args.native_pinch_results.read_text())
    require(apk_sha == native_pinch.get("apkAfterSha256") and native_pinch.get("noZoomOnNativePinch") is True,
            "The exact signed APK must pass the Android pinch and spread checks.")
    print("Android release gate passed for the exact signed APK.")


if __name__ == "__main__":
    main()
