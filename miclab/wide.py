"""Wide voice (1 Jan, a user's question: "can my voice be in a stereo mode while I talk?"): the same voice, spread out around the
listener instead of one spot in the middle.

One mic has no left and right, so the width is made here. Not the usual way (a late copy on one side, or an echo): that
turns hollow for everybody who hears you in mono, and puts air around the voice. Here one signal is added on the left and
taken away on the right. Left and right together are then your voice again, exactly, and there is no echo in it: nothing goes
on for longer than 4 ms.
  below 200 Hz      stays in the middle (the body of the voice)
  up to ~1.5 kHz    the two ears get the same loudness, a fraction of a millisecond apart: each ear alone sounds natural
  above that        bands that are a little louder left, then right (ears hear the direction of high sounds by loudness)
You can choose how wide, where the voice sits from left to right, and whether it slowly wanders around the listener. Sitting
on a side is done the same way (more of the voice on the left, just as much less on the right), so in mono nobody notices.
Your voice waits 4 ms for it. Switched off, nothing of this runs and the voice isn't touched."""
import numpy as np

from . import dsp

SR, BLOCK = dsp.SR, dsp.BLOCK
HALF = 192                                                       # samples the voice waits (4 ms) = half the filter
EDGES = (200, 500, 1000, 1700, 2700, 4100, 6200, 9300, 14000, 21000)      # Hz: the sides take turns from band to band
MOVES = {"off": 0.0, "slow": 12.0, "fast": 5.0}                  # seconds for once around
SWING = 0.38                                                     # how far to each side it wanders
FAR = 0.48                                                       # all the way at one side: 9 dB louder there, still heard in both ears
#                                                                  (further out, a loud word hits the limit and jumps back to the middle)
LOW, HIGH = 0.72, 0.28                                           # how wide, below / above ~1.5 kHz


def sides():
    """The filter that makes the left-minus-right part."""
    n = 8192
    f = np.fft.rfftfreq(n, 1.0 / SR)
    turn = np.zeros(len(f))
    for i, (a, b) in enumerate(zip(EDGES, EDGES[1:])):
        m = (f >= a) & (f < b)
        turn[m] = (-1) ** i * np.sin(np.pi * np.log(f[m] / a) / np.log(b / a))
    t = np.clip(np.log(np.maximum(f, 1.0) / 1300.0) / np.log(2000.0 / 1300.0), 0.0, 1.0)
    t = 0.5 - 0.5 * np.cos(np.pi * t)
    h = np.roll(np.fft.irfft(turn * (1j * LOW * np.sqrt(1.0 - t) + HIGH * np.sqrt(t)), n), HALF)[:2 * HALF + 1]
    return (h * np.hanning(2 * HALF + 3)[1:-1]).astype(np.float32)


class Wide:
    def __init__(self):
        self.h = None                                            # made the first time it's switched on
        self.past = np.zeros(2 * HALF, np.float32)
        self.on = False
        self.room = 1.0
        self.width, self.place, self.turn = 1.0, 0.0, 0.0        # as they were at the end of the last block

    def _where(self, place, move, jump):
        """Where the voice sits at the end of this block (-FAR .. FAR, + is left): gently over to a new place."""
        lap = MOVES.get(move, 0.0)
        self.turn = (self.turn + BLOCK / SR / lap) % 1.0 if lap else 0.0
        want = -float(place) * FAR + SWING * np.sin(2 * np.pi * self.turn)
        want = min(max(want, -FAR), FAR)
        return want if jump else self.place + (want - self.place) * (1 - np.exp(-BLOCK / SR / 0.08))

    def process(self, y, on, width=1.0, place=0.0, move="off"):
        """One block of the voice -> (the voice, what goes on the left and off the right). Off: (y itself, None).
        width: 1 = normal; place: -1 = left, 0 = middle, 1 = right; move: see MOVES."""
        past, self.past = self.past, y[-2 * HALF:].copy()
        was, self.on = self.on, on
        if not on and not was:
            return y, None
        if self.h is None:
            self.h = sides()
        x = np.concatenate([past, y])
        mid, side = x[HALF:HALF + len(y)], np.convolve(x, self.h, "valid").astype(np.float32)
        if on:
            new = self._where(place, move, not was)
            w0, p0 = (self.width, self.place) if was else (float(width), new)
            self.width, self.place = float(width), new
        else:
            w0, p0 = self.width, self.place
        # further out, less width: it would stick out in the quieter ear
        a, b = w0 * (1.0 - abs(p0)), self.width * (1.0 - abs(self.place))
        if (a, b) != (1.0, 1.0):
            side = side * np.linspace(a, b, len(y), dtype=np.float32)
        if p0 or self.place:
            side = side + mid * np.linspace(p0, self.place, len(y), dtype=np.float32)
        if on != was:                                            # over to it / back within a block, without a click
            none = np.zeros(len(y), np.float32)
            mid, side = (dsp.fade(y, mid), dsp.fade(none, side)) if on else (dsp.fade(mid, y), dsp.fade(side, none))
        return mid, side

    def spread(self, m, side):
        """Left and right. m = everything that goes out (the voice, maybe your PC's sound under it: that stays in the middle).
        Neither side gets louder than the voice's own limit: a shout becomes a little narrower instead."""
        top = dsp.undb(dsp.Leveler.CEILING_DB)
        am, a = np.abs(m), np.abs(side)
        need = 1.0
        if float(np.max(am + a)) > top:
            need = float(np.min(np.maximum(top - am, 0.0) / np.maximum(a, 1e-9)))
            need = min(1.0, need)
        if need < 1.0 or self.room < 1.0:
            new = min(need, self.room + (1.0 - self.room) * (1 - np.exp(-len(m) / SR / 0.2)))
            side = side * np.linspace(min(self.room, need), new, len(m), dtype=np.float32)
            self.room = 1.0 if new > 0.999 else new
        return np.stack([m + side, m - side], axis=1)
