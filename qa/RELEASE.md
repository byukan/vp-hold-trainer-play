# Trainer release checks

Treat every primary action as both a visible control and a working action. A chart with 32 correct rows can still fail the release check if a player cannot find its opener.

## Before publishing

1. Run the visible-journey check on the exact HTML intended for the web. For an Android release, repeat it on the HTML extracted from the signed APK. Keep the results separate by artifact.
2. Review the captured first screens before looking at selectors or tap coordinates. From a normal player’s perspective, find Draw, the post-grade EV chart, the explanation action, and the first action in a quiz. Compare them with the previous release. Check adjacent actions when adding a button, such as **Why?** beside **Show EVs**.
3. Verify that primary controls are fully in view and usable at the tested phone sizes before any automation scrolls. Test the effect of tapping the visible control, the lock before grading, chart scrolling, focus return, and the next hand. Check ordinary and paired quizzes, a known explanation, an empty and populated Replay, and the same full deck in Checker.
4. Run the existing grading, gesture, recovery, and payout checks. For an APK update, also install the exact signed candidate over the previous release in an isolated Android environment, check held and graded hand recovery and data retention, and exercise touch and system Back. Use the native result alongside the browser result for the extracted HTML.

Record the Android WebView version and inspect the compact native graded screen before any tap. Check the verdict title, Why?, and Show EVs against the verdict border with the known A-versus-K blocker hand at $100 per coin. A control can appear in the native accessibility tree and respond to taps while still being partly clipped.

Keep a graded 5♣ J♥ Q♥ K♠ A♥ fixture from the previous signed APK. After an in-place update, check that its grade is preserved, Why? shows the three-to-a-royal rule and +4.116559 credits per hand, and a discard-all answer shows its own 5.556733-credit loss. Check the buttons and explanation on the rendered Android screen.

Playwright’s standard visibility check and automatic scroll on `Locator.tap()` are useful for behavior tests. For the first-screen checks below, the runner measures viewport exposure, checks the actual hit point, and taps those coordinates. [Visibility checks](https://playwright.dev/docs/actionability#visible) · [Tap behavior](https://playwright.dev/docs/api/class-locator#locator-tap)

```sh
uv run --with playwright==1.58.0 playwright install chromium webkit
uv run --with playwright==1.58.0 python qa/visible_journeys.py index.html --evidence /tmp/vp-web-check
unzip -p /path/to/signed-release.apk assets/index.html > /tmp/vp-apk-index.html
uv run --with playwright==1.58.0 python qa/visible_journeys.py /tmp/vp-apk-index.html --portrait-only --evidence /tmp/vp-android-check
```

The runner exits nonzero if an expected action is absent, clipped, obscured, cropped, or fails its journey. The signed Android 1.8.0 release and the pre-fix browser commit `f5c070c` provide known-failing fixtures. Run those when changing the checks to verify the original defects are still detected.

## After publishing

Compare the HTML from the public Pages URL with the tested web file. Re-run the visible-journey check on the public URL and inspect the screenshots. For Android releases, download the public APK from the QR destination and compare its bytes to the tested signed file. Record the results for each delivery surface.
