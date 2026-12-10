"""MogWatch viewer: smooth window dragging.

The game sends a status frame about five times a second for each
character, and drawing one takes a few hundredths of a second. Windows
can't move a window while it's being drawn, so dragging stuttered. Now,
while you drag or resize a MogWatch window, new frames wait their turn
and are all drawn as soon as the window stops moving. None are lost.
"""
import time

QUIET = 0.25        # seconds after the last move before frames are drawn again


class MoveWatch:
    """Notices when any MogWatch window (main or pop-out) moves or resizes."""

    def __init__(self, root, clock=time.monotonic):
        self.clock = clock
        self.last = None            # when a window last moved or resized
        self._where = {}            # window path -> (x, y, width, height)
        for cls in ('Tk', 'Toplevel'):
            # Class bindings see only the windows themselves, not what's in them.
            root.bind_class(cls, '<Configure>', self._configure, add='+')
            root.bind_class(cls, '<Destroy>', self._destroyed, add='+')

    def _configure(self, event):
        path = str(event.widget)
        where = (event.x, event.y, event.width, event.height)
        before = self._where.get(path)
        self._where[path] = where
        if before is not None and before != where:
            self.last = self.clock()

    def _destroyed(self, event):
        self._where.pop(str(event.widget), None)

    def moving(self):
        return self.last is not None and self.clock() - self.last < QUIET


def install(app):
    """Holds the app's status frames back while a window is moving."""
    watch = MoveWatch(app.root)
    plain = app.poll_queue

    def poll_queue():
        if watch.moving():
            app.root.after(50, app.poll_queue)
            return
        plain()

    app.poll_queue = poll_queue
    return watch
