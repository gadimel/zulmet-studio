#!/usr/bin/env python3
"""Fit an episode's scenes and word-by-word captions to the edited voice.
usage: fit_voice.py <episode.json> <timing.json> [words.json]
timing.json: [{line, dst:[t0,t1]}...] speech pieces in video time (line 1 = the entity, lines 2.. = scenes in order).
Line texts are taken from the episode's current captions. With words.json (scripts/align_words.py)
each caption word appears when that word is spoken; without it, words are spread by syllables. A scene longer than 7 s gets a second, closer shot."""
import json, sys, copy
ep_path, tm_path = sys.argv[1:3]
WORDS = {o["line"]: o["words"] for o in json.load(open(sys.argv[3]))} if len(sys.argv) > 3 else None
e = json.load(open(ep_path)); tm = json.load(open(tm_path))
V = set("aeıioöuüəAEIİOÖUÜƏ")
def syl(w):
    d = sum(ch.isdigit() for ch in w)
    return max(1, sum(c in V for c in w) + 2 * d)
# merge shots that were split before (same image, back to back)
base = []
for s in e["scenes"]:
    if base and s["image"] == base[-1]["image"] and s.get("second_shot"):
        base[-1]["caption"] += s["caption"]; base[-1]["t1"] = s["t1"]
    else:
        s = copy.deepcopy(s); s.pop("second_shot", None); base.append(s)
texts = [" ".join(w for w, _ in e["character"]["caption"])] + [" ".join(w for w, _ in s["caption"]) for s in base]
def times(ln):
    if WORDS:
        return [[w, round(st - 0.03, 2)] for w, st, _, _ in WORDS[ln]]
    segs = [t["dst"] for t in tm if t["line"] == ln]; ws = texts[ln - 1].split(); S = [syl(w) for w in ws]; tot = sum(S)
    speech = sum(b - a for a, b in segs); out = []; acc = 0
    for w, s_ in zip(ws, S):
        pos = acc / tot * speech; acc += s_
        for a, b in segs:
            if pos <= b - a + 1e-6:
                out.append([w, round(a + pos - 0.06, 2)]); break
            pos -= b - a
    return out
nl = len(texts); start = {ln: min(t["dst"][0] for t in tm if t["line"] == ln) for ln in range(1, nl + 1)}
end_last = max(t["dst"][1] for t in tm if t["line"] == nl)
e["character"]["caption"] = times(1)
alt = e.get("second_shot_camera", {})
scenes = []
for i, s in enumerate(base):
    ln = i + 2
    s["t0"] = round(start[ln] - 0.35, 2); s["t1"] = round(start[ln + 1] - 0.35, 2) if ln < nl else round(end_last + e.get("tail", 0.9), 2)   # "tail": seconds the last picture stays after the last word (the 1.5 s blur is part of it)
    s["caption"] = times(ln); d = s["t1"] - s["t0"]
    for o in s.get("objects", []):
        if o["kind"] in ("eyelids", "lid_warp"): o["times"] = [0.9, 2.6, round(d - 1.6, 2)] if d > 5 else [0.9, 2.4]
        if o["kind"] == "wall_shadow": o["grow_at"] = 0.5
        if o.get("at_word"):   # an object that acts on a word (lamp_off, ember_eyes): the word's index in the caption
            o["at"] = round(s["caption"][min(o["at_word"], len(s["caption"]) - 1)][1] - s["t0"], 2)
        for key in ("show", "hide"):   # an entity that appears or disappears on a word
            if o.get(key + "_word"): o[key] = round(s["caption"][min(o[key + "_word"], len(s["caption"]) - 1)][1] - s["t0"], 2)
    for m in s.get("movers", {}).values():
        if m["kind"] == "gesture": m["beats"] = [round(0.5 + 0.8 * k, 2) for k in range(int((d - 0.5) / 0.8))]
        if m.get("beat_word"):     # one single movement on a word (a hand pulls the lamp cord), not a repeated jab
            m["beats"] = [round(s["caption"][min(m["beat_word"], len(s["caption"]) - 1)][1] - s["t0"] - 0.1, 2)]
    name = s["image"].split("/")[-1]
    if d > 7 and name in alt:
        mid = (s["t0"] + s["t1"]) / 2
        cands = [t["dst"][0] - 0.2 for t in tm if t["line"] == ln and s["t0"] + 2.5 < t["dst"][0] < s["t1"] - 2.5]
        cut = round(min(cands, key=lambda c: abs(c - mid)), 2) if cands else round(mid, 2)
        a, b = copy.deepcopy(s), copy.deepcopy(s)
        a["t1"] = cut; b["t0"] = cut; b["second_shot"] = True; b["camera"] = alt[name]
        a["caption"] = [w for w in s["caption"] if w[1] < cut]; b["caption"] = [w for w in s["caption"] if w[1] >= cut]
        for o in b.get("objects", []):
            if o["kind"] == "wall_shadow": o["grow_at"] = -3
            if o["kind"] == "clock": o["t_offset"] = o.get("t_offset", 0) + (cut - s["t0"])
        scenes += [a, b]
    else:
        scenes.append(s)
e["scenes"] = scenes; e["end_at"] = scenes[-1]["t1"]; e["duration"] = round(e["end_at"] + 1.6, 2)
json.dump(e, open(ep_path, "w"), ensure_ascii=False, indent=1)
for s in scenes: print(s["image"].split("/")[-1], s["t0"], s["t1"], " ".join(w for w, _ in s["caption"]))
print("duration", e["duration"])
