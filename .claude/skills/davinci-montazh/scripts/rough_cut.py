# Rough cut by voice. Uses the built-in transcription of DaVinci Resolve Studio.
# mode "list": transcribe the clip and print numbered words.
# mode "cut":  build a NEW timeline without pauses and dropped words. Nothing existing is changed.
P = {
    "mode": "list",
    "clip": "interview.mp4",      # clip name in the media pool
    "timeline": "Rough cut v1",   # new timeline name (must be free)
    "drop": [],                   # word numbers to remove, ranges allowed: [3, [12, 15]]
    "from_word": 0, "to_word": None,
    "gap": 0.35,                  # a pause longer than this is cut, seconds
    "before": 0.08, "after": 0.12,
    "punch": 1.12,                # every second piece is larger, hides jump cuts; 1 = off
    "eyes_y": 0.38,               # eye level in the frame, 0 = top, 1 = bottom
}

import time
import unicodedata

pool = project.GetMediaPool()


def nfc(s):                                      # macOS may store letters like \u0439 as two characters
    return unicodedata.normalize("NFC", s)


def walk(folder):
    yield from folder.GetClipList()
    for sub in folder.GetSubFolderList():
        yield from walk(sub)


found = [c for c in walk(pool.GetRootFolder()) if nfc(c.GetName()) == nfc(P["clip"])]
if len(found) != 1:
    raise SystemExit(f"clips named {P['clip']!r}: {len(found)}, expected 1")
clip = found[0]
fps = float(clip.GetClipProperty("FPS"))
base = round(fps)


def frames(tc):
    h, m, s, f = (int(x) for x in tc.replace(";", ":").split(":"))
    return (h * 3600 + m * 60 + s) * base + f


def words_of(item):
    data = item.GetTranscription() or {}
    zero = frames(item.GetClipProperty("Start TC") or "00:00:00:00")
    out = []
    for seg in data.get("segments") or []:
        for w in seg["words"]:
            text = w["text"].strip()
            if text and text != "(...)":
                out.append((text, frames(w["start"]) - zero, frames(w["end"]) - zero))
    return out


words = words_of(clip)
if not words:
    clip.TranscribeAudio()                     # returns at once, the work goes on in the background
    until = time.time() + 45
    while not words and time.time() < until:
        time.sleep(1)
        words = words_of(clip)

if not words:
    result = {"status": "transcribing, run again", "progress": project.GetTranscribeAudioStatus()}
elif P["mode"] == "list":
    result = {"words": len(words), "text": " ".join(f"[{i}]{w[0]}" for i, w in enumerate(words)),
              "pauses": [[i, round((words[i + 1][1] - words[i][2]) / fps, 2)] for i in range(len(words) - 1)
                         if words[i + 1][1] - words[i][2] > P["gap"] * fps]}
else:
    drop = set()
    for d in P["drop"]:
        drop.update(range(d[0], d[1] + 1) if isinstance(d, (list, tuple)) else [d])
    last = len(words) - 1 if P["to_word"] is None else P["to_word"]
    groups = []
    for i in range(P["from_word"], last + 1):
        if i in drop:
            continue
        if groups and groups[-1][-1] == i - 1 and words[i][1] - words[i - 1][2] <= P["gap"] * fps:
            groups[-1].append(i)
        else:
            groups.append([i])

    names = {nfc(project.GetTimelineByIndex(i + 1).GetName()) for i in range(project.GetTimelineCount())}
    if nfc(P["timeline"]) in names:
        raise SystemExit("timeline name is taken, choose the next version")
    tl = pool.CreateEmptyTimeline(P["timeline"])
    if not tl:
        raise SystemExit("could not create the timeline")
    project.SetCurrentTimeline(tl)
    st = tl.GetSettings()
    height = int(st["timelineResolutionHeight"])
    tl_fps = float(st["timelineFrameRate"])
    total = int(clip.GetClipProperty("Frames"))
    pos, end, pieces = tl.GetStartFrame(), 0, []
    for n, g in enumerate(groups):
        a = words[g[0]][1] - P["before"] * fps
        b = words[g[-1]][2] + P["after"] * fps
        if g[0] > 0:
            a = max(a, words[g[0] - 1][2])     # do not catch the tail of the neighbour word
        if g[-1] + 1 < len(words):
            b = min(b, words[g[-1] + 1][1])
        a, b = max(end, round(a), 0), min(round(b), total)
        if b <= a:
            continue
        end = b
        # endFrame is exclusive: [a, b)
        items = pool.AppendToTimeline([{"mediaPoolItem": clip, "startFrame": a, "endFrame": b, "recordFrame": pos}])
        if not items:
            raise SystemExit(f"piece {n} was not added")
        video = [i for i in items if i.GetTrackTypeAndIndex()[0] == "video"]
        if video and n % 2 and P["punch"] > 1:
            z = P["punch"]                     # zoom around the eyes, their level stays
            video[0].SetProperties({"ZoomX": z, "ZoomY": z, "Tilt": -(z - 1) * (0.5 - P["eyes_y"]) * height})
        start, pos = pos, int(max(i.GetEnd() for i in items))
        pieces.append([round((start - tl.GetStartFrame()) / tl_fps, 2), round((pos - start) / tl_fps, 2),
                       " ".join(words[i][0] for i in g)])
    result = {"timeline": tl.GetName(), "seconds": round((pos - tl.GetStartFrame()) / tl_fps, 2), "pieces": pieces}
