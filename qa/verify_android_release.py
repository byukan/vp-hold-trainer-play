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
    args = parser.parse_args()

    with ZipFile(args.apk) as apk:
        require(apk.read("assets/index.html") == args.tested_html.read_bytes(),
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

    native = json.loads(args.native_results.read_text())
    require(sha256(args.apk.read_bytes()).hexdigest() == native.get("apkAfterSha256"),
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
    print("Android release gate passed for the exact signed APK.")


if __name__ == "__main__":
    main()
