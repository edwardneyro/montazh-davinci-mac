# Put inserts, music and sound effects from the media pool on the current timeline.
# Never overwrites: if the place is busy, nothing at all is added.
P = {
    "timeline": "Rough cut v1",   # safety check: must be the current timeline
    "items": [
        # track: V2 = video 2, A5 = audio 5; at = second on the timeline; in = second inside the clip
        # dur = seconds, None = to the end of the clip; db = volume; fade = [in, out] seconds
        # {"clip": "music.mp3", "track": "A5", "at": 0, "in": 0, "dur": 20, "db": -20, "fade": [0.2, 1.0]},
        # {"clip": "whoosh.wav", "track": "A3", "at": 2.4, "in": 0, "dur": None, "db": -8, "fade": None},
        # {"clip": "insert.mp4", "track": "V2", "at": 5, "in": 0, "dur": 1.5, "db": 0, "fade": None},
    ],
}

import time
import unicodedata

pool, tl = project.GetMediaPool(), project.GetCurrentTimeline()


def nfc(s):                                      # macOS may store letters like \u0439 as two characters
    return unicodedata.normalize("NFC", s)


if not tl or nfc(tl.GetName()) != nfc(P["timeline"]):
    raise SystemExit(f"current timeline is {tl.GetName() if tl else None!r}, expected {P['timeline']!r}")
fps, zero = float(tl.GetSettings()["timelineFrameRate"]), int(tl.GetStartFrame())


def walk(folder):
    yield from folder.GetClipList()
    for sub in folder.GetSubFolderList():
        yield from walk(sub)


def seconds(clip):
    rate = float(clip.GetClipProperty("FPS") or fps)
    h, m, s, f = (int(x) for x in clip.GetClipProperty("Duration").replace(";", ":").split(":"))
    return h * 3600 + m * 60 + s + f / round(rate)


clips, plan = list(walk(pool.GetRootFolder())), []
for it in P["items"]:
    found = [c for c in clips if nfc(c.GetName()) == nfc(it["clip"])]
    if len(found) != 1:
        raise SystemExit(f"clips named {it['clip']!r}: {len(found)}, expected 1")
    clip = found[0]
    still = clip.GetClipProperty("Type") == "Still"
    rate = float(clip.GetClipProperty("FPS") or fps)
    length = None if still else seconds(clip)
    dur = it.get("dur") or (2.0 if still else length - it.get("in", 0))
    if not still and it.get("in", 0) + dur > length + 0.5 / rate:
        raise SystemExit(f"{it['clip']!r} is only {length:.2f} s long")
    kind, index = {"V": "video", "A": "audio"}[it["track"][0].upper()], int(it["track"][1:])
    a = zero + round(it["at"] * fps)
    b = a + max(1, round(dur * fps))
    busy = tl.GetItemListInTrack(kind, index) if index <= tl.GetTrackCount(kind) else []
    if any(i.GetStart() < b and a < i.GetEnd() for i in busy) or any(
            (kind, index) == q[2:4] and q[4] < b and a < q[5] for q in plan):
        raise SystemExit(f"{it['track']} is busy at {it['at']} s, nothing was added")
    first = 0 if still else round(it.get("in", 0) * rate)
    plan.append((it, clip, kind, index, a, b, first, first + max(1, round((b - a) / fps * rate))))

done = []
for it, clip, kind, index, a, b, first, last in plan:
    while tl.GetTrackCount(kind) < index:
        if not (tl.AddTrack(kind, "stereo") if kind == "audio" else tl.AddTrack(kind)):
            raise SystemExit(f"could not add a {kind} track")
    got = pool.AppendToTimeline([{"mediaPoolItem": clip, "startFrame": first, "endFrame": last,
                                  "mediaType": 1 if kind == "video" else 2, "trackIndex": index, "recordFrame": a}])
    if not got or not got[0]:
        raise SystemExit(f"{it['clip']!r} was not added, already placed: {done}")
    item = got[0]
    if kind == "audio" and it.get("db"):
        item.SetProperties({"AudioVolume": float(it["db"])})
    if it.get("fade"):
        item.SetFades({"FadeIn": round(it["fade"][0] * fps), "FadeOut": round(it["fade"][1] * fps)})
    done.append([it["track"], round((item.GetStart() - zero) / fps, 2), round((item.GetEnd() - zero) / fps, 2),
                 it["clip"]])
result = {"placed": done}
