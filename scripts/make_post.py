#!/usr/bin/env python3
"""Reels caption (açıqlama) for a Zülmət episode, from the episode's "post" block.

usage: make_post.py <episode.json> <out.txt>

"post": {
  "cover_title": "Səni yoran|iş *deyil*",          # for make_cover.py: 3-5 words, | breaks the line, *word* in ember
  "hook": "...",                                     # the video's hook in one or two sentences
  "question": "...",                                 # one easy question people can answer in a word
  "share": "...",                                    # one line asking to send it to someone
  "sources": "Killingsworth və Gilbert, Science, 2010. ...",   # author, journal, year (match "sources" above)
  "hashtags": ["#zülmət", "#sirr", ...]              # about 5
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
open(out, "w").write(text + "\n"); print(text)
