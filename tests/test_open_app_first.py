"""tests/test_open_app_first.py - "open WhatsApp" opens the app you installed, and the website only when there is no app."""

import isolate
import apps
import media
import tools


def does(words, remote=False):
    got = tools.quick_reply(words, remote=remote)
    return got[1] if got else None


for words in ("Open WhatsApp", "open whatsapp", "Start WhatsApp", "Launch WhatsApp", "Open the WhatsApp app", "Hey Turtle, open WhatsApp please", "Can you open WhatsApp?",
              "Turn on WhatsApp"):
    assert does(words) == [{"type": "open_app", "name": "whatsapp"}], (words, does(words))
for words in ("Open WhatsApp Web", "Open web WhatsApp", "Open WhatsApp in the browser", "Open the WhatsApp website", "Open WhatsApp in Chrome"):
    assert does(words) == [{"type": "open_website", "url": media.SITES["whatsapp web"]}], (words, does(words))

# a site whose name only starts like an app stays a site: "google" is not Google Chrome
for words, site in (("open google", "google"), ("open youtube", "youtube"), ("open gmail", "gmail"), ("open x", "x")):
    assert does(words) == [{"type": "open_website", "url": media.SITES[site]}], (words, does(words))

# the app of a well-known site, when you have it
apps._cache["apps"] = {**apps._cache["apps"], "claude": "Fake.Claude!App", "chatgpt classic": "Fake.Chat!App", "xbox": "Fake.Xbox!App"}
assert does("open claude") == [{"type": "open_app", "name": "claude"}] and does("open chatgpt") == [{"type": "open_app", "name": "chatgpt"}]
assert does("open x") == [{"type": "open_website", "url": media.SITES["x"]}]
isolate.opened.clear()
tools.run_actions(does("open whatsapp"), None)
assert [target for how, target in isolate.opened if how == "startfile" and "shell:AppsFolder" in target] and not [o for o in isolate.opened if o[0] == "browser"], isolate.opened

# the Telegram app and the Telegram bot are two things
assert does("open telegram") == [{"type": "open_app", "name": "telegram"}]
assert does("open the telegram bot") == does("start telegram") == [{"type": "telegram", "do": "start"}]

# without the app, the website as before
apps._cache["apps"] = {name: app for name, app in apps._cache["apps"].items() if name not in ("whatsapp", "telegram desktop")}
assert does("open whatsapp") == [{"type": "open_website", "url": media.SITES["whatsapp"]}]
assert does("open telegram") == [{"type": "telegram", "do": "start"}]
print("test_open_app_first ok")
