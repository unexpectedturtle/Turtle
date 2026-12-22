"""
online.py - a time limit that really holds.

"timeout=4" counts only once a connection is being made. On a Wi-Fi without internet behind it, looking
up a server's name alone takes about twelve seconds, and a program that was stopped can leave a child
behind that is waited for. Without this, Turtle stood there in silence.
"""

import threading


def within(seconds, job, *args, **more):
    """What job(*args) gives back, or TimeoutError after `seconds`. (A job that is too late ends by itself, unheard.)"""
    done = []

    def work():
        try:
            done.append((job(*args, **more), None))
        except Exception as error:
            done.append((None, error))
    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    thread.join(seconds)
    if not done:
        raise TimeoutError(f"no answer in {seconds} seconds")
    result, error = done[0]
    if error:
        raise error
    return result
