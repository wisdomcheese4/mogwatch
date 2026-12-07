"""MogWatch viewer: result and status messages that fade out.

"Done: widescan", "Not done: ...", "Saved." and the like show for a few
seconds, then fade into the background and clear, instead of staying up
until the next action. A new message cancels the fade of the old one.
"""
import tkinter as tk

SHOW_MS = 5000          # how long a finished message stays fully visible
WAIT_MS = 15000         # "Sending..." waits longer for the game's answer
FADE_STEPS = 10
STEP_MS = 50


def _rgb(widget, color):
    r, g, b = widget.winfo_rgb(color)
    return r // 256, g // 256, b // 256


def _cancel(label):
    job = getattr(label, '_mw_fade_job', None)
    if job is not None:
        try:
            label.after_cancel(job)
        except tk.TclError:
            pass
    label._mw_fade_job = None


def show(label, text, fg, hold_ms=SHOW_MS):
    """Shows text in fg on label, then fades it out after hold_ms."""
    _cancel(label)
    try:
        label.config(text=text, fg=fg)
    except tk.TclError:
        return
    if text:
        label._mw_fade_job = label.after(hold_ms, lambda: _fade(label, fg, 1))


def _fade(label, fg, step):
    try:
        if step > FADE_STEPS:
            label.config(text='', fg=fg)
            label._mw_fade_job = None
            return
        a, b = _rgb(label, fg), _rgb(label, label.cget('bg'))
        t = step / float(FADE_STEPS)
        mixed = '#%02x%02x%02x' % tuple(int(x + (y - x) * t) for x, y in zip(a, b))
        label.config(fg=mixed)
        label._mw_fade_job = label.after(STEP_MS, lambda: _fade(label, fg, step + 1))
    except tk.TclError:
        pass
