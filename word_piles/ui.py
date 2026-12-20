from __future__ import annotations

import copy

from aqt import mw
from aqt.operations import QueryOp
from aqt.qt import (
    QAbstractItemView, QApplication, QComboBox, QDialog, QDialogButtonBox,
    QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
    QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget,
    QVBoxLayout, QWidget, Qt, QShortcut, QKeySequence, QTimer,
)
from aqt.utils import showWarning, tooltip

from .core import export_text, presets
from .settings import setup
from .history import location, access, cutoff
from aqt.qt import QPlainTextEdit, QLocale


def language(cfg):
    value = cfg.get("language","auto")
    return ("ru" if QLocale.system().name().startswith("ru") else "en") if value=="auto" else value

from .service import guess_fields, make_rows, read_snapshot


class SettingsDialog(QDialog):
    def __init__(self, parent, models, config):
        super().__init__(parent)
        self.t = tr = parent.t
        self.setWindowTitle(tr("Настройки стопок","Word Piles settings"))
        self.resize(730, 580)
        self.config = copy.deepcopy(config)
        outer = QVBoxLayout(self)
        tabs = QTabWidget()
        outer.addWidget(tabs)
        general = QWidget()
        tabs.addTab(general,tr("Основные","General"))
        root = QVBoxLayout(general)
        self.lang = QComboBox()
        self.lang.addItems(["Русский","English"])
        self.lang.setCurrentIndex(int(language(config)=="en"))
        root.addWidget(self.lang)
        setup(self,tabs,config,tr)
        label = QLabel(self.t("Поля карточек: выбери, где слово и где перевод. Обратные карточки одной записи объединяются.","Select the word and meaning fields. Reverse cards share one row."))
        label.setWordWrap(True)
        root.addWidget(label)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        fields_form = QFormLayout(container)
        self.mappings = []
        for model in sorted(models, key=lambda m: m["name"]):
            names = [f["name"] for f in model["flds"]]
            if not names:
                continue
            word_idx, meaning_idx = guess_fields(names)
            configured = config.get("fields", {}).get(model["name"], {})
            word = QComboBox()
            word.addItems(names)
            word.setCurrentText(configured.get("word", names[word_idx]))
            meaning = QComboBox()
            meaning.addItem(self.t("Без перевода","No meaning"), "")
            for name in names:
                meaning.addItem(name, name)
            meaning_name = configured.get("meaning", names[meaning_idx] if meaning_idx >= 0 else "")
            index = meaning.findData(meaning_name)
            meaning.setCurrentIndex(max(0, index))
            row = QWidget()
            layout = QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(word)
            layout.addWidget(QLabel("→"))
            layout.addWidget(meaning)
            fields_form.addRow(model["name"], row)
            self.mappings.append((model["name"], word, meaning))
        scroll.setWidget(container)
        root.addWidget(scroll)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

    def result_config(self):
        self.config.pop("previous", None)
        self.config.update({k:v.value() for k,v in self.spins.items()})
        self.config.update(language=("ru","en")[self.lang.currentIndex()], prompts=self.prompts,
                           preset=self.choice.currentIndex(),stats=self.stats.isChecked(),
                           attempts=self.attempts.currentIndex())
        self.config.pop("_path",None)
        self.config["fields"] = {name: {"word": word.currentText(), "meaning": meaning.currentData()}
                                 for name, word, meaning in self.mappings}
        return self.config


class WordPilesDialog(QDialog):
    def __init__(self, parent, package):
        super().__init__(parent)
        self.package = package
        self.lang = language(self.get_config())
        self.t = lambda ru,en: en if self.lang=="en" else ru
        tr = self.t
        self.snapshot = None
        self.busy = False
        self.rows = [[], []]
        self.tables = []
        self.setWindowTitle(self.t("Стопки слов · 0.3","Word Piles · 0.3"))
        self.resize(1050, 650)
        root = QVBoxLayout(self)
        title = QLabel(self.t("<h2>Стопки слов</h2>","<h2>Word Piles</h2>"))
        root.addWidget(title)
        self.explanation = QLabel(self.t("Загружаю историю ответов…","Loading reviews…"))
        self.explanation.setWordWrap(True)
        root.addWidget(self.explanation)
        filters = QHBoxLayout()
        filters.addWidget(QLabel(self.t("По","Through")))
        self.day = QComboBox()
        self.day.setMinimumWidth(165)
        self.day.currentIndexChanged.connect(self.render)
        filters.addWidget(self.day)
        self.first = QComboBox()
        self.first.currentIndexChanged.connect(self.render)
        filters.insertWidget(0,self.first)

        filters.addWidget(QLabel(self.t("Колода:","Deck")))
        self.deck = QComboBox()
        self.deck.setMinimumWidth(220)
        self.deck.currentIndexChanged.connect(self.render)
        filters.addWidget(self.deck, 1)
        self.refresh = QPushButton(self.t("Обновить","Refresh"))
        self.refresh.clicked.connect(self.reload)
        filters.addWidget(self.refresh)
        self.settings_button = QPushButton(self.t("Настройки","Settings"))
        self.settings_button.clicked.connect(self.settings)
        filters.addWidget(self.settings_button)
        root.addLayout(filters)
        self.search = QLineEdit()
        self.search.setPlaceholderText(self.t("Поиск по слову или переводу…","Search words or meanings…"))
        self.search.textChanged.connect(self.render)
        root.addWidget(self.search)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        for name in (self.t("По дням","Study days"), self.t("Трудные сейчас","Difficult now")):
            page = QWidget()
            layout = QVBoxLayout(page)
            table = QTableWidget(0, 6)
            table.setHorizontalHeaderLabels([self.t("Слово","Word"), self.t("Перевод","Meaning"), self.t("Снова","Again"), self.t("Трудно","Hard"), self.t("Хорошо / Легко","Good / Easy"), self.t("Направления","Direction / score")])
            table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
            table.setAlternatingRowColors(True)
            table.setWordWrap(False)
            table.verticalHeader().setVisible(False)
            header = table.horizontalHeader()
            for i in range(6):
                header.setSectionResizeMode(i, QHeaderView.ResizeMode.Interactive)
            table.setColumnWidth(0, 155)
            table.setColumnWidth(1, 230)
            for i in (2, 3):
                table.setColumnWidth(i, 65)
            table.setColumnWidth(4, 120)
            header.setStretchLastSection(True)
            table.doubleClicked.connect(self.open_source)
            layout.addWidget(table)
            self.tables.append(table)
            self.tabs.addTab(page, name)
        self.tabs.currentChanged.connect(self.update_status)
        self.history = QPlainTextEdit()
        self.history.setReadOnly(True)
        self.history.setMaximumHeight(95)
        root.addWidget(self.history)
        for table in self.tables:
            table.itemSelectionChanged.connect(self.show_history)
        self.status = QLabel()
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        actions = QHBoxLayout()
        for label, mode in ((self.t("С переводами","With meanings"), "meaning"), (self.t("Для нейронки","Copy for AI"), "ai")):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, m=mode: self.copy_rows(m))
            actions.addWidget(button)
        self.preset = QComboBox()
        self.preset.addItems([n for n,_ in presets(self.lang=="en")])
        self.preset.setCurrentIndex(self.get_config().get("preset",0))
        actions.insertWidget(1,self.preset)
        actions.addStretch()
        source = QPushButton(self.t("Открыть в Anki","Open in Anki"))
        source.clicked.connect(self.open_source)
        actions.addWidget(source)
        close = QPushButton(self.t("Закрыть","Close"))
        close.clicked.connect(self.close)
        actions.addWidget(close)
        root.addLayout(actions)
        hint = QLabel(self.t("Копируется выделение или весь список. ","Copies selection or all visible rows. ") +
                      "⌘/Ctrl+C · "+self.t("с переводами","with meanings")+"    ⌘/Ctrl+Shift+C · AI")
        hint.setWordWrap(True)
        root.addWidget(hint)
        self.shortcuts = []
        for key, mode in (("Ctrl+C", "meaning"), ("Ctrl+Shift+C", "ai")):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(lambda m=mode: self.copy_rows(m))
            self.shortcuts.append(shortcut)
        self.day_timer = QTimer(self)
        self.day_timer.setInterval(60_000)
        self.day_timer.timeout.connect(self.check_day)
        self.day_timer.start()

    def check_day(self):
        if self.isVisible() and self.snapshot is not None:
            import time
            from .core import study_day
            if study_day(int(time.time() * 1000), self.snapshot.rollover) != self.snapshot.today:
                self.reload()

    def get_config(self):
        return mw.addonManager.getConfig(self.package) or {"threshold": 3, "fields": {}}

    def reload(self):
        if self.busy:
            self.pending = True
            return
        self.pending = False
        if mw.col is None:
            return
        self.busy = True
        self.refresh.setEnabled(False)
        self.settings_button.setEnabled(False)
        config = self.options()
        QueryOp(parent=self, op=lambda col: read_snapshot(col, config), success=self.loaded).failure(self.failed).run_in_background()

    def failed(self, error):
        self.busy = False
        self.refresh.setEnabled(True)
        self.settings_button.setEnabled(True)
        showWarning(self.t("Не удалось прочитать историю ответов","Could not read reviews")+"\n" + str(error), parent=self)

    def loaded(self, snapshot):
        self.busy = False
        self.refresh.setEnabled(True)
        self.settings_button.setEnabled(True)
        if getattr(self,"pending",False):
            self.reload()
            return
        old_day = self.day.currentData()
        if self.snapshot is not None and old_day == self.snapshot.today:
            old_day = snapshot.today
        self.snapshot = snapshot
        old_deck = self.deck.currentData()
        self.day.blockSignals(True)
        self.deck.blockSignals(True)
        self.day.clear()
        for day in snapshot.days:
            self.day.addItem(day + (self.t(" · сегодня"," · today") if day == snapshot.today else ""), day)
        idx = self.day.findData(old_day)
        self.day.setCurrentIndex(max(0, idx))
        self.deck.clear()
        self.deck.addItem(self.t("Все колоды","All decks"), 0)
        for did, name in sorted(snapshot.decks, key=lambda d: d[1]):
            self.deck.addItem(name, did)
        self.deck.setCurrentIndex(max(0, self.deck.findData(old_deck)))
        self.day.blockSignals(False)
        self.deck.blockSignals(False)
        self.first.blockSignals(True)
        old = self.first.currentData()
        self.first.clear()
        self.first.addItem(self.t("Один день","Single day"),None)
        for d in snapshot.days:
            self.first.addItem(self.t("С ","From ")+d,d)
        self.first.setCurrentIndex(max(0,self.first.findData(old)))
        self.first.blockSignals(False)
        self.explanation.setText(self.t("Начало учебного дня","Study day starts")+f" · {snapshot.rollover:02}:00")
        self.render()

    def render(self, *_):
        if self.snapshot is None:
            return
        day = self.day.currentData() or self.snapshot.today
        deck_id = self.deck.currentData() or 0
        needle = self.search.text().strip().casefold()
        for index, table in enumerate(self.tables):
            a,b = sorted((self.first.currentData() or day,day))
            rows = make_rows(self.snapshot, b, bool(index), deck_id,a)
            if needle:
                rows = [r for r in rows if needle in (r["word"] + " " + r["meaning"]).casefold()]
            table.blockSignals(True)
            self.rows[index] = rows
            table.setRowCount(0)
            table.setRowCount(len(rows))
            for row_idx, row in enumerate(rows):
                again, hard, good, easy = row["ratings"]
                values = (row["word"], row["meaning"], str(again), str(hard), f"{good} / {easy}", (f"★ {row['score']:g} · " if index else "") + row["directions"])
                for col_idx, value in enumerate(values):
                    item = QTableWidgetItem(value)
                    item.setToolTip(row["detail"])
                    if col_idx in (2, 3, 4):
                        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    table.setItem(row_idx, col_idx, item)
            table.blockSignals(False)
            self.tabs.setTabText(index, (self.t("По дням","Study days") if index == 0 else self.t("Трудные сейчас","Difficult now")) + f" · {len(rows)}")
        self.update_status()

    def update_status(self, *_):
        index = self.tabs.currentIndex()
        self.first.setEnabled(index==0)
        self.day.setEnabled(index==0)
        self.status.setText(self.t("Трудные · баллы и причины в последнем столбце. Счётчики с момента входа.",
                                   "Difficulty score and reasons in last column. Counts since entry.") if index else
                            self.t("Одна строка на запись за выбранный период.","One row per note in the selected period."))
        if self.snapshot and self.snapshot.skipped:
            self.status.setText(self.status.text()+self.t(" Пропущено без слова: "," Missing word: ")+str(self.snapshot.skipped))
        self.show_history()

    def show_history(self):
        i = self.tabs.currentIndex()
        idx = self.tables[i].currentRow()
        if 0 <= idx < len(self.rows[i]) and self.tables[i].selectedItems():
            row = self.rows[i][idx]
            self.history.setPlainText(row["detail"]+"\n"+"\n".join(
                f"{d} · {name} [{r}] {value!r}" for d,name,r,value in row["attempts"]))
        else:
            self.history.setPlainText(self.t("Выбери слово для просмотра попыток.","Select a word to inspect attempts."))

    def options(self):
        cfg = copy.deepcopy(self.get_config())
        cfg["language"] = self.lang
        if hasattr(mw,"pm"):
            cfg["_path"] = location(mw)
        return cfg

    def export(self,rows,mode,cfg):
        day = self.day.currentData()
        span = " – ".join(sorted({self.first.currentData() or day,day}))
        return export_text(rows,mode,span,self.tabs.currentIndex()==1,cfg)

    def preview(self,cfg):
        dialog = QDialog(self)
        dialog.resize(700,500)
        layout = QVBoxLayout(dialog)
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setPlainText(self.export(self.selected_rows(),"ai",cfg))
        layout.addWidget(view)
        dialog.exec()

    def selected_rows(self):
        index = self.tabs.currentIndex()
        selected = sorted({i.row() for i in self.tables[index].selectionModel().selectedRows()})
        return [self.rows[index][i] for i in selected] if selected else self.rows[index]

    def copy_rows(self, mode):
        if self.busy:
            tooltip(self.t("Дождись загрузки истории","Please wait for reviews to load"), parent=self)
            return
        rows = self.selected_rows()
        if not rows:
            tooltip(self.t("Список пуст","Empty list"), parent=self)
            return
        text = self.export(rows, mode, dict(self.options(),preset=self.preset.currentIndex()))
        QApplication.clipboard().setText(text)
        tooltip(self.t("Скопировано: ","Copied: ")+str(len(rows)), parent=self)

    def open_source(self, *_):
        index = self.tabs.currentIndex()
        selected = sorted({i.row() for i in self.tables[index].selectionModel().selectedRows()})
        if not selected:
            tooltip(self.t("Выдели слово в таблице","Select a word"), parent=self)
            return
        nids = [str(self.rows[index][i]["nid"]) for i in selected]
        from aqt import dialogs
        browser = dialogs.open("Browser", mw)
        browser.form.searchEdit.lineEdit().setText("nid:" + ",".join(nids))
        browser.onSearchActivated()

    def settings(self):
        if self.snapshot is None or self.busy:
            return
        cfg = self.options()
        cfg["preset"] = self.preset.currentIndex()
        dialog = SettingsDialog(self, self.snapshot.models, cfg)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new = dialog.result_config()
            access(cfg["_path"],cutoff(self.snapshot.rollover,new["retention_days"]),enable=dialog.record.isChecked())
            mw.addonManager.writeConfig(self.package,new)
            self.preset.setCurrentIndex(new["preset"])
            if self.lang != new["language"]:
                from . import close_piles, open_piles
                close_piles()
                open_piles()
            else:
                self.reload()
