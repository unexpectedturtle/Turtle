"""
news.py - "cybersecurity news": three short headlines, read out loud.

The headlines come from the web, so they are only ever *spoken*. They are never given to the AI as
instructions and never run as commands.
"""

import re

import config
import online

TOPICS = {"cybersecurity": "cybersecurity", "tech": "technology"}


def clean(title: str) -> str:
    title = re.sub(r"[\x00-\x1f\x7f]", " ", str(title or ""))
    title = re.sub(r"(?<=\w)\ufffd(?=\w)", "'", title).replace("\ufffd", "")        # broken apostrophes and quotes
    title = re.sub(r"https?://\S+", "", title)
    title = re.sub(r"\s+[-|–—]\s+[^-|–—]{2,40}$", "", title)          # " - Reuters" at the end
    title = re.sub(r"\s+", " ", title).strip(" .…")
    return title[:140]


def fetch(topic: str):
    from ddgs import DDGS
    return list(DDGS().news(TOPICS.get(topic, topic), max_results=12, timelimit="w"))


def headlines(topic="cybersecurity", count=3, get=None) -> str:
    try:
        found = online.within(config.ONLINE_SECONDS, get or fetch, topic)
    except Exception:
        return "I couldn't get the news. Check the internet connection."
    seen, picked = set(), []
    for item in found or []:
        title = clean(item.get("title"))
        key = re.sub(r"\W+", "", title.lower())[:40]
        if len(title) >= 20 and key not in seen:
            seen.add(key)
            picked.append(title)
        if len(picked) == count:
            break
    if not picked:
        return "I found no news just now."
    ordinals = ("First", "Second", "Third", "Fourth", "Fifth")
    return f"{'Here are' if len(picked) > 1 else 'Here is'} {len(picked)} {topic if topic != 'tech' else 'tech'} headline" \
           f"{'s' * (len(picked) > 1)}. " + " ".join(f"{ordinals[i]}: {title}{'' if title[-1] in '?!' else '.'}" for i, title in enumerate(picked))
