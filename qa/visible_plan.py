"""Define the browser cases used by the runner and the release gate."""

PORTRAIT = [(320, 460), (320, 488), (375, 540), (390, 536), (430, 571), (430, 601),
            (360, 640), (390, 844), (412, 915), (430, 932)]
LANDSCAPE = [(480, 320), (568, 320), (653, 280), (844, 390)]
DESKTOP = [(1280, 900)]
ENGINES = ("chromium", "webkit")

TITLE_LAYOUT = "title, spacing, progress and Draw tap area"
TRAINER_FIRST_FOLD = "first-fold Trainer, pays, holds and grade"
TRAINER_REVIEW = "direct Show EVs, 32 rows, close, reload and next deal"
PAIRED_QUIZ = "paired entry, anti-peek, chart and review"
NORMAL_QUIZ = "normal quiz first-fold DRAW"
PAIRED_QUIZ_SIZES = [(320, 488), (390, 844)]
NORMAL_QUIZ_SIZE = (320, 488)

HINT_CASES = [(320, 488, denom) for denom in (1, 25, 100, 10000)]
LANDSCAPE_HINT_CASES = [(568, 320, 1)]

GESTURE_REGRESSION_CASES = [
    (390, 844, "Two-finger drag retains holds and selects crossed cards", "two_finger_card_swipe"),
    (320, 488, "A second swipe releases cards held by the first swipe", "reversible_card_swipe"),
]

SELECTION_PARITY_REGRESSION_CASES = [
    (320, 488, "Retracing a swipe toggles only the card re-entered", "retrace_card_swipe"),
    (390, 844, "A surviving finger toggles each card it enters", "independent_card_reentry"),
    (390, 844, "Two touches on the same card each take effect", "same_card_contacts"),
]

RAPID_DEAL_REGRESSION_CASES = [
    (390, 844, "A fresh touch deals immediately after Draw", "rapid_deal_touch"),
    (1280, 900, "A fresh mouse click deals immediately after Draw", "rapid_deal_mouse"),
    (1280, 900, "A fresh key press deals immediately after Draw", "rapid_deal_keyboard"),
]

FINISH_THREE_REGRESSION_CASES = [
    (360, 800, "Tall portrait lifts large cards and Draw together", "tall_phone_reach"),
    (375, 812, "Tall portrait lifts large cards and Draw together", "tall_phone_reach"),
    (390, 844, "Tall portrait lifts large cards and Draw together", "tall_phone_reach"),
    (430, 932, "Tall portrait lifts large cards and Draw together", "tall_phone_reach"),
    (320, 488, "Last hand survives immediate Deal and reload", "last_hand_after_deal"),
    (390, 844, "Last hand survives immediate Deal and reload", "last_hand_after_deal"),
    (390, 844, "Hold and Release sound distinct and respect mute", "hold_release_audio"),
]

DETAIL_CASES = [
    *FINISH_THREE_REGRESSION_CASES,
    (320, 488, "Compact portrait keeps large cards and Draw reachable", "standard_phone_reach"),
    (360, 799, "Portrait just below tall height keeps cards and Draw reachable", "standard_phone_reach"),
    (430, 816, "Wide portrait below tall aspect keeps cards and Draw reachable", "standard_phone_reach"),
    (390, 844, "Enlarged text keeps Draw pinned and cards reachable", "enlarged_phone_reach"),
    (320, 488, "Paired Quiz Last hand reveals both grades after Hand B", "paired_last_hand"),
    (320, 488, "Wider portrait cards leave separate tap targets", "wider_portrait_cards"),
    (390, 844, "Wider portrait cards leave separate tap targets", "wider_portrait_cards"),
    (430, 932, "Wider portrait cards leave separate tap targets", "wider_portrait_cards"),
    (320, 488, "Deck artwork and portrait play", "deck_art_portrait"),
    (390, 844, "Deck artwork and portrait play", "deck_art_portrait"),
    (320, 488, "Cabinet theme and stable portrait play", "cabinet_portrait"),
    (390, 844, "Cabinet theme and stable portrait play", "cabinet_portrait"),
    (320, 488, "Ordinary Quiz inline Why and review", "ordinary_quiz_review"),
    (390, 844, "Quiz selection starts fresh with a paused round", "fresh_quiz_start"),
    (320, 488, "Cross Trainer inline Why and review", "cross_trainer_review"),
    (601, 760, "Cross Trainer inline Why and review", "cross_trainer_review"),
    (320, 440, "Very short paired grade keeps Why and controls visible", "compact_pair_review"),
    (320, 480, "Paired quiz keeps feedback at the card-width transition", "compact_pair_review"),
    (390, 494, "Short wide paired quiz keeps feedback and separate cards", "compact_pair_review"),
    (430, 494, "Short wide paired quiz keeps feedback and separate cards", "compact_pair_review"),
    (320, 488, "Large wager inline Why and EV above cards", "large_wager_inline_review"),
    (320, 488, "Three to a royal explanation after reload", "royal_hint"),
    (1280, 900, "Three to a royal explanation after reload", "royal_hint"),
    (390, 844, "Royal rule and actual wrong-hold loss", "royal_actual_loss"),
    (390, 844, "Ordinary hold explanation", "ordinary_hint"),
    (390, 844, "Tied holds explanation", "tied_hint"),
    (390, 844, "Combined tied holds correctly graded a miss", "tied_wrong_hold"),
    (390, 844, "Checker lists ties and highlights one optimal hold", "checker_tied_holds"),
    (390, 844, "Exact stock return and SD across wagers", "standard_wager_estimates"),
    (390, 844, "Custom aggregate limits and exact hold EV", "custom_wager_summary"),
    (320, 488, "Checker deck and hint", "checker_hint"),
    (360, 640, "Checker deck and hint", "checker_hint"),
    (375, 667, "Checker deck and hint", "checker_hint"),
    (390, 844, "Checker deck and hint", "checker_hint"),
    (320, 488, "Checker keeps keyboard focus visible", "checker_keyboard_focus"),
    (320, 488, "Compact incorrect hold correction and badges", "compact_correction"),
    (320, 488, "Rapid Deal and first-tap Draw with and without holds", "first_tap_draw"),
    *RAPID_DEAL_REGRESSION_CASES,
    (390, 844, "A stale Draw contact cannot deal", "stale_draw_contact"),
    (1280, 900, "Held or stale keys cannot deal", "stale_draw_key"),
    (390, 844, "A fast quiz deal advances once and resumes the next hand", "rapid_quiz_deal"),
    (390, 844, "Edge taps on Hold and Draw", "edge_taps"),
    (390, 844, "Overlapping Hold and Draw grade committed card", "overlapping_hold_draw"),
    (320, 488, "Hold registers on contact before Draw or release", "hold_on_contact"),
    (390, 844, "Both simultaneous card contacts hold before release", "simultaneous_card_contacts"),
    (320, 488, "One sparse swipe holds all five cards", "sparse_card_swipe"),
    *GESTURE_REGRESSION_CASES,
    *SELECTION_PARITY_REGRESSION_CASES,
    (390, 844, "A swipe follows card columns after leaving the row", "active_card_swipe_outside_row"),
    (390, 844, "A mixed swipe toggles each crossed card once", "mixed_card_swipe"),
    (1280, 900, "Mouse swipes and keyboard can reverse individual holds", "mouse_and_keyboard_holds"),
    (390, 844, "Pinch policy on playfield and scroll panels", "pinch_policy"),
    (320, 488, "Inline EV and explanation above cards", "inline_review_above_hand"),
    (390, 844, "Inline EV and explanation above cards", "inline_review_above_hand"),
    (430, 932, "Inline EV and explanation above cards", "inline_review_above_hand"),
    (320, 488, "Enlarged practice progress and wager", "large_text_progress"),
    (320, 488, "Enlarged text shows whole grade and Why", "enlarged_grade_review"),
    (320, 488, "Text spacing preserves Replay and review content", "text_spacing_review"),
    (390, 844, "Empty Replay actions", "replay_empty"),
    (320, 488, "Populated Replay, chart, retests and isolated progress", "populated_replay"),
]
LANDSCAPE_DETAILS = [
    (844, 390, "Landscape keeps large cards and Draw reachable", "standard_phone_reach"),
    (480, 320, "Both simultaneous card contacts hold before release", "simultaneous_card_contacts"),
    (480, 320, "Two-finger drag retains holds and selects crossed cards", "two_finger_card_swipe"),
    (480, 280, "Text spacing preserves verdict and review content", "text_spacing_review"),
    (653, 280, "Landscape inline Why and EV visible", "landscape_inline_review"),
    (459, 280, "Compact landscape first-fold Draw, Why and wager", "compact_landscape_review"),
    (480, 280, "Compact landscape first-fold Draw, Why and wager", "compact_landscape_review"),
    (653, 301, "Compact landscape first-fold Draw, Why and wager", "compact_landscape_review"),
    (844, 501, "Compact landscape first-fold Draw, Why and wager", "compact_landscape_review"),
    (844, 571, "Cross Trainer inline Why and review", "cross_trainer_review"),
    (844, 821, "Landscape high-wager inline Why and EV", "compact_landscape_review"),
    (1280, 900, "Desktop high-wager inline Why and EV", "compact_landscape_review"),
]


def name(engine: str, width: int, height: int, label: str) -> str:
    return f"{engine} {width}×{height} {label}"


def hint_label(denom: int) -> str:
    return f"Why? at ${denom:g}/coin"


def plan_names() -> set[str]:
    viewport_checks = [
        (width, height, label)
        for width, height in PORTRAIT + LANDSCAPE + DESKTOP
        for label in (
            (TITLE_LAYOUT, TRAINER_FIRST_FOLD, TRAINER_REVIEW) if width < 1000 else
            (TRAINER_FIRST_FOLD, TRAINER_REVIEW)
        )
    ]
    quizzes = [(width, height, PAIRED_QUIZ) for width, height in PAIRED_QUIZ_SIZES]
    quizzes.append((*NORMAL_QUIZ_SIZE, NORMAL_QUIZ))
    hints = [(width, height, hint_label(denom)) for width, height, denom in HINT_CASES + LANDSCAPE_HINT_CASES]
    details = [(width, height, label) for width, height, label, _ in DETAIL_CASES + LANDSCAPE_DETAILS]
    return {name(engine, width, height, label) for engine in ENGINES
            for width, height, label in viewport_checks + quizzes + hints + details}
