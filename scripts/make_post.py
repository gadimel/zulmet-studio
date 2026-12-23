#!/usr/bin/env python3
"""Reels caption (açıqlama) for a Zülmət episode, from the episode's "post" block.

usage: make_post.py <episode.json> <out.txt>

"post": {
  "covers": [...],                                  # for make_cover.py (see its help)
  "hook": "...",                                     # the video's hook in one or two sentences
  "question": "...",                                 # one easy question people can answer in a word
  "share": "...",                                    # one line asking to send it to someone
  "sources": "Killingsworth və Gilbert, Science, 2010. ...",   # author, journal, year (match "sources" above)
  "hashtags": ["#qaramürəkkəb", "#qaranlıq", ...]    # about 5, the page's tag first; never #sirr (page: Qaranlıqdan gələn səs, @qaramurekkeb.az)
}
No Gadimel or other brand anywhere. The caption is a proposal: Elcan posts it himself.
"""
import json, sys
ep, out = sys.argv[1:3]
p = json.load(open(ep))["post"]
parts = [p["hook"], p["question"], p["share"]]
if p.get("sources"): parts.append("Mənbələr: " + p["sources"])
parts.append(" ".join(p["hashtags"]))
text = "\n\n".join(parts)
if "gadimel" in text.lower(): raise SystemExit("caption mentions Gadimel: remove it")
if "#sirr" in text.lower(): raise SystemExit("no #sirr: Elcan dropped the word 'sirr' for viewers (Dec 23 2026)")
if "#zülmət" in text.lower() or "#zulmet" in text.lower(): raise SystemExit("use #qaramürəkkəb: the page is Qara Mürəkkəb, Zülmət is only the working name")
open(out, "w").write(text + "\n"); print(text)
