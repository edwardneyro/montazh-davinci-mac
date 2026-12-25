# Build a NEW timeline cut to music. Cuts stand on the given hits, speed ramps are made of
# short constant-speed pieces, because the retime curve is not available in the API.
P = {
    "timeline": "Beat cut v1",    # new timeline name (must be free)
    "music": None,                # {"clip": "track.mp3", "in": 0.0, "db": -6}
    "shots": [
        # until = second of the timeline where the shot ends: take it from the kick hits of beats.py
        # in = second inside the clip; speed = base speed in percent; ramp_in / ramp_out = speed ramp at the cut
        # {"clip": "a.mp4", "in": 2.0, "until": 1.84, "speed": 100, "ramp_in": False, "ramp_out": True},
    ],
    "out": [[4, 150], [3, 400], [3, 700]],   # before the hit: [frames, speed %]
    "into": [[3, 400], [4, 150]],            # after the hit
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


clips = list(walk(pool.GetRootFolder()))


def find(name):
    found = [c for c in clips if nfc(c.GetName()) == nfc(name)]
    if len(found) != 1:
        raise SystemExit(f"clips named {name!r}: {len(found)}, expected 1")
    return found[0]


if nfc(P["timeline"]) in {nfc(project.GetTimelineByIndex(i + 1).GetName()) for i in range(project.GetTimelineCount())}:
    raise SystemExit("timeline name is taken, choose the next version")
fps = float(project.GetSettings()["timelineFrameRate"])

# everything is checked before the timeline is created
plan, start = [], 0
for n, s in enumerate(P["shots"]):
    clip, end = find(s["clip"]), round(s["until"] * fps)
    rate, total = float(clip.GetClipProperty("FPS")), int(clip.GetClipProperty("Frames"))
    head = P["into"] if s.get("ramp_in") else []
    tail = P["out"] if s.get("ramp_out") else []
    hold = end - start - sum(f for f, _ in head + tail)
    if hold < 1:
        raise SystemExit(f"shot {n}: {end - start} frames are too few for the ramp")
    src, pos = s["in"] * rate, start
    for length, speed in head + [[hold, s.get("speed", 100)]] + tail:
        plan.append((n, clip, pos, length, src, speed, rate))
        src += length / fps * rate * speed / 100
        pos += length
    if src > total:
        raise SystemExit(f"shot {n}: needs source up to {src / rate:.2f} s, the clip has {total / rate:.2f} s")
    start = end
music = find(P["music"]["clip"]) if P["music"] else None

tl = pool.CreateEmptyTimeline(P["timeline"])
if not tl:
    raise SystemExit("could not create the timeline")
project.SetCurrentTimeline(tl)
zero, wrong = int(tl.GetStartFrame()), []
for n, clip, pos, length, src, speed, rate in plan:
    a = round(src)
    need = max(1, round(length / fps * rate))
    got = pool.AppendToTimeline([{"mediaPoolItem": clip, "startFrame": a, "endFrame": a + need, "mediaType": 1,
                                  "trackIndex": 1, "recordFrame": zero + pos}])
    if not got or not got[0]:
        raise SystemExit(f"shot {n}: a piece was not added")
    item = got[0]
    if item.GetDuration() != length:                    # rounding when clip fps differs from the timeline
        item.SetRightOffset(item.GetRightOffset() + item.GetDuration() - length)
    if speed != 100 and not item.SetSpeed({"Percentage": float(speed)}):   # the length on the timeline stays
        wrong.append(f"shot {n}: speed {speed} was not set")
    if (item.GetStart() - zero, item.GetEnd() - zero) != (pos, pos + length):
        wrong.append(f"shot {n}: {item.GetStart() - zero}-{item.GetEnd() - zero}, expected {pos}-{pos + length}")
if music:
    rate, a = float(music.GetClipProperty("FPS") or fps), P["music"].get("in", 0)
    got = pool.AppendToTimeline([{"mediaPoolItem": music, "startFrame": round(a * rate),
                                  "endFrame": round((a + start / fps) * rate), "mediaType": 2, "trackIndex": 1,
                                  "recordFrame": zero}])
    if got and got[0]:
        got[0].SetProperties({"AudioVolume": float(P["music"].get("db", 0))})
    else:
        wrong.append("music was not added")
result = {"timeline": tl.GetName(), "seconds": round(start / fps, 2), "pieces": len(plan), "problems": wrong,
          "cuts": [round(s["until"], 2) for s in P["shots"]]}
