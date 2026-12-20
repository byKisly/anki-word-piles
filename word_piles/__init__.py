"""Word Piles 0.3.0 — desktop Anki add-on."""
from aqt import mw
from aqt.qt import QAction, QKeySequence

from .ui import WordPilesDialog

_dialog = None


def open_piles():
    global _dialog
    if mw is None or mw.col is None:
        return
    if _dialog is None:
        _dialog = WordPilesDialog(mw, __name__)
    _dialog.show()
    _dialog.raise_()
    _dialog.activateWindow()
    _dialog.reload()


if mw is not None:
    action = QAction("Word Piles · Стопки слов…", mw)
    action.setShortcut(QKeySequence("Ctrl+Shift+J"))
    action.triggered.connect(open_piles)
    mw.form.menuTools.addAction(action)
    # Keep the action alive, and close the window before switching profiles.
    from aqt import gui_hooks

    def close_piles():
        global _dialog
        if _dialog is not None:
            _dialog.close()
            _dialog.deleteLater()
            _dialog = None

    gui_hooks.profile_will_close.append(close_piles)

    def update_piles(*_):
        if _dialog is not None and _dialog.isVisible():
            _dialog.reload()

    gui_hooks.operation_did_execute.append(update_piles)

    from .history import access, location, cutoff, capture, retention_days
    from aqt.qt import QTimer
    from aqt.utils import tooltip

    def options():
        return mw.addonManager.getConfig(__name__) or {}

    def on_answer(reviewer, card, ease):
        try:
            capture(mw, reviewer, card, ease, options())
        except Exception as error:
            tooltip("Word Piles: " + type(error).__name__)
        update_piles()

    def prune(*args):
        if mw.col is not None:
            try:
                access(location(mw), cutoff(mw.col.get_preferences().scheduling.rollover,
                                            retention_days(options())))
            except Exception as error:
                tooltip("Word Piles: " + type(error).__name__)

    gui_hooks.reviewer_did_answer_card.append(on_answer)
    gui_hooks.profile_did_open.append(prune)
    timer = QTimer(mw)
    timer.timeout.connect(prune)
    timer.start(60000)
