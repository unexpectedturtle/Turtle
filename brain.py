"""
brain.py - Turtle's thinking.

Turtle asks two "brains", in this order:
  1. Claude, through Claude Code in headless mode (`claude -p`), using YOUR Claude
     subscription. Smart, needs internet. Costs nothing extra.
  2. Ollama, a small AI model running on your own laptop. Used automatically when
     there's no internet or Claude doesn't answer.

Both are asked to reply with a small JSON object like:
    {"say": "Opening Notion.", "actions": [{"type": "open_app", "name": "notion"}]}
"say" is spoken out loud; "actions" are things for tools.py to do.

If the brain asks for a web search, Turtle searches DuckDuckGo and asks again with
the results, so it can answer questions about today's news, weather, and so on.

Test it on its own (type instead of talk):   python brain.py
"""

import json
import logging
import re
import socket
import subprocess
import time

import requests

import config
import tools

log = logging.getLogger("turtle.brain")

SYSTEM_PROMPT = """You are Turtle, a friendly, witty voice assistant on the user's Windows laptop, like Jarvis.
Everything you "say" is read aloud by a text-to-speech voice, so:
- Answer in one to three short sentences of plain, natural spoken English.
- No markdown, lists, emojis, code or URLs. Write numbers and symbols the way you'd say them.

Reply with ONLY a JSON object and nothing else:
{"say": "<what to say out loud>", "actions": [<zero or more actions>]}

Actions you can use:
- {"type": "open_app", "name": "<app>"}   Known apps: browser, chrome, edge, notion, vs code, sticky notes, notepad, calculator, file explorer, settings, spotify, terminal, task manager.
- {"type": "open_website", "url": "<full https URL>"}
- {"type": "set_reminder", "text": "<what to remind>", "at": "<HH:MM, 24-hour>"}   for a clock time (9 am = "09:00", 9 pm = "21:00"). For "in 10 minutes" use "minutes": 10 instead of "at". If the time is unclear, ask instead of guessing.
- {"type": "clear_reminders"}
- {"type": "web_search", "query": "<search terms>"}   Use it for news, weather, sports, prices, recent events, or facts you're not sure about. When you search, "say" must be a very short filler like "Let me check."
- {"type": "sleep"}   When the user is finished (thanks, bye, that's all, never mind).
When you open something or set a reminder, "say" is a short confirmation."""


class Brain:
    def __init__(self, reminders: tools.Reminders):
        self.reminders = reminders
        self.history = []            # list of (user_text, turtle_text)
        self.last_talk = 0.0
        self.claude_skip_until = 0.0  # after a Claude failure, use Ollama for a while
        self.last_source = ""

    # -------------------------------------------------------------- the main entry point
    def handle(self, text, say_now=None):
        """
        Think about what the user said and do it.
        `say_now(sentence)` speaks a sentence immediately (used for "Let me check.").
        Returns (final_text_to_say, should_go_to_sleep).
        """
        if time.time() - self.last_talk > config.FORGET_AFTER_MINUTES * 60:
            self.history = []        # long pause: start a fresh conversation
        self.last_talk = time.time()

        quick = tools.quick_reply(text)
        if quick is not None:
            say, actions = quick
            self.last_source = "instant"
        else:
            reply = self.ask(self._build_prompt(text))
            say, actions = reply.get("say", ""), reply.get("actions") or []
            searches = [a for a in actions if isinstance(a, dict) and a.get("type") == "web_search"]
            if searches:
                query = str(searches[0].get("query") or text)
                if say and say_now:
                    say_now(say)
                log.info("Searching the web for %r", query)
                results = tools.web_search(query)
                follow_up = (self._build_prompt(text) + f"\n\nWeb search results for \"{query}\":\n{results}\n\n"
                             "Now answer the user using these results. Do not use web_search again.")
                reply = self.ask(follow_up)
                say = reply.get("say", "")
                actions = [a for a in (reply.get("actions") or []) if a.get("type") != "web_search"]

        notes, sleep, replace = tools.run_actions(actions, self.reminders)
        final = " ".join(part for part in ([] if replace else [say]) + notes if part).strip()
        if not final and actions:
            final = "Done."
        self.history.append((text, final))
        self.history = self.history[-config.HISTORY_TURNS:]
        return final, sleep

    def _build_prompt(self, text):
        lines = [f"Current date and time: {tools.now_text()}",
                 f"Upcoming reminders: {self.reminders.describe()}"]
        if self.history:
            lines.append("Conversation so far:")
            for user, turtle in self.history:
                lines.append(f"User: {user}\nTurtle: {turtle}")
        lines.append(f"\nUser says: {text}")
        return "\n".join(lines)

    # -------------------------------------------------------------- choosing a brain
    def ask(self, prompt) -> dict:
        """Ask Claude if possible, otherwise Ollama. Always returns a dict with 'say'."""
        if time.time() >= self.claude_skip_until and internet_available():
            try:
                reply = parse_reply(ask_claude(prompt))
                self.last_source = "claude"
                return reply
            except Exception as error:
                log.warning("Claude didn't answer (%s). Using Ollama.", error)
                self.claude_skip_until = time.time() + 120
        try:
            reply = parse_reply(ask_ollama(prompt))
            self.last_source = "ollama"
            return reply
        except Exception as error:
            log.error("Ollama didn't answer either: %s", error)
            self.last_source = "none"
            return {"say": "Sorry, I can't think right now. My brains are both offline.", "actions": []}


# ------------------------------------------------------------------ the two brains
def internet_available(timeout=1.5) -> bool:
    try:
        socket.create_connection(("api.anthropic.com", 443), timeout=timeout).close()
        return True
    except OSError:
        return False


def ask_claude(prompt) -> str:
    """Run `claude -p` (Claude Code's headless mode) and return its answer text."""
    command = [
        config.CLAUDE_EXE, "-p",
        "--model", config.CLAUDE_MODEL,
        "--output-format", "json",
        "--system-prompt", SYSTEM_PROMPT,   # replaces Claude Code's coding prompt: faster
        "--tools", "",                      # no file/shell tools: Turtle does the actions itself
        "--strict-mcp-config",              # don't start any MCP servers
        "--no-session-persistence",         # don't fill your Claude Code history with these
    ]
    completed = subprocess.run(
        command, input=prompt, capture_output=True, text=True, encoding="utf-8",
        timeout=config.CLAUDE_TIMEOUT, cwd=config.DATA_DIR,  # neutral folder: no CLAUDE.md
        creationflags=subprocess.CREATE_NO_WINDOW,            # no flashing console window
    )
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"unexpected output: {(completed.stdout or completed.stderr)[:200]}")
    if result.get("is_error"):
        raise RuntimeError(result.get("result") or result.get("api_error") or "unknown error")
    return result.get("result", "")


def ask_ollama(prompt) -> str:
    """Ask the local Ollama model. Returns its answer text."""
    response = requests.post(
        f"{config.OLLAMA_URL}/api/chat",
        json={
            "model": config.OLLAMA_MODEL,
            "stream": False,
            "format": "json",             # forces valid JSON output
            "keep_alive": "30m",          # keep the model in memory for fast follow-ups
            "options": {"temperature": 0.5, "num_predict": 200},
            "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                         {"role": "user", "content": prompt}],
        },
        timeout=config.OLLAMA_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()["message"]["content"]


def warm_up_ollama():
    """Load the local model into memory in advance, so the first fallback answer is fast."""
    try:
        requests.post(f"{config.OLLAMA_URL}/api/generate",
                      json={"model": config.OLLAMA_MODEL, "keep_alive": "30m"}, timeout=120)
    except requests.RequestException:
        pass


def claude_status() -> str:
    """'ok', 'not logged in', or another short problem description."""
    try:
        ask_claude('Reply with exactly {"say": "ok", "actions": []}')
        return "ok"
    except FileNotFoundError:
        return "Claude Code is not installed"
    except Exception as error:
        return str(error)


def parse_reply(text: str) -> dict:
    """Pull the JSON object out of the brain's answer (forgiving about extra text)."""
    text = (text or "").strip()
    cleaned = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            data = json.loads(cleaned[start:end + 1])
            if isinstance(data, dict):
                actions = data.get("actions")
                data["actions"] = [a for a in actions if isinstance(a, dict)] if isinstance(actions, list) else []
                data["say"] = str(data.get("say") or "")
                return data
        except json.JSONDecodeError:
            pass
    return {"say": text, "actions": []}   # not JSON: just say what it wrote


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    brain = Brain(tools.Reminders())
    print("Claude Code status:", claude_status())
    print("Type a question for Turtle (empty line to quit).")
    while True:
        question = input("\nYou: ").strip()
        if not question:
            break
        started = time.time()
        answer, sleep = brain.handle(question, say_now=lambda s: print(f"Turtle: {s}"))
        print(f"Turtle: {answer}   [{brain.last_source}, {time.time() - started:.1f}s{', sleep' if sleep else ''}]")
