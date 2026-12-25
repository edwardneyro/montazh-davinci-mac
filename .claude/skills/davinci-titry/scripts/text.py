# Subtitles and big titles as editable Text+ clips on the current timeline.
# mode "subs":  words come from the transcription of the clips on the voice track.
# mode "title": every line is a separate Text+ clip on its own track, appears by opacity only.
# mode "plan":  the same as "subs", but only prints what would be placed.
# If status is "run again", run the same script again: it continues and skips what is ready.
P = {
    "mode": "plan",
    "timeline": "Rough cut v1",   # safety check: must be the current timeline
    # subs
    "voice": ["audio", 1],        # track with the voice
    "track": 4,                   # video track for subtitles
    "yellow": [],                 # key words, each one becomes a separate yellow subtitle
    "fix": {},                    # wrong word -> right word
    "hide": [],                   # [[0, 2.4]] seconds without subtitles, while a big title is on screen
    "max_words": 3, "max_chars": 16,
    # title
    "title_track": 5,
    "lines": [],                  # [["LINE ONE", 0.0, "white"], ["LINE TWO", 0.5, "yellow"]] text, second, color
    "until": 2.4,                 # when the title goes away, seconds
    "y": 0.42,                    # height of the block center, 0 = bottom, 1 = top
}

import time
import unicodedata

T0 = time.time()


def nfc(s):                                      # macOS may store letters like \u0439 as two characters
    return unicodedata.normalize("NFC", s)


COLORS = {"white": (1.0, 1.0, 1.0), "yellow": (1.0, 0.85, 0.0)}
SUBS = {"font": "Montserrat", "style": "ExtraBold", "size": 0.105, "em": 0.42}
TITLE = {"font": "Dela Gothic One", "style": "Regular", "size": 0.16, "em": 0.52}
MAX_W = 820 / 1080                             # widest text, share of the frame width

tl = project.GetCurrentTimeline()
if not tl or nfc(tl.GetName()) != nfc(P["timeline"]):
    raise SystemExit(f"current timeline is {tl.GetName() if tl else None!r}, expected {P['timeline']!r}")
fps = float(tl.GetSettings()["timelineFrameRate"])
base = round(fps)
zero = int(tl.GetStartFrame())


def frames(tc, rate):
    h, m, s, f = (int(x) for x in tc.replace(";", ":").split(":"))
    return (h * 3600 + m * 60 + s) * rate + f


def timecode(f):
    return f"{f // (base * 3600):02}:{f // (base * 60) % 60:02}:{f // base % 60:02}:{f % base:02}"


def norm(s):
    return nfc(s).lower().strip(" .,!?:;\u00ab\u00bb\"()-\u2013\u2014\u2026").replace("\u0451", "\u0435")


def fit(text, look, size_limit, reserve):
    # approximate width: letters * em * size
    wide = sum(c in "\u0416\u0428\u0429\u041c\u042b\u042e\u0424\u0436\u0448\u0449\u043c\u044b\u044e\u0444WMwm" for c in text)
    width = max(1, len(text) + 0.35 * wide) * look["em"] * size_limit * reserve
    return size_limit * min(1.0, MAX_W / width)


def spoken_words():
    out, fix = [], {nfc(k): v for k, v in P["fix"].items()}
    for n, item in enumerate(tl.GetItemListInTrack(*P["voice"])):
        clip = item.GetMediaPoolItem()
        data = clip.GetTranscription() if clip else None
        if not data:
            continue
        rate = float(clip.GetClipProperty("FPS") or fps)
        first = frames(clip.GetClipProperty("Start TC") or "00:00:00:00", round(rate))
        src = item.GetSourceStartTime()                 # seconds inside the clip
        speed = (item.GetSpeed() or {}).get("Percentage", 100.0) / 100 or 1.0
        for seg in data.get("segments") or []:
            for w in seg["words"]:
                text = w["text"].strip()
                if not text or text == "(...)":
                    continue
                a, b = ((frames(w[k], round(rate)) - first) / rate for k in ("start", "end"))
                a, b = (item.GetStart() + (x - src) / speed * fps for x in (a, b))
                if item.GetStart() <= (a + b) / 2 < item.GetEnd():
                    text = fix.get(nfc(text), text)
                    out.append([text, max(a, item.GetStart()), min(b, item.GetEnd()), n])
    return out


def group(words):
    yellow, out = {norm(y) for y in P["yellow"]}, []
    for text, a, b, n in words:
        key, g = norm(text) in yellow, out[-1] if out else None
        if (g and not key and not g["key"] and g["n"] == n and len(g["w"]) < P["max_words"]
                and a - g["b"] < 0.4 * fps and g["w"][-1][-1] not in ".,!?:;\u2026"
                and len(" ".join(g["w"] + [text])) <= P["max_chars"]):
            g["w"].append(text)
            g["b"] = b
        else:
            out.append({"w": [text], "a": a, "b": b, "n": n, "key": key})
    for i, g in enumerate(out):                         # hold until the next one if the pause is short
        nxt = out[i + 1]["a"] if i + 1 < len(out) else g["b"] + 0.2 * fps
        g["b"] = nxt if nxt - g["b"] < 0.4 * fps else g["b"] + 0.2 * fps
        g["a"], g["b"] = round(g["a"]), round(g["b"])
    hide = [(zero + s * fps, zero + e * fps) for s, e in P["hide"]]
    return [g for g in out if g["b"] > g["a"] and not any(s < g["b"] and g["a"] < e for s, e in hide)]


def put_text(text, track, a, b, look, size, x, y, color, pop):
    """Insert Text+ behind the end of the timeline, then move it to its place: nothing is rippled."""
    if any(i.GetStart() < b and a < i.GetEnd() for i in tl.GetItemListInTrack("video", track)):
        raise SystemExit(f"V{track} is busy at {(a - zero) / fps:.2f} s")
    tl.SetCurrentTimecode(timecode(int(tl.GetEndFrame()) + 2 * base))
    item = None
    for _ in range(3):
        item = tl.InsertFusionTitleIntoTimeline("Text+")
        if item:
            break
        time.sleep(0.5)
    if not item:
        raise SystemExit("Text+ was not inserted")
    if b - a > item.GetDuration():                      # a title cannot be stretched beyond its default length
        limit = item.GetDuration() / fps
        tl.DeleteClips([item])
        raise SystemExit(f"{text!r}: longer than {limit:.1f} s, split it into two")
    comp = item.GetFusionCompByIndex(1)
    tool = comp.FindToolByID("TextPlus")
    r, g_, b_ = COLORS[color]
    values = {"StyledText": text, "Font": look["font"], "Style": look["style"], "Size": size,
              "Center": {1: x, 2: y}, "Red1": r, "Green1": g_, "Blue1": b_,
              "Enabled2": 0, "Enabled4": 0,             # no outline, no black plates
              "Enabled3": 1, "ElementShape3": 0, "Red3": 0, "Green3": 0, "Blue3": 0,
              "Alpha3": 0.55, "Softness3": 1, "SoftnessX3": 6, "SoftnessY3": 6, "Offset3": {1: 0.004, 2: -0.006}}
    for k, v in values.items():
        tool.SetInput(k, v)
    if pop:
        tool.AddModifier("Size", "BezierSpline")
        for frame, share in ((0, 0.70), (3, 1.08), (6, 1.0)):
            tool.SetInput("Size", size * share, frame)
    ok = item.SetRightOffset(item.GetRightOffset() + item.GetDuration() - (b - a))
    ok = item.SetPosition({"trackIndex": track, "startFrame": a}) and ok
    if not ok or (item.GetStart(), item.GetEnd()) != (a, b):
        raise SystemExit(f"{text!r}: placed at {item.GetStart()}-{item.GetEnd()}, expected {a}-{b}")
    item.SetClipColor("Yellow" if color == "yellow" else "Beige")
    return item


def need_track(n):
    while tl.GetTrackCount("video") < n:
        tl.AddTrack("video")


playhead, marks = tl.GetCurrentTimecode(), tl.GetMarkInOut()
done, status = [], "done"
try:
    if P["mode"] != "plan":
        tl.ClearMarkInOut()                             # with In/Out set, a title goes to In and ripples the edit
    if P["mode"] == "title":
        need_track(P["title_track"] + len(P["lines"]) - 1)
        size = min(fit(t, TITLE, TITLE["size"], 1.0) for t, _, _ in P["lines"])
        step = size * 1080 / 1920 * 1.12
        for i, (text, at, color) in enumerate(P["lines"]):
            y = P["y"] + step * ((len(P["lines"]) - 1) / 2 - i)
            it = put_text(text, P["title_track"] + i, zero + round(at * fps), zero + round(P["until"] * fps),
                          TITLE, size, 0.5, y, color, False)
            it.SetFades({"FadeIn": 4, "FadeOut": 3})
            done.append([f"V{P['title_track'] + i}", at, P["until"], text])
    else:
        plan = group(spoken_words())
        if P["mode"] == "plan":
            done = [[round((g["a"] - zero) / fps, 2), round((g["b"] - zero) / fps, 2), " ".join(g["w"]),
                     "yellow" if g["key"] else ""] for g in plan]
        else:
            need_track(P["track"])
            ready = {int(i.GetStart()) for i in tl.GetItemListInTrack("video", P["track"])}
            for g in plan:
                if g["a"] in ready:
                    continue
                if time.time() - T0 > 40:
                    status = "run again"
                    break
                text = " ".join(g["w"]).strip(" .,:;\u2026")
                put_text(text, P["track"], g["a"], g["b"], SUBS, fit(text, SUBS, SUBS["size"], 1.08), 0.5, 0.30,
                         "yellow" if g["key"] else "white", True)
                done.append(text)
finally:
    tl.SetCurrentTimecode(playhead)
    if tl.GetMarkInOut() != marks:                      # keep the user's In/Out
        tl.ClearMarkInOut()
        for kind, m in (marks or {}).items():
            if m and "in" in m and "out" in m:
                tl.SetMarkInOut(m["in"], m["out"], kind)
result = {"status": status, "seconds": round(time.time() - T0, 1), "count": len(done), "items": done}
