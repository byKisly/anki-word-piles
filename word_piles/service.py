"""Read existing collection data using Anki's collection API. Never write it."""
from __future__ import annotations

import time
import re
from dataclasses import dataclass

from anki.utils import strip_html_media

from .core import analyze, study_day


WORD_NAMES = ("word", "expression", "term", "vocabulary", "english", "английский", "слово", "front")
MEANING_NAMES = ("translation", "meaning", "russian", "перевод", "русский", "back", "definition")


def guess_fields(names: list[str]) -> tuple[int, int]:
    lowered = [n.casefold().strip() for n in names]
    def find(candidates, fallback):
        return next((lowered.index(c) for c in candidates if c in lowered), fallback)
    word = find(WORD_NAMES, 0)
    meaning = find(MEANING_NAMES, 1 if len(names) > 1 else -1)
    if meaning == word:
        meaning = next((i for i in range(len(names)) if i != word), -1)
    return word, meaning


def clean(text: str) -> str:
    text = re.sub(r"\[sound:[^\]]*\]", "", text, flags=re.IGNORECASE)
    return " ".join(strip_html_media(text).split())


@dataclass
class Snapshot:
    histories: dict
    notes: dict
    days: list[str]
    today: str
    rollover: int
    models: list[dict]
    decks: list[tuple[int, str]]
    skipped: int
    attempts: dict
    config: dict


def read_snapshot(col, config: dict) -> Snapshot:
    now_ms = int(time.time() * 1000)
    rollover = col.get_preferences().scheduling.rollover
    today = study_day(now_ms, rollover)
    events = col.db.all(
        "select r.id, r.cid, c.nid, r.ease, r.type from revlog r "
        "join cards c on c.id=r.cid where r.ease between 1 and 4 "
        "and r.type between 0 and 3 and r.id<=? order by r.id", now_ms)
    histories = analyze(events, rollover, int(config.get("threshold", 3)), now_ms, config)
    models = list(col.models.all())
    model_map = {m["id"]: m for m in models}
    mappings = config.get("fields", {})
    decks = [(int(d.id), d.name) for d in col.decks.all_names_and_ids()]
    card_meta = {}
    note_decks: dict[int, set[int]] = {}
    for cid, nid, did, odid, ordinal in col.db.all("select id,nid,did,odid,ord from cards"):
        card_meta[cid] = ordinal
        note_decks.setdefault(nid, set()).add(odid or did)
    notes = {}
    skipped = 0
    for nid, mid, flds in col.db.all("select id,mid,flds from notes"):
        if nid not in histories:
            continue
        model = model_map.get(mid)
        if model is None:
            skipped += 1
            continue
        names = [f["name"] for f in model["flds"]]
        word_idx, meaning_idx = guess_fields(names)
        mapping = mappings.get(model["name"], {})
        if mapping.get("word") in names:
            word_idx = names.index(mapping["word"])
        if mapping.get("meaning") in names:
            meaning_idx = names.index(mapping["meaning"])
        if mapping.get("meaning") == "":
            meaning_idx = -1
        fields = flds.split("\x1f")
        word = clean(fields[word_idx]) if word_idx < len(fields) else ""
        meaning = clean(fields[meaning_idx]) if 0 <= meaning_idx < len(fields) else ""
        if not word:
            skipped += 1
            continue
        templates = {t["ord"]: t["name"] for t in model["tmpls"]}
        for template in model["tmpls"]:
            match = re.search(r"{{type:([^}]+)}}", template.get("qfmt", ""))
            if match:
                templates[template["ord"]] += " → " + match[1]
        directions = {cid: templates.get(card_meta.get(cid), "Карточка")
                      for stats in histories[nid].days.values() for cid in stats.directions}
        notes[nid] = dict(word=word, meaning=meaning, decks=note_decks.get(nid, set()),
                          directions=directions)
    days = sorted({today} | {d for h in histories.values() for d in h.days}, reverse=True)
    attempts = {}
    if config.get("_path"):
        from .history import retention_days, access, cutoff
        _, data = access(config["_path"], cutoff(rollover, retention_days(config)), read=True)
        for eid,cid,nid,rating,_ in events:
            key = (eid,cid,rating)
            if key in data:
                attempts.setdefault(nid, []).append((study_day(eid,rollover),cid,rating,data[key]))
    return Snapshot(histories, notes, days, today, rollover, models, decks, skipped, attempts, config)


def make_rows(snapshot, day, difficult, deck_id=0, first=None):
    decks = dict(snapshot.decks)
    scope = decks.get(deck_id, "")
    rows = []
    en = snapshot.config.get("language") == "en"
    reasons = ("Again/day", "Repeated Again", "Repeated Hard") if en else (
        "Снова за день", "Снова в разные дни", "Трудно в разные дни")
    for nid, history in snapshot.histories.items():
        note = snapshot.notes.get(nid)
        if not note or (difficult and not history.active):
            continue
        if deck_id and not any(d == deck_id or decks.get(d,"").startswith(scope+"::")
                               for d in note["decks"]):
            continue
        start = history.entered if difficult else first or day
        end = history.last_day if difficult else day
        days = sorted(d for d in history.days if start <= d <= end)
        if not days:
            continue
        names = note["directions"]
        totals = [sum(history.days[d].ratings[i] for d in days) for i in range(4)]
        parts = []
        for d in days:
            for cid, ratings in history.days[d].directions.items():
                counts = ", ".join(f"{i}={n}" for i,n in enumerate(ratings,1) if n)
                parts.append(f"{d} {names[cid]}: {counts}")
        score = 0
        why = []
        if difficult:
            for cid,p in history.problems.items():
                score += p["score"] / (1+p["clean"])
                why.append(names[cid]+" · "+", ".join(reasons[i] for i in p["reasons"])
                           + f" ({p['clean']}/{snapshot.config.get('recovery',2)})")
        attempts = [(d,names[cid],r,v) for d,cid,r,v in snapshot.attempts.get(nid,[]) if start <= d <= end]
        rows.append(dict(nid=nid,word=note["word"],meaning=note["meaning"],ratings=totals,
                         directions="; ".join(why or parts),detail="; ".join(why+parts),
                         score=score,attempts=attempts))
    return sorted(rows,key=lambda r:(-r["score"],-r["ratings"][0],r["word"].casefold(),r["nid"]))
