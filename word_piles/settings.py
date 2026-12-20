from aqt.qt import (QCheckBox, QComboBox, QFormLayout, QLabel, QMessageBox,
                    QPlainTextEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget)
from .core import presets, rules, export_text
from .history import retention_days, access, cutoff


def setup(dialog, tabs, cfg, tr):
    def page(ru,en):
        tab = QWidget()
        tabs.addTab(tab,tr(ru,en))
        return QFormLayout(tab)

    form = page("Трудные", "Difficulty")
    form.addRow(QLabel(tr("0 отключает критерий входа. Учитывается каждое направление отдельно.",
                          "0 disables an entry rule. Each direction is tracked separately.")))
    dialog.spins = {}
    def spin(key,ru,en,value,low=0,high=365):
        box = QSpinBox()
        box.setRange(low,high)
        box.setValue(cfg.get(key,value))
        dialog.spins[key] = box
        form.addRow(tr(ru,en),box)
    spin("threshold","Снова за день","Again in one day",3,0,1000)
    spin("again_days","Дней со «Снова»","Days with Again",2)
    spin("hard_days","Дней с «Трудно»","Days with Hard",3)
    spin("window","Период анализа, дней","Window in days",7,1)
    spin("recovery","Успешных дней для выхода","Clean review days to recover",2,1)
    form = page("История","History")
    path = cfg.get("_path")
    dialog.record = QCheckBox(tr("Сохранять введённые ответы в этом профиле","Save typed answers in this profile"))
    form.addRow(dialog.record)
    form.addRow(QLabel(tr("Текст хранится локально без шифрования и может попасть в буфер обмена.",
                          "Plain text stored locally. Copied prompts may include answers.")))
    spin("retention_days","Срок хранения в днях, включая сегодня","Days to keep, including today",retention_days(cfg),1,365)
    dialog.spins["retention_days"].setValue(retention_days(cfg))
    form.addRow(QLabel(tr("От 1 до 365 дней. При сокращении срока старые ответы удалятся при сохранении.",
                          "1–365 days. Shortening the period deletes older answers when you save.")))
    size = QLabel()
    form.addRow(size)
    clear = QPushButton(tr("Очистить историю…","Clear history…"))
    form.addRow(clear)
    if path:
        dialog.record.setChecked(access(path,cutoff(dialog.parent().snapshot.rollover,retention_days(cfg)))[0])
        size.setText(f"SQLite · {path.stat().st_size/1024 if path.exists() else 0:.1f} KB")
    def wipe():
        if QMessageBox.question(dialog,"Word Piles",tr("Удалить все сохранённые попытки этого профиля сейчас?",
                                                      "Delete this profile’s saved attempts now?")) == QMessageBox.StandardButton.Yes:
            access(path,0,clear=True)
            dialog.parent().snapshot.attempts.clear()
            dialog.parent().render()
            clear.setEnabled(False)
    clear.clicked.connect(wipe)
    clear.setEnabled(bool(path and path.exists()))
    form = page("Для нейронки","AI practice")
    fixed = QLabel(rules(cfg.get("language")=="en"))
    fixed.setWordWrap(True)
    form.addRow(fixed)
    dialog.choice = QComboBox()
    defaults = presets(cfg.get("language")=="en")
    dialog.choice.addItems([name for name,_ in defaults])
    dialog.choice.setCurrentIndex(cfg.get("preset",0))
    form.addRow(dialog.choice)
    dialog.prompts = dict(cfg.get("prompts",{}))
    edit = QPlainTextEdit()
    form.addRow(edit)
    def load(i):
        edit.blockSignals(True)
        edit.setPlainText(dialog.prompts.get(str(i),defaults[i][1]))
        edit.blockSignals(False)
    load(dialog.choice.currentIndex())
    dialog.choice.currentIndexChanged.connect(load)
    edit.textChanged.connect(lambda:dialog.prompts.update({str(dialog.choice.currentIndex()):edit.toPlainText()}))
    reset = QPushButton(tr("Восстановить этот шаблон","Reset current preset"))
    def restore():
        dialog.prompts.pop(str(dialog.choice.currentIndex()),None)
        load(dialog.choice.currentIndex())
    reset.clicked.connect(restore)
    form.addRow(reset)
    dialog.attempts = QComboBox()
    dialog.attempts.addItems([tr("Все попытки","All attempts"),tr("Только Снова","Again only"),tr("Без попыток","No attempts")])
    dialog.attempts.setCurrentIndex(cfg.get("attempts",0))
    form.addRow(dialog.attempts)
    dialog.stats = QCheckBox(tr("Добавлять статистику","Include statistics"))
    dialog.stats.setChecked(cfg.get("stats",True))
    form.addRow(dialog.stats)
    preview = QPushButton(tr("Предпросмотр","Preview"))
    preview.clicked.connect(lambda:dialog.parent().preview(dialog.result_config()))
    form.addRow(preview)
