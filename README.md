# Word Piles 0.3.0 for Anki Desktop

[Русский](README.ru.md) · [Changes](CHANGELOG.md)

Turn today’s vocabulary reviews into a practice prompt. Inspect what you typed, spot recurring trouble in each direction and copy the result into a tutor of your choice. Word Piles makes no network requests and never changes scheduling or note fields.

[**Download Word_Piles_0.3.0.ankiaddon**](https://github.com/byKisly/anki-word-piles/releases/download/v0.3.0/Word_Piles_0.3.0.ankiaddon)

## Do I need to type my answers?

**No.** If you press Space to reveal a card and then rate it, you get daily lists, difficulty ranking and practice prompts. With Anki’s built-in `{{type:Field}}` input you can also save what you typed. No special deck is required.

For example, if you typed *confident* for *convincing*, the exported prompt can include the attempt and your rating. Paste it into your preferred AI chat to practise the difference. Nothing is sent automatically.

## Install

1. Download the .ankiaddon asset from [Releases](https://github.com/byKisly/anki-word-piles/releases), or run `python3 build.py` from the repository and use the package in `dist/`.
2. In Anki Desktop choose **Tools → Add-ons → Install from file**, select the package and restart. Version 0.2 uses the same package ID as 0.1. Existing custom thresholds may carry over.
3. Open **Tools → Word Piles**. Check **Settings → General** for the language and word/meaning fields. Enable recording in **History** before your next review if you want to inspect typed answers.

Requires Anki Desktop with Python add-ons. Automated checks used Anki 25.09.4 on macOS arm64 with offscreen Qt. The 0.3.0 upgrade was verified in Anki with recording enabled and 30-day retention. Live reviews in both directions, clipboard export and undo were tested with 0.2.0. Other environments remain untested. No API key or extra runtime library is needed.

## Daily workflow

- **Study days** opens on today, respecting Anki’s day boundary. Keep **Single day** or set both endpoints of an inclusive range. Reverse cards of a note share a row. Distinct notes with the same spelling remain separate. Deck selection includes subdecks and filters notes, not individual review events.
- Select a row to inspect ratings and saved attempts. Double-click to open the note in Browse. Copy selected rows or leave everything unselected to copy the filtered list.
- **With meanings** copies plain pairs. **Copy for AI** includes a fixed rating legend followed by the chosen editable preset and data. In **AI practice** edit, reset or preview Practice, Mistakes, Grammar and Exam. Choose all attempts, Again only or none. Statistics are optional. Settings are shared across profiles except recording consent and stored answers.
- Shortcuts use Cmd on Mac and Ctrl elsewhere. **Cmd/Ctrl+Shift+J** opens the window, **Cmd/Ctrl+C** copies pairs and **Cmd/Ctrl+Shift+C** copies a prompt when the table has focus.

## Difficult now

This tab ignores the date selector. A direction qualifies with three Again ratings in a day, Again on two days or Hard on three days within seven calendar study days. Change each threshold independently in Difficulty. Zero disables a rule. The window must cover enough days for a rule to trigger.

Two reviewed days with only Good/Easy in that direction remove it. A lapse or Hard resets progress. Skipped days do nothing. The last column shows reasons and clean-day progress. At the latest problem in each active direction, count 3 points per Again and 1 per Hard in its window since the last recovery. Divide by one plus clean days and sum across active directions. Higher scores appear first. Counts cover both directions since the earliest active entry. Scores are a prioritization aid, not a memory estimate.

## Local data

Recording is off by default. Standard Anki type-answer fields only. Custom text boxes and reviews on other devices cannot supply typed history. Existing reviews still contribute ratings. Undo removes the review from the next refreshed view. Its local text can remain until expiry. The latest note fields are used even if a note changed.

Plaintext answers live in `word-piles.sqlite3` in the profile directory, outside the collection. In Settings → History choose 1–365 study days including today (default 30). Shortening the period removes older attempts on save. The old default moves to 30 days. Shorter custom periods are preserved. Cleanup runs on profile open, periodically while active and on access. Disabling capture stops new records. Use **Clear history** to delete saved attempts immediately before removing the add-on. Copied text may include personal data. Check the preview before sharing.

## Development

Run `python3 -m unittest discover -s tests` and use Anki’s Python for `tests/smoke.py` (temporary synthetic collection). Build with `python3 build.py`. The archive contains only explicitly listed runtime files, documentation and license.
