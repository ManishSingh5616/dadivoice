# -*- coding: utf-8 -*-
"""Turn an Amazon Transcribe result into a step card + list of fuzzy cues.

Pure Python, no AWS calls, so it can be unit-tested and run locally.
The idea: a microphone cannot hear a gesture, but the *words* around a gesture
("itna", "thoda sa", "jab tak ... na ho jaye") tell us exactly which moment of
the video to look at. We flag those words, pick a timestamp, and ask a person
to pin the cue down.
"""
import re

from lexicon import (
    ACTIONS, B1, B2, CUES, DURATION, END_TOK, ENDPOINT_OPTIONS, GESTURE, HALF_HOUR, INGREDIENTS, KIND_OPTIONS,
    NUMWORDS, QTY, QTY_OPTIONS, SAFETY_RULES, SIZED_SPOON, START1, START2, TIME_OPTIONS, TRIGGERS, UNIT_KIND,
    VAGUE_QTY, VAGUE_TIME, clean, lookup,
)

GAP = 1.0          # seconds of silence that ends a sentence
MAX_WORDS = 28     # longer stretches get split at the biggest pause
LOW_CONF = 0.6     # Transcribe confidence below this on a key word => ask to confirm
MAX_FLAGS = 14
PRIORITY = {"visual_endpoint": 0, "vague_time": 1, "vague_quantity": 2, "unit_ambiguous": 3, "gesture": 4,
            "low_confidence": 5}


# ------------------------------------------------------------------ parsing
def parse_items(tj):
    items = (tj.get("results") or {}).get("items") or []
    words = []
    for it in items:
        alt = (it.get("alternatives") or [{}])[0]
        content = alt.get("content", "")
        if it.get("type") == "punctuation":
            if words and content in {".", "?", "!", "।"}:
                words[-1]["brk"] = True
            continue
        try:
            st, en = float(it["start_time"]), float(it["end_time"])
        except (KeyError, TypeError, ValueError):
            continue
        text = clean(content)
        if not text:
            continue
        try:
            conf = float(alt.get("confidence", 1))
        except (TypeError, ValueError):
            conf = 1.0
        words.append({"text": text, "start": st, "end": en, "conf": conf, "brk": False})
    return words


def utterances(words):
    out, cur = [], []
    for w in words:
        if cur and (w["start"] - cur[-1]["end"] >= GAP or cur[-1]["brk"]):
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return out


def split_cues(utt):
    parts, cur = [], []
    for i, w in enumerate(utt):
        t = w["text"].lower()
        nxt = utt[i + 1]["text"].lower() if i + 1 < len(utt) else ""
        if (t in START1 or f"{t} {nxt}" in START2) and len(cur) >= 3:
            parts.append(cur)
            cur = []
        cur.append(w)
    if cur:
        parts.append(cur)
    return parts


def split_long(utt):
    if len(utt) <= MAX_WORDS:
        return [utt]
    best = max(range(8, len(utt) - 8), key=lambda i: utt[i]["start"] - utt[i - 1]["end"])
    return split_long(utt[:best]) + split_long(utt[best:])


def has_action(utt):
    return any(lookup(ACTIONS, w["text"]) for w in utt)


def merge_short(utts):
    out = []
    for u in utts:
        if len(u) < 4 and not has_action(u) and out:
            out[-1].extend(u)
        else:
            out.append(list(u))
    return out


def build_text(ws):
    parts, offs, pos = [], [], 0
    for w in ws:
        if parts:
            pos += 1
        offs.append((pos, pos + len(w["text"])))
        parts.append(w["text"])
        pos += len(w["text"])
    return " ".join(parts), offs


def span_times(offs, ws, a, b):
    idx = [i for i, (s, e) in enumerate(offs) if s < b and e > a]
    if not idx:
        return ws[0]["start"], ws[-1]["end"]
    return ws[idx[0]]["start"], ws[idx[-1]]["end"]


# ------------------------------------------------------------------ detection
def find_ingredients(text):
    found = []
    for m in re.finditer(r"\S+", text):
        hit = lookup(INGREDIENTS, m.group(0))
        if hit:
            found.append({"pos": m.start(), "eng": hit[0], "cls": hit[1]})
    return found


def find_actions(text):
    acts = []
    for m in re.finditer(r"\S+", text):
        hit = lookup(ACTIONS, m.group(0))
        if hit and hit[0] not in acts:
            acts.append(hit[0])
    return acts


def find_duration(text):
    if HALF_HOUR.search(text):
        return 30
    m = DURATION.search(text)
    if not m:
        return None
    tok = m.group(1).lower()
    return int(tok) if tok.isdigit() else NUMWORDS.get(tok)


def nearest(ings, pos):
    if not ings:
        return None
    return min(ings, key=lambda i: abs(i["pos"] - pos))


def endpoint_span(text):
    toks = [(m.start(), m.end(), m.group(0)) for m in re.finditer(r"\S+", text)]
    low = [t[2].lower() for t in toks]
    for i in range(len(toks)):
        for trig, n in TRIGGERS:
            if " ".join(low[i:i + n]) == trig:
                first = i + n
                if first >= len(toks):
                    return None
                j = min(len(toks) - 1, first + 9)
                for k in range(first, min(len(toks), first + 10)):
                    if low[k].strip(".,।") in END_TOK:
                        j = k
                        while j + 1 < len(toks) and low[j + 1].strip(".,।") in END_TOK:
                            j += 1
                        break
                return toks[i][0], toks[j][1]
    return None


def detect_spans(text, ws, offs, ings, acts):
    spans = []
    ep = endpoint_span(text)
    if ep:
        spans.append({"type": "visual_endpoint", "a": ep[0], "b": ep[1]})
    for m in VAGUE_TIME.finditer(text):
        spans.append({"type": "vague_time", "a": m.start(), "b": m.end()})
    context = bool(ings) or "Add" in acts
    if context:
        for kind, rx in VAGUE_QTY:
            for m in rx.finditer(text):
                spans.append({"type": "vague_quantity", "a": m.start(), "b": m.end(), "kind": kind})
    if not SIZED_SPOON.search(text):
        for m in QTY.finditer(text):
            unit = m.group(0).split()[-1].lower()
            unit = re.sub(r"^[\d./]+", "", unit) or unit
            kind = next((v for k, v in UNIT_KIND.items() if m.group(0).lower().endswith(k)), None)
            if kind:
                spans.append({"type": "unit_ambiguous", "a": m.start(), "b": m.end(), "kind": kind})
    for m in GESTURE.finditer(text):
        spans.append({"type": "gesture", "a": m.start(), "b": m.end()})
    for i, w in enumerate(ws):
        if w["conf"] < LOW_CONF and (lookup(INGREDIENTS, w["text"]) or QTY.search(w["text"]) or w["text"].lower() in NUMWORDS):
            spans.append({"type": "low_confidence", "a": offs[i][0], "b": offs[i][1]})
    return spans


def resolve(spans):
    """Keep non-overlapping spans, highest priority first."""
    kept = []
    for s in sorted(spans, key=lambda s: (PRIORITY[s["type"]], s["a"])):
        if all(s["b"] <= k["a"] or s["a"] >= k["b"] for k in kept):
            kept.append(s)
    kinds = {k["type"] for k in kept}
    if "visual_endpoint" in kinds:
        kept = [k for k in kept if k["type"] != "vague_time"]
    amounts = [k for k in kept if k["type"] in ("vague_quantity", "unit_ambiguous")]
    out = []
    for k in kept:
        if k["type"] == "gesture":
            near = [a for a in amounts if 0 <= k["a"] - a["b"] <= 40]
            if near:                       # "thoda sa ghee, itna": one question, not two
                near[0]["with_gesture"] = True
                continue
        out.append(k)
    return sorted(out, key=lambda s: s["a"])


# ------------------------------------------------------------------ flags
def make_flag(span, text, ws, offs, ings, step_n):
    typ, a, b = span["type"], span["a"], span["b"]
    phrase = text[a:b]
    s, e = span_times(offs, ws, a, b)
    ing = nearest(ings, a)
    ing_name = ing["eng"] if ing else None
    cls = ing["cls"] if ing else "other"
    what = f" of {ing_name}" if ing_name else ""
    hint = None
    needs_frame = True
    if typ == "vague_quantity":
        kind = span.get("kind")
        options = KIND_OPTIONS.get(kind) or QTY_OPTIONS.get(cls, QTY_OPTIONS["other"])
        q = f"\u201c{phrase}\u201d is not a measurement. Look at the frame: how much{what} went in?"
        if span.get("with_gesture"):
            q = f"She said \u201c{phrase}\u201d and showed it with her hand. Look at the frame: how much{what} is that?"
        hint = "Approximate. Pick what matches the frame, or ask the cook."
        frame_at = (s + e) / 2
    elif typ == "unit_ambiguous":
        options = KIND_OPTIONS[span["kind"]]
        q = f"\u201c{phrase}\u201d depends on the size. Which one did she use{what}?"
        hint = "Sizes are approximate. Compare with the frame, or ask the cook."
        frame_at = (s + e) / 2
    elif typ == "gesture":
        options = QTY_OPTIONS.get(cls, QTY_OPTIONS["other"])
        q = f"She said \u201c{phrase}\u201d while showing something. Look at the frame: how much{what} is it?"
        hint = "Approximate. Pick what matches the frame, or ask the cook."
        frame_at = (s + e) / 2
    elif typ == "vague_time":
        options = TIME_OPTIONS
        q = f"\u201c{phrase}\u201d is not a time. How long should a first-timer wait?"
        frame_at = e + 0.3
    elif typ == "visual_endpoint":
        options = ENDPOINT_OPTIONS
        q = f"She stops when it looks right (\u201c{phrase}\u201d). What should a first-timer look for?"
        hint = "The frame shows the moment just after she says it. Describe what you see."
        frame_at = ws[-1]["end"] + 1.0
    else:  # low_confidence
        options = ["Yes, that is right"]
        q = f"We were not sure we heard \u201c{phrase}\u201d correctly. Is that right? If not, type the correct word."
        frame_at, needs_frame = None, False
    return {
        "stepN": step_n, "type": typ, "phrase": phrase, "startSec": round(s, 2), "endSec": round(e, 2),
        "frameAt": None if frame_at is None else round(frame_at, 2), "needsFrame": needs_frame,
        "question": q, "options": list(options), "hint": hint, "ingredient": ing_name, "_a": a,
    }


# ------------------------------------------------------------------ main
def analyze(tj, language=None):
    words = parse_items(tj)
    res = (tj.get("results") or {})
    transcript = ((res.get("transcripts") or [{}])[0] or {}).get("transcript") or " ".join(w["text"] for w in words)
    utts = [u for utt in utterances(words) for part in split_cues(utt) for u in split_long(part)]
    utts = merge_short(utts)

    steps, cands = [], []
    for utt in utts:
        text, offs = build_text(utt)
        ings = find_ingredients(text)
        acts = find_actions(text)
        qtys = [m.group(0) for m in QTY.finditer(text)]
        spans = resolve(detect_spans(text, utt, offs, ings, acts))
        if not acts and not ings and not qtys and not spans and len(utt) < 6:
            continue                                   # chatter ("arre beta, dhyan rakhna")
        n = len(steps) + 1
        names = []
        for i in ings:
            if i["eng"] not in names:
                names.append(i["eng"])
        head = " & ".join(acts[:2]) if acts else "Note"
        steps.append({
            "n": n, "startSec": round(utt[0]["start"], 2), "endSec": round(utt[-1]["end"], 2), "text": text,
            "title": head + (": " + ", ".join(names) if names else ""), "actions": acts, "ingredients": names,
            "quantities": qtys, "durationMin": find_duration(text),
            "cues": [eng for eng, rx in CUES if rx.search(text)],
            "instruction": text, "flagIds": [],
        })
        cands.extend(make_flag(s, text, utt, offs, ings, n) for s in spans)

    cands.sort(key=lambda f: (PRIORITY[f["type"]], f["stepN"], f["_a"]))
    flags = sorted(cands[:MAX_FLAGS], key=lambda f: (f["stepN"], f["_a"]))
    for i, f in enumerate(flags, 1):
        f["id"] = f"f{i}"
        f.pop("_a")
        steps[f["stepN"] - 1]["flagIds"].append(f["id"])

    blob = " ".join(s["text"] for s in steps).lower()
    safety = []
    for a, b, note in SAFETY_RULES:
        if re.search(a, blob) and (b is None or re.search(b, blob)):
            safety.append(note)

    by_type = {}
    for f in flags:
        by_type[f["type"]] = by_type.get(f["type"], 0) + 1
    return {
        "language": res.get("language_code") or language, "transcript": transcript, "steps": steps, "flags": flags,
        "safety": safety, "stats": {"words": len(words), "steps": len(steps), "flags": len(flags), "byType": by_type},
    }
