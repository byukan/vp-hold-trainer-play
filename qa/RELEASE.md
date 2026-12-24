# Trainer release checks

Treat every primary action as both a visible control and a working action. A chart with 32 correct rows can still fail the release check if a player cannot find its opener.

## Before publishing

1. Run the visible-journey check on the exact HTML intended for the web. For an Android release, repeat it on the HTML extracted from the signed APK. Keep the results separate by artifact.
2. Review screenshots of both the initial and graded screens. Compare them with the previous release, including the title inset, space between the paytable and verdict, size of Draw, readability of the correction, and any overlap with the progress and wager row. Inspect compact and tall portrait screens, short landscape screens, and the sizes immediately around layout changes.
3. Verify that primary controls are fully in view and usable at the tested phone sizes before any automation scrolls. Test visible taps, the lock before grading, chart scrolling, focus return, and the next hand. Exercise ordinary and paired quizzes, empty and populated Replay, and the full Checker deck by touch and keyboard. Check enlarged text when the practice stats and wager are visible together.
4. Run the existing grading, gesture, recovery, and payout checks. For an APK update, also install the exact signed candidate over the previous release in an isolated Android environment, check held and graded hand recovery and data retention, and exercise touch and system Back. Use the native result alongside the browser result for the extracted HTML.
5. For a browser update, run `tests/test_web_upgrade.py` from the source workspace with the previous live HTML and candidate HTML as its two arguments. Verify that the same browser origin retains practice and streaks and that newly graded hands alone contribute to EV accuracy.

Record the Android WebView version and inspect the compact native graded screen before any tap. Check the verdict title, Why?, and Show EVs against the verdict border with the known A-versus-K blocker hand at $100 per coin. A control can appear in the native accessibility tree and respond to taps while still being partly clipped.

On the exact signed Android build, send a two-finger spread and pinch through the Android touchscreen input path. Check that the title, card row, and Draw bounds stay fixed in both directions. Tap two cards at once and check that both holds register. Use Why? from a saved grade to check that the explanation opens over the hand, returns to the same position with Android Back and Back to hand, and leaves enlarged system text readable. Use the previous APK as a control when changing gesture handling.

On the browser build, send a two-finger spread and pinch through Chromium's mobile input path on the playfield, settings, the EV chart, and Why. Compare the visual viewport scale and control positions before and after each gesture. Check one-finger scrolling inside Settings and the chart, and two simultaneous card holds. Start with a zoomed tab on the old build and refresh that same tab to the update to verify it restores normal scale. In WebKit, verify the panning policy applies to each scroll surface and that the gesture-event fallback cancels page zoom without suppressing ordinary touch events.

After grading, require the entire short Why above the cards without scrolling the report. Exercise regular Trainer, an ordinary quiz, Cross Trainer, both hands of a paired quiz, Replay, and Checker. Use a short portrait viewport and short landscape, including a high denomination. Open and close the longer review on the same hand and compare the card coordinates and page scroll before and after.

Exercise Deal → Hold → Draw and Deal → Draw in a single native touchscreen sequence with no pause between actions. Verify that the first Draw grades the current hand, a repeated tap on a just-graded hand leaves its result visible, and the native compatibility click adds no action. Include a short same-card and Draw-button finger drift, a canceled gesture, and simultaneous card holds. Add the quick sequence to the visible browser checks with the app clock paused so test waits cannot hide an ignored tap.

Start taps just inside a card and Draw and release a few pixels into the neighboring space. Both should register once. Tap the visible HELD label to release that card. Verify a wider movement or a release over another card cannot trigger an unintended selection. Run those checks against the browser and the exact signed APK.

Before publishing an Android APK, run `python qa/verify_android_release.py <apk> <extracted-html> <browser-results.json> <native-tap-result.json> --edge-results <native-edge-result.json> --web-pinch-results <web-pinch-result.json> --native-pinch-results <native-pinch-result.json> --native-review-results <native-review-result.json>`. The gate requires the fast and edge browser cases, native taps and retention, and matching browser and native gesture and compact quiz review results for the exact HTML and APK being published.

Keep a graded 5♣ J♥ Q♥ K♠ A♥ fixture from the previous signed APK. After an in-place update, check that its grade is preserved, Why? shows the three-to-a-royal rule and +4.116559 credits per hand, and a discard-all answer shows its own 5.556733-credit loss. Check the buttons and explanation on the rendered Android screen.

Playwright’s standard visibility check and automatic scroll on `Locator.tap()` are useful for behavior tests. For the first-screen checks below, the runner measures viewport exposure, checks the actual hit point, and taps those coordinates. [Visibility checks](https://playwright.dev/docs/actionability#visible) · [Tap behavior](https://playwright.dev/docs/api/class-locator#locator-tap)

```sh
uv run --with playwright==1.58.0 playwright install chromium webkit
uv run --with playwright==1.58.0 python qa/visible_journeys.py index.html --evidence /tmp/vp-web-check
uv run --with playwright==1.58.0 python qa/verify_web_pinch.py --baseline /tmp/vp-prior-web.html --candidate index.html --evidence /tmp/vp-web-gestures
unzip -p /path/to/signed-release.apk assets/index.html > /tmp/vp-apk-index.html
uv run --with playwright==1.58.0 python qa/visible_journeys.py /tmp/vp-apk-index.html --portrait-only --evidence /tmp/vp-android-check
```

The runner exits nonzero if an expected action is absent, clipped, obscured, cropped, or fails its journey. The signed Android 1.8.0 release and the pre-fix browser commit `f5c070c` provide known-failing fixtures. Run those when changing the checks to verify the original defects are still detected.

## After publishing

Compare the HTML from the public Pages URL with the tested web file. Re-run the visible-journey check on the public URL and inspect the screenshots. For Android releases, download the public APK from the QR destination and compare its bytes to the tested signed file. Record the results for each delivery surface.
