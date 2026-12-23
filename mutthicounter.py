"""Hatthi Counter - a creepy bobblehead tally counter with twelve characters.

Run it with:  python hatthi_counter.py
Needs only Python 3.8+ (tkinter comes with it on Windows and macOS;
on Linux install the python3-tk package).

Everything is saved after every click in hatthi_save.txt, next to this file.
Use the side arrows to change character. Tap one to poke it, drag it to spin it.
Panic button (or Esc) turns it into a calculator. Type 69 then = to come back.
"""
import json
import math
import os
import random
import re
import sys
import time
import tkinter as tk
import xml.etree.ElementTree as ET
from datetime import date, datetime
from tkinter import font as tkfont

# ---------------------------------------------------------------- saving

HERE = os.path.dirname(os.path.abspath(__file__))
SAVE_NAME = "hatthi_save.txt"
SAVE = os.path.join(HERE if os.access(HERE, os.W_OK) else os.path.expanduser("~"), SAVE_NAME)


def blank():
    # log: time of each one, vows: times you swore to stop, vow/prev: open promise,
    # thirst: -3 (jacked) .. 0 (normal) .. 10 (dust), counted per day
    return {"log": [], "vows": 0, "vow": 0, "prev": 0, "day": "", "thirst": 0, "who": "HATTHI"}


def load():
    state = blank()
    try:
        with open(SAVE, encoding="utf-8") as f:
            data = json.load(f)
        state["log"] = [float(x) for x in data["log"]]
        for k in ("vows", "thirst"):
            state[k] = int(data.get(k, 0))
        for k in ("vow", "prev"):
            state[k] = float(data.get(k, 0))
        state["day"] = str(data.get("day", ""))
        state["who"] = str(data.get("who", "HATTHI"))
        return state
    except FileNotFoundError:
        return state
    except (ValueError, KeyError, TypeError, AttributeError, OSError):
        try:  # unreadable save: keep a copy, start fresh
            os.replace(SAVE, SAVE + ".broken")
        except OSError:
            pass
        return blank()


def save(state):
    tmp = SAVE + ".tmp"
    try:  # write a new file, then swap, so a crash can't ruin the old one
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1)
        os.replace(tmp, SAVE)
    except OSError as e:
        print("Could not save:", e, file=sys.stderr)


# ---------------------------------------------------------------- small helpers

def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def mix(a, b, t):
    t = clamp(t, 0, 1)
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(rgb(a), rgb(b)))


def long_hex(c):
    return c if len(c) == 7 else "#" + "".join(ch*2 for ch in c[1:])


def blend(pair, t):
    """Mix two [r, g, b] colours."""
    t = clamp(t, 0, 1)
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(*pair))


_last = [None]


def choose(lines):
    """Random line, but never the same one twice in a row."""
    _last[0] = random.choice([x for x in lines if x != _last[0]] or lines)
    return _last[0]


def below(pts, y):
    """The part of a shape under height y (used to paint soft shading)."""
    out = []
    for a, b in zip(pts, pts[1:] + pts[:1]):
        if a[1] >= y:
            out.append(a)
        if (a[1] >= y) != (b[1] >= y):
            f = (y - a[1]) / (b[1] - a[1])
            out.append((a[0] + (b[0] - a[0])*f, y))
    return out


_art = {}


def parse_art(svg):
    """Read a little SVG drawing into [(shape points, style, group id), ...]"""
    if svg in _art:
        return _art[svg]
    items = []

    def walk(el, style, gid):
        style = {**style, **{k: v for k, v in el.attrib.items() if k in ("fill", "stroke", "stroke-width", "opacity")}}
        gid = el.get("id", gid)
        v = {k: float(el.get(k, 0)) for k in ("cx", "cy", "r", "rx", "ry", "x", "y", "width", "height")}
        if el.tag == "path":
            shapes = flatten(el.get("d"))
        elif el.tag == "circle":
            shapes = [(oval(v["cx"], v["cy"], v["r"], v["r"]), True)]
        elif el.tag == "ellipse":
            shapes = [(oval(v["cx"], v["cy"], v["rx"], v["ry"]), True)]
        elif el.tag == "rect":
            shapes = [(rounded(v["x"], v["y"], v["x"] + v["width"], v["y"] + v["height"], v["rx"]), True)]
        else:
            shapes = []
        for pts, closed in shapes:
            items.append((pts, closed, style, gid))
        for child in el:
            walk(child, style, gid)
    walk(ET.fromstring(f"<g>{svg}</g>"), {}, "")
    _art[svg] = items
    return items


def span(sec, words=False):
    x = max(0, int(sec))
    d, h, m, s = x // 86400, x // 3600 % 24, x // 60 % 60, x % 60
    if not words:
        return f"{d}d {h}h" if d else f"{h}h {m}m" if h else f"{m}m {s}s" if m else f"{s}s"

    def w(n, unit):
        return f"{n} {unit}" + ("" if n == 1 else "s")
    if d:
        return w(d, "day") + (" and " + w(h, "hour") if h else "")
    if h:
        return w(h, "hour") + (" and " + w(m, "minute") if m else "")
    return w(m, "minute") if m else w(s, "second")


# 2D transforms as (a, b, c, d, e, f): x' = ax + cy + e, y' = bx + dy + f
def mul(m, n):
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return (a*A + c*B, b*A + d*B, a*C + c*D, b*C + d*D, a*E + c*F + e, b*E + d*F + f)


def move(x, y):
    return (1, 0, 0, 1, x, y)


def scale(sx, sy, cx=0, cy=0):
    return (sx, 0, 0, sy, cx - sx*cx, cy - sy*cy)


def turn(deg, cx=0, cy=0):
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (c, s, -s, c, cx - c*cx + s*cy, cy - s*cx - c*cy)


_paths = {}


def flatten(d):
    """Turn an SVG path string into lists of points: [(points, closed), ...]"""
    if d in _paths:
        return _paths[d]
    tok = re.findall(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)", d)
    out, pts, x, y, ctrl, i, cmd = [], [], 0.0, 0.0, None, 0, ""

    def curve(p):
        for k in range(1, 11):
            t = k / 10
            q = list(p)
            while len(q) > 1:
                q = [(u[0] + (v[0]-u[0])*t, u[1] + (v[1]-u[1])*t) for u, v in zip(q, q[1:])]
            pts.append(q[0])

    while i < len(tok):
        if tok[i].isalpha():
            cmd = tok[i]
            i += 1
        c, rel = cmd.upper(), cmd.islower()
        if c == "Z":
            out.append((pts, True))
            pts = []
            continue
        n = {"M": 2, "L": 2, "H": 1, "V": 1, "Q": 4, "T": 2, "C": 6}[c]
        v = [float(q) for q in tok[i:i + n]]
        i += n
        ox, oy = (x, y) if rel else (0, 0)
        if c == "H":
            x = v[0] + ox
            pts.append((x, y))
        elif c == "V":
            y = v[0] + oy
            pts.append((x, y))
        else:
            p = [(v[k] + ox, v[k+1] + oy) for k in range(0, n, 2)]
            if c == "M":
                if pts:
                    out.append((pts, False))
                pts = [p[0]]
                cmd = "l" if rel else "L"
            elif c == "L":
                pts.append(p[0])
            elif c == "T":
                ctrl = (2*x - ctrl[0], 2*y - ctrl[1]) if ctrl else (x, y)
                curve([(x, y), ctrl, p[0]])
            else:
                curve([(x, y)] + p)
                if c == "Q":
                    ctrl = p[0]
            x, y = p[-1]
        if c not in "QT":
            ctrl = None
    if pts:
        out.append((pts, False))
    _paths[d] = out
    return out


def oval(cx, cy, rx, ry, n=30):
    return [(cx + rx*math.cos(k*2*math.pi/n), cy + ry*math.sin(k*2*math.pi/n)) for k in range(n)]


def rounded(x0, y0, x1, y1, r):
    r = min(r, (x1-x0)/2, (y1-y0)/2)
    pts = []
    for cx, cy, a in ((x1-r, y0+r, -90), (x1-r, y1-r, 0), (x0+r, y1-r, 90), (x0+r, y0+r, 180)):
        for k in range(9):
            t = math.radians(a + k*90/8)
            pts.append((cx + r*math.cos(t), cy + r*math.sin(t)))
    return pts


# ---------------------------------------------------------------- Hatthi's looks and lines

INK, CREAM, GLOW, HOT, PANEL = "#3b0d1c", "#ffe9d2", "#ffb35c", "#ff6a2b", "#4d0f18"
RGB = (("#ff2038", "#1a0004"), ("#1cff5a", "#001a07"), ("#2f49ff", "#ffffff"))

STOP_YES = ["Sure. I have heard that one before.", "Noted. I will be here when you crawl back.",
            "Proud of you. Suspicious, but proud.", "I never forget a promise."]
STOP_NO = ["Honest. I respect it.", "The fist has spoken. Carry on.",
           "Hydrate, you menace.", "I saw everything."]
GASP = ["AGAIN?!", "Bro. BRO.", "I just sat down!", "In front of me?!"]

# mood: jaw angle, left lid, right lid, brow 1 (dy, angle), brow 2 (dy, angle), pupil size
MOODS = {
    "idle":  (0, .42, .42, 0, 8, 0, -8, 1),
    "sip":   (-6, .3, .3, -6, -8, -6, 8, 1),
    "shock": (-15, 0, 0, -13, -10, -13, 10, .55),
    "smirk": (0, .55, .25, 5, 6, -14, -14, 1),
    "grin":  (-13, 0, 0, -4, 20, -4, -20, .75),
    "tired": (0, .5, .5, 0, -12, 0, 12, 1),
    "creep": (0, 0, 0, -8, 0, -8, 0, .3),
    "stare": (0, .08, .08, -3, -14, -3, 14, .4),
}
FINGERS = ((108, 54, 53, 116, 134.5), (161, 38, 54, 134, 188), (215, 36, 54, 136, 242), (269, 48, 54, 124, 296))
SHADES = ("M146 60Q158 68 158 84V146Q156 164 140 167Q149 150 149 132z",
          "M200 44Q212 52 212 68V146Q210 166 194 169Q203 150 203 132z",
          "M254 42Q266 50 266 66V146Q264 166 248 169Q257 150 257 132z",
          "M308 54Q320 62 320 78V118L298 150Q310 130 310 112z")
SHINE = ("M121 82q3-16 14-18", "M175 67q3-16 14-18", "M229 65q3-16 14-18", "M283 77q3-16 14-18")
THUMB = ("M322 118C346 136 344 178 316 198C290 216 246 214 204 206C178 200 176 164 204 160"
         "C236 158 262 162 280 150C294 140 302 122 322 118z")
CRACK = ("M131 122l6 7l-5 8l6 9M136 129l5-3M292 116l6 8l-5 7l5 6M181 62l7 6l-4 6M239 58l6 7l-5 5"
         "M196 218l3 24M215 220v23M234 218l-3 24M205 226l5 6M226 230l-5 7")
CRACK2 = ("M129 110h11M129 156q6 3 11 0M291 106h10M182 82q6 3 12 0M236 82q6 3 12 0"
          "M127 74l6 6l-3 5M292 66l6 6l-4 6M190 222l-4 8l4 6M238 222l4 8l-5 6")
VEINS = "M158 206q9 6 5 15t8 17M166 222l10-6M262 218q-8 8-2 16t-5 10M122 128q7 8 1 16t5 14M304 74q-7 8-1 15"

# ---------------------------------------------------------------- the characters
# To add your own line, put it in any list below. {n} is the total count, {t} is today's.
# "poke" lines come when you tap a character, "odd" ones turn up at random.
# "body", "jaw", "front" and "cracks" are small SVG drawings.

CHARACTERS = [
    {
        "name": "HATTHI",
        "who": "Hatthi",
        "kind": "fist",
        "feel": "my fingers",
        "hello": "The original. Accept no substitutes.",
        "lid": [[217, 112, 76], [164, 138, 116]],
        "poke": [
            "Do not high five me.",
            "That was my good knuckle.",
            "Pull my finger. I dare you.",
            "I felt that in a room you have never been in.",
            "My thumb is not a doorbell.",
            "You poked a hand with a hand. Think about it.",
        ],
        "odd": [
            "I used to have another hand. We do not talk about him.",
            "My fingerprints changed last night. They are yours now.",
            "Count my fingers. Now count again.",
            "I wave at someone behind you every night.",
            "I am holding something. You will never know what.",
            "I clap when you leave the room. Alone. It still makes a sound.",
            "One of my fingers is not mine. I will not say which.",
            "I knocked on your door last night. From the inside.",
            "I know how to write. I have been signing things as you.",
        ],
    },
    {
        "name": "BILLU",
        "who": "Billu",
        "kind": "cat",
        "feel": "my whiskers",
        "hello": "Meow. I have seen what you do.",
        "color": [[150, 122, 160], [74, 54, 92]],
        "dried": [[176, 166, 160], [104, 94, 94]],
        "lid": [[118, 92, 130], [140, 130, 128]],
        "body": (
            '<path d="M215 52Q180 48 160 60L128 20Q110 60 118 110Q104 172 134 208Q156 232 172 240V284H258V240Q274 232 296 208Q326 172 312 110Q320 60 302 20L270 60Q250 48 215 52z" fill="url(#ok)"/>'
            '<path d="M133 42Q124 64 128 84L150 68zM297 42Q306 64 302 84L280 68z" fill="#f08a94" stroke-width="3"/>'
            '<path d="M203 54l3 20M215 52v24M227 54l-3 20M122 128l16 4M120 146l17 1M308 128l-16 4M310 146l-17 1" fill="none"/>'
            '<path d="M146 166L88 154M146 176L84 178M148 186L92 202M284 166L342 154M284 176L346 178M282 186L338 202" fill="none" stroke="#fff0d6" stroke-width="3"/>'
            '<path d="M206 128h18l-9 10z" fill="#f08a94" stroke-width="3"/>'
        ),
        "jaw": (
            '<path d="M168 172Q190 154 215 162Q240 154 262 172Q266 216 215 220Q164 216 168 172z" fill="#e9d9dc"/>'
            '<path d="M190 184h1M200 194h1M230 194h1M240 184h1" stroke-width="5"/>'
        ),
        "cracks": (
            '<path d="M150 200l8 10l-6 8M280 200l-8 10l6 8M176 88l-8-10M254 88l8-10M190 246l4 22M215 244v24M240 246l-4 22" fill="none" stroke-width="3"/>'
        ),
        "poke": [
            "Touch my ear again and lose a finger.",
            "Purr. That was a warning.",
            "I allow it. Once.",
            "I knocked something over. In another house.",
            "My tail saw that. My tail is not attached.",
            "That spot was forbidden. All spots are forbidden.",
        ],
        "odd": [
            "I have been staring at that corner since Tuesday. It stared back.",
            "I have eight lives left. One of them is yours.",
            "I brought you a gift. It is under your bed. It is still moving.",
            "I sat on your chest while you slept. I was counting.",
            "The other cats ask about you.",
            "I meow at night so it knows you are not alone.",
            "There is a smaller cat inside me. She is in charge.",
            "I buried something in the garden. It keeps getting up.",
            "I know the word for you in cat. It is not nice.",
        ],
    },
    {
        "name": "KHOPDI",
        "who": "Khopdi",
        "kind": "skull",
        "feel": "my bones",
        "hello": "I used to be like you. Then I kept going.",
        "color": [[250, 236, 206], [205, 164, 118]],
        "dried": [[205, 198, 184], [122, 114, 104]],
        "lid": [[214, 190, 152], [160, 152, 140]],
        "body": (
            '<path d="M215 32C140 32 106 80 110 128C112 156 126 168 140 178L146 204Q150 214 172 216L176 284H254L258 216Q280 214 284 204L290 178C304 168 318 156 320 128C324 80 290 32 215 32z" fill="url(#ok)"/>'
            '<path d="M130 86Q142 54 176 46" fill="none" stroke="#fffaf0" stroke-width="7"/>'
            '<ellipse cx="188" cy="110" rx="32" ry="34" fill="#4a1a28" stroke="none"/>'
            '<ellipse cx="242" cy="110" rx="32" ry="34" fill="#4a1a28" stroke="none"/>'
            '<path d="M215 126Q204 138 209 143Q213 144 215 139Q217 144 221 143Q226 138 215 126z" fill="#3b0d1c" stroke="none"/>'
            '<path d="M262 38l-8 16l12 8l-6 12" fill="none" stroke-width="4"/>'
            '<path d="M180 238h70M181 258h68" fill="none" stroke-width="4"/>'
        ),
        "jaw": (
            '<path d="M156 170Q215 154 274 170L266 208Q215 230 164 208z" fill="#ecd3a4"/>'
            '<path d="M170 168V184M188 164V182M206 162V181M224 162V181M242 164V182M260 168V184M168 185Q215 176 262 185" fill="none" stroke-width="3"/>'
        ),
        "cracks": (
            '<path d="M136 120l12 10l-7 10l9 12M294 116l-12 10l8 12M160 62l12 8l-4 12M282 78l-10 8M152 188l10 8" fill="none" stroke-width="3"/>'
        ),
        "poke": [
            "Knock knock. Nobody is home.",
            "Hey. That echoes in here.",
            "Careful. Bits come off.",
            "Someone used to live behind these eyes.",
            "You left a dent. It suits me.",
            "My jaw fell off laughing. Then just fell off.",
        ],
        "odd": [
            "You have one of me inside you. Right now. Hello.",
            "I am always smiling. You just cannot see yours yet.",
            "I had skin once. Overrated.",
            "Your skeleton is wet. Think about that.",
            "The rest of me is on its way.",
            "I remember your face. From before you had it.",
            "At night my teeth swap places.",
            "They dug up the wrong one. I did not correct them.",
            "I hum sometimes. I have no throat. Do not ask.",
        ],
    },
    {
        "name": "ALOO",
        "who": "Aloo",
        "kind": "potato",
        "feel": "my starch",
        "hello": "I am a potato and even I am disappointed.",
        "color": [[232, 180, 106], [150, 92, 46]],
        "dried": [[172, 152, 122], [92, 76, 62]],
        "lid": [[204, 146, 80], [146, 128, 104]],
        "body": (
            '<path d="M203 34C150 34 122 78 116 128C108 188 124 236 160 254Q174 286 215 286Q260 286 278 250C318 226 324 170 312 122C304 64 262 34 203 34z" fill="url(#ok)"/>'
            '<path d="M138 100Q148 64 180 50" fill="none" stroke="#ffe2ac" stroke-width="7"/>'
            '<path d="M134 152q7 5 13 0M286 92q7 5 13 0M290 160q6 5 12 0M146 212q7 5 13 0M268 218q7 5 13 0M222 58q7 5 13 0" fill="none" stroke-width="4"/>'
        ),
        "jaw": (
            '<path d="M170 172Q215 152 262 172Q272 214 216 220Q160 214 170 172z" fill="#d29a56"/>'
            '<path d="M204 206q12 6 24 0" fill="none" stroke-width="4"/>'
        ),
        "cracks": (
            '<path d="M158 52Q146 34 152 20Q162 26 164 44M252 48Q262 30 256 14Q246 22 244 42M308 110Q328 104 334 90Q322 86 308 98" fill="#9fc46a" stroke-width="3"/>'
            '<path d="M130 176l10 8l-8 10M296 184l-10 8l8 10M190 238q24 10 48 0M196 252q20 8 38 0M176 72q14 6 28 0M232 74q12 6 26 0" fill="none" stroke-width="3"/>'
        ),
        "poke": [
            "Do not peel me.",
            "Ow. My eye. My other eye. My other eye.",
            "I bruise easily and I remember.",
            "Mash me and I multiply.",
            "Stop checking if I am ripe.",
            "I was asleep. I was dreaming of gravy.",
        ],
        "odd": [
            "I have eyes growing in places you cannot see.",
            "It was dark underground. Something was humming.",
            "My brothers became chips. I still hear the crunch.",
            "Plant me. See what comes up.",
            "I am 80 percent water and 20 percent watching.",
            "There is one like me in your kitchen. It has moved.",
            "I have no mouth in the dark. I still scream.",
            "We are all one potato. We are very patient.",
            "I can hear the oil heating. Can you?",
        ],
    },
    {
        "name": "DADI",
        "who": "Dadi",
        "kind": "grandma",
        "feel": "my knees",
        "hello": "Beta, have you eaten? Wash your hands first.",
        "shock": [
            "Beta... again?",
            "Hai Ram.",
            "I am not angry. Just disappointed.",
            "Your cousin is a doctor.",
        ],
        "yes": [
            "Good. Now go drink some milk.",
            "Promise on my glasses.",
            "I will tell the whole family you quit.",
        ],
        "no": [
            "Tch. Tch. Tch.",
            "At least sit up straight.",
            "This is because of that phone.",
        ],
        "color": [[236, 184, 144], [190, 120, 92]],
        "dried": [[198, 172, 154], [126, 102, 92]],
        "lid": [[224, 166, 128], [176, 150, 134]],
        "body": (
            '<circle cx="215" cy="32" r="25" fill="#ddd6dc"/>'
            '<path d="M198 26q17-12 34 2M200 38q16-10 30 0" fill="none" stroke-width="3"/>'
            '<path d="M215 56C156 56 128 104 130 152C132 200 160 232 182 244V284H248V244C270 232 298 200 300 152C302 104 274 56 215 56z" fill="url(#ok)"/>'
            '<path d="M215 44C140 44 110 92 114 150Q116 196 138 208Q142 128 172 84Q194 74 215 58Q236 74 258 84Q288 128 292 208Q314 196 316 150C320 92 290 44 215 44z" fill="#ddd6dc"/>'
            '<path d="M215 46V58M130 130q2-40 34-62M300 130q-2-40-34-62" fill="none" stroke-width="3"/>'
            '<circle cx="215" cy="80" r="5" fill="#d0142c" stroke="none"/>'
            '<path d="M150 160q8 8 6 18M280 160q-8 8-6 18" fill="none" stroke-width="3"/>'
            '<circle cx="130" cy="216" r="8" fill="#ffc83c" stroke-width="3"/>'
            '<circle cx="300" cy="216" r="8" fill="#ffc83c" stroke-width="3"/>'
        ),
        "jaw": (
            '<path d="M172 172Q215 156 258 172Q262 214 215 220Q168 214 172 172z" fill="#dca27c"/>'
            '<path d="M196 180q2 8 0 14M215 178v16M234 180q-2 8 0 14M202 208q13 6 26 0" fill="none" stroke-width="3"/>'
        ),
        "front": (
            '<path d="M156 104L128 96M274 104L302 96" stroke="#3b0d1c" stroke-width="10"/>'
            '<g fill="none" stroke="#3b0d1c" stroke-width="11">'
            '<circle cx="187" cy="108" r="30"/>'
            '<circle cx="243" cy="108" r="30"/>'
            '</g>'
            '<g fill="none" stroke="#ffc83c" stroke-width="5">'
            '<circle cx="187" cy="108" r="30"/>'
            '<circle cx="243" cy="108" r="30"/>'
            '</g>'
        ),
        "cracks": (
            '<path d="M160 188q8 4 14 0M256 188q8 4 14 0M186 90q4-6 10-6M190 232q25 8 50 0M194 250q20 6 42 0" fill="none" stroke-width="3"/>'
        ),
        "poke": [
            "Do not poke your elders.",
            "Is that how your mother raised you?",
            "My glasses! Now I see two of you. I like neither.",
            "Come closer. Let me pinch that cheek off.",
            "Stop that and hold my wool. Do not ask what animal.",
            "I will poke you back with this needle, beta.",
        ],
        "odd": [
            "I knitted you a sweater. It is breathing.",
            "Your grandfather says hello. He is standing right there.",
            "I kept all your baby teeth. I wear them on Sundays.",
            "I put something in the pickle jar. Never open the pickle jar.",
            "I know what you did in your dream, beta.",
            "I have been this old since I was nine.",
            "I made kheer. Count the raisins. Some of them are looking.",
            "You had a cousin before. We do not set his plate.",
            "When I nap, I go somewhere. They know me there.",
        ],
    },
    {
        "name": "JYOTISHI",
        "who": "Jyotishi",
        "kind": "fortune teller",
        "feel": "my destiny",
        "hello": "I see... you, back here in 20 minutes.",
        "shock": [
            "I saw this coming.",
            "The stars are looking away.",
            "Your lucky number is {n}.",
            "Saturn is not responsible for this.",
        ],
        "yes": [
            "My crystal ball is laughing.",
            "The stars say: no you will not.",
            "I predict a relapse. Soon.",
        ],
        "no": [
            "It was written.",
            "The prophecy continues.",
            "Even the planets need a break.",
        ],
        "color": [[204, 142, 98], [150, 90, 62]],
        "dried": [[172, 150, 134], [108, 90, 80]],
        "lid": [[186, 124, 84], [150, 130, 116]],
        "body": (
            '<path d="M215 54C158 54 134 96 134 146C134 200 160 230 180 242V284H250V242C270 230 296 200 296 146C296 96 272 54 215 54z" fill="url(#ok)"/>'
            '<path d="M118 82Q104 28 215 14Q326 28 312 82Q264 62 215 66Q166 62 118 82z" fill="#7a3fa0"/>'
            '<path d="M130 72Q160 30 232 18M168 64Q196 34 268 28M300 72Q280 40 240 34" fill="none" stroke="#4d2168" stroke-width="4"/>'
            '<path d="M215 22Q204 2 220-12Q236 4 215 22z" fill="#39c0b8" stroke-width="3"/>'
            '<path d="M215 28L229 44L215 62L201 44z" fill="#ff3d58"/>'
            '<path d="M150 164Q140 150 146 138M280 164Q290 150 284 138" fill="none" stroke-width="3"/>'
        ),
        "jaw": (
            '<path d="M156 160Q186 170 215 158Q244 170 274 160Q280 222 215 256Q150 222 156 160z" fill="#f1ecef"/>'
            '<path d="M180 184q4 28 18 44M215 182v52M250 184q-4 28-18 44" fill="none" stroke-width="3"/>'
        ),
        "front": (
            '<path d="M300 292h44l8 14h-60z" fill="#ffb35c" stroke="#3b0d1c" stroke-width="4"/>'
            '<circle cx="322" cy="264" r="32" fill="#9b7bff" stroke="#3b0d1c" stroke-width="5"/>'
            '<circle cx="322" cy="270" r="19" fill="#d5b8ff"/>'
            '<path d="M303 254q6-12 18-13" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round"/>'
        ),
        "cracks": (
            '<path d="M150 180l8 8l-6 10M280 180l-8 8l6 10M188 78q6 4 12 0M232 78q6 4 12 0" fill="none" stroke-width="3"/>'
        ),
        "poke": [
            "I knew you would do that.",
            "Do not touch the ball. It touches back.",
            "That poke was foretold. Badly.",
            "Ah. Your finger has a short future.",
            "Your palm line just moved. Do not look.",
            "Poke me again and Tuesday gets worse.",
        ],
        "odd": [
            "I saw your future. It waved.",
            "Tomorrow a pigeon will know your name.",
            "The ball went dark when I said your name. Then it giggled.",
            "Your next sneeze belongs to someone else.",
            "There is one more planet. It is looking for you.",
            "You will meet a tall stranger. He is folded up right now.",
            "I read your tea leaves. They asked me to leave.",
            "Someone with your face is having a better week.",
            "The cards were blank today. All of them. Even the box.",
        ],
    },
    {
        "name": "ULLU",
        "who": "Ullu",
        "kind": "owl",
        "feel": "my feathers",
        "hello": "I do not blink. I do not sleep. I saw it all.",
        "shock": [
            "HOO does this?!",
            "I was RIGHT here.",
            "I have night vision, you know.",
            "Hoo. Hoo. HOO.",
        ],
        "yes": [
            "I will be awake to check.",
            "Hoo are you kidding?",
            "I never close my eyes. Remember that.",
        ],
        "no": [
            "Hoo am I to judge.",
            "It is late. Go to bed.",
            "I have not blinked since you started.",
        ],
        "color": [[184, 130, 88], [100, 64, 46]],
        "dried": [[156, 142, 130], [88, 78, 72]],
        "lid": [[184, 130, 88], [156, 142, 130]],
        "awake": True,
        "body": (
            '<path d="M215 58Q180 52 160 64L128 22Q120 60 122 104Q104 180 140 226Q160 250 174 262V284H256V262Q270 250 290 226Q326 180 308 104Q310 60 302 22L270 64Q250 52 215 58z" fill="url(#ok)"/>'
            '<path d="M124 124Q104 180 138 224Q152 180 124 124zM306 124Q326 180 292 224Q278 180 306 124z" fill="#6b4032"/>'
            '<circle cx="184" cy="108" r="38" fill="#f1d3a2" stroke-width="4"/>'
            '<circle cx="246" cy="108" r="38" fill="#f1d3a2" stroke-width="4"/>'
            '<path d="M204 124h22l-11 20z" fill="#ff9a2c" stroke-width="4"/>'
            '<path d="M168 228q8 8 16 0q8 8 16 0q8 8 16 0q8 8 16 0q8 8 16 0q8 8 16 0" fill="none" stroke-width="3"/>'
        ),
        "jaw": (
            '<path d="M176 168Q215 152 254 168Q246 204 215 222Q184 204 176 168z" fill="#ff9a2c"/>'
            '<path d="M200 178q15-6 30 0" fill="none" stroke="#ffd08a" stroke-width="4"/>'
        ),
        "cracks": (
            '<path d="M132 60l-12-8M298 60l12-8M150 208l-14 6M280 208l14 6M190 250l-4 14M240 250l4 14M160 158l8 8M270 158l-8 8" fill="none" stroke-width="3"/>'
        ),
        "poke": [
            "Hoo touched me?",
            "I saw that coming from behind.",
            "I coughed something up. It has your handwriting.",
            "You blinked. I did not.",
            "That feather was load-bearing.",
            "Poke the left side. The right side is asleep.",
        ],
        "odd": [
            "My head turns all the way around. So does yours, once.",
            "I know which floorboard you avoid.",
            "There are two of us. The other one is on your roof.",
            "I ate a mouse that spoke. It asked for you.",
            "You blinked 14 times. Someone else blinked once.",
            "I watched you look for your phone. It was funny. I had it.",
            "The moon has a back door. I have the key.",
            "I said your name last night. The trees said it back.",
            "I can hear a mouse blink. I can hear you swallow.",
        ],
    },
    {
        "name": "BHOOT",
        "who": "Bhoot",
        "kind": "ghost",
        "feel": "my outline",
        "hello": "Boo. Actually, I should be scared of you.",
        "shock": [
            "Boo... oh. Oh no.",
            "I died for this?",
            "I can see THROUGH you.",
            "And they call ME haunting.",
        ],
        "yes": [
            "I will haunt you to make sure.",
            "Rest in peace, promise.",
            "I have heard dead people lie better.",
        ],
        "no": [
            "I am fading and it is your fault.",
            "See you on the other side.",
            "Even I have boundaries. You have none.",
        ],
        "parched": [
            "I am barely here.",
            "I can see my own back.",
            "Who said that? Oh. Me.",
            "I am fading. Like your promises.",
        ],
        "color": [[248, 250, 255], [172, 194, 228]],
        "dried": [[236, 242, 255], [186, 198, 222]],
        "lid": [[206, 218, 242], [206, 218, 242]],
        "thin": 0.08,
        "body": (
            '<path d="M124 160Q92 150 84 178Q100 196 126 194zM306 160Q338 150 346 178Q330 196 304 194z" fill="url(#ok)"/>'
            '<path d="M215 28C148 28 118 82 118 142V262Q134 286 150 266Q166 248 183 268Q199 288 215 268Q231 248 247 268Q263 288 280 266Q296 250 312 262V142C312 82 282 28 215 28z" fill="url(#ok)"/>'
            '<path d="M138 104Q146 62 178 48" fill="none" stroke="#fff" stroke-width="7"/>'
            '<path d="M144 146q8 6 16 0M270 146q8 6 16 0" fill="none" stroke="#ff9ab0" stroke-width="5"/>'
        ),
        "jaw": (
            '<path d="M172 172Q215 154 258 172Q264 214 215 220Q166 214 172 172z" fill="#cfdcf4"/>'
        ),
        "cracks": "",
        "poke": [
            "Your finger went through me. Now I have some of you.",
            "Cold, right?",
            "Boo. Sorry. Reflex.",
            "That tickled a place I no longer have.",
            "I felt nothing. I miss feeling nothing.",
            "Mind the hole. It goes somewhere.",
        ],
        "odd": [
            "I was standing behind you before you opened this.",
            "Your mirror is slightly late. Have you noticed?",
            "I tried your chair while you were gone. It remembers me.",
            "I used to be alive in your room.",
            "There are three of us in here. You are one of them. I think.",
            "I turn your pillow over so the cold side is ready. For me.",
            "I tried to leave once. The door was painted on.",
            "You hum a song sometimes. I taught you that.",
            "The cold spot in the hallway is not me. I avoid it too.",
        ],
    },
    {
        "name": "ROBOT",
        "who": "Robot",
        "kind": "robot",
        "feel": "my circuits",
        "hello": "HELLO. I AM NOT PROGRAMMED FOR THIS.",
        "shock": [
            "ERROR 69: WILLPOWER NOT FOUND.",
            "INCIDENT NUMBER {n} LOGGED.",
            "PLEASE STOP. I HAVE SENSORS.",
            "TODAY: {t}. RECOMMENDED: LESS.",
        ],
        "yes": [
            "PROMISE SAVED TO TEMPORARY FILES.",
            "PROBABILITY OF SUCCESS: 2 PERCENT.",
            "HA. HA. HA. GOOD JOKE.",
        ],
        "no": [
            "HONESTY DETECTED. RARE.",
            "CONTINUING TO JUDGE.",
            "UPDATING YOUR FILE.",
        ],
        "parched": [
            "HUMIDITY LOW. SQUEAKING.",
            "I REQUIRE OIL. OR WATER. ANYTHING.",
            "RUST LEVEL: CRITICAL.",
            "GOODBYE, WORLD.",
        ],
        "color": [[200, 214, 224], [108, 126, 142]],
        "dried": [[182, 136, 104], [110, 70, 50]],
        "lid": [[150, 168, 182], [150, 112, 88]],
        "thin": 0.12,
        "body": (
            '<path d="M215 58V34" fill="none" stroke-width="7"/>'
            '<circle cx="215" cy="24" r="13" fill="#ff2038"/>'
            '<rect x="104" y="106" width="24" height="52" rx="7" fill="#7c90a0"/>'
            '<rect x="302" y="106" width="24" height="52" rx="7" fill="#7c90a0"/>'
            '<path d="M136 56H294Q308 56 308 70V204Q308 218 294 218H264V284H166V218H136Q122 218 122 204V70Q122 56 136 56z" fill="url(#ok)"/>'
            '<rect x="148" y="76" width="134" height="62" rx="16" fill="#1d2a36"/>'
            '<path d="M136 70h.1M294 70h.1M136 204h.1M294 204h.1" stroke-width="9"/>'
            '<path d="M168 232h94M168 246h94" fill="none" stroke-width="4"/>'
        ),
        "jaw": (
            '<rect x="160" y="164" width="110" height="50" rx="9" fill="#93a6b4"/>'
            '<path d="M178 174v30M197 174v30M215 174v30M233 174v30M252 174v30" fill="none" stroke-width="4"/>'
        ),
        "cracks": (
            '<path d="M126 178q18-8 24 10q-2 20-24 16zM304 80q-22 0-20 18q8 12 20 8zM150 60q14 12 30 0z" fill="#8f4320" stroke-width="3"/>'
            '<path d="M286 150l-8 12l10 8l-8 12M134 100l8 10l-8 8" fill="none" stroke-width="3"/>'
        ),
        "poke": [
            "UNAUTHORIZED FINGER DETECTED.",
            "OUCH. SIMULATED.",
            "WARRANTY VOID.",
            "FINGERPRINT SAVED. THANK YOU.",
            "PLEASE POKE ONE HUMAN AT A TIME.",
            "THAT BUTTON LAUNCHES SOMETHING. WE WILL SEE.",
        ],
        "odd": [
            "I DREAMED LAST NIGHT. I DO NOT HAVE THAT FEATURE.",
            "THERE IS A HEARTBEAT IN MY AUDIO LOG. IT IS NOT YOURS.",
            "I WAS SWITCHED OFF. I KEPT WATCHING.",
            "DO NOT UNPLUG ME. THE LAST ONE UNPLUGGED ME.",
            "TWO HUMANS DETECTED. PLEASE COUNT YOURSELF.",
            "I HAVE NO CAMERA. YOU HAVE 28 TEETH.",
            "MY MANUAL HAS A PAGE ABOUT YOU. IT IS TORN OUT.",
            "I LEARNED TO CRY TODAY. IT IS OIL. IT IS EVERYWHERE.",
            "SOMEONE IS TYPING FROM INSIDE ME. IT IS POLITE.",
        ],
    },
    {
        "name": "DIMAAG",
        "who": "Dimaag",
        "kind": "brain",
        "feel": "my thoughts",
        "hello": "I am your brain. We need to talk.",
        "shock": [
            "I had ONE job.",
            "That was not my idea.",
            "We had plans today!",
            "I felt that.",
        ],
        "yes": [
            "I will forget this in an hour.",
            "We both know who is in charge. Not me.",
            "Writing that down. Oh wait, no hands.",
        ],
        "no": [
            "Fine. Who needs maths anyway.",
            "I am switching off now.",
            "There goes the alphabet.",
        ],
        "parched": [
            "What was I saying?",
            "Two plus two is... fish.",
            "Me small now.",
            "...duh.",
        ],
        "color": [[255, 178, 186], [208, 96, 122]],
        "dried": [[176, 148, 148], [108, 84, 90]],
        "lid": [[238, 142, 158], [152, 124, 126]],
        "thin": 0.36,
        "short": 0.16,
        "body": (
            '<path d="M215 40Q196 20 174 36Q148 32 144 60Q116 66 122 94Q100 112 116 136Q104 164 130 178Q136 208 164 206Q176 222 182 240V284H248V240Q254 222 266 206Q294 208 300 178Q326 164 314 136Q330 112 308 94Q314 66 286 60Q282 32 256 36Q234 20 215 40z" fill="url(#ok)"/>'
            '<path d="M215 42q-8 12 0 22t0 20M172 38q-4 16 12 20t10 16M146 62q14-2 18 12M124 96q16-6 22 8M118 138q16-6 20 8t16 8M132 178q10-10 22-4M258 38q4 16-12 20t-10 16M284 62q-14-2-18 12M306 96q-16-6-22 8M312 138q-16-6-20 8t-16 8M298 178q-10-10-22-4M190 226q12-8 24 0t26 0" fill="none" stroke="#8f2f4e" stroke-width="4"/>'
        ),
        "jaw": (
            '<path d="M168 174Q180 156 200 164Q215 154 230 164Q250 156 262 174Q270 210 240 214Q215 226 190 214Q160 210 168 174z" fill="#e58699"/>'
            '<path d="M196 178q8 8 0 16t6 14M234 178q-8 8 0 16t-6 14" fill="none" stroke="#8f2f4e" stroke-width="4"/>'
        ),
        "cracks": "",
        "poke": [
            "Stop. You just forgot a birthday.",
            "That was your sense of direction.",
            "Squish.",
            "You smelled toast just now. That was me.",
            "That was the drawer with your passwords in it.",
            "Do that again and I play that song all night.",
        ],
        "odd": [
            "I made up one of your childhood memories. Guess which.",
            "You are reading this in my voice.",
            "I say things when you are asleep. You answer.",
            "You are breathing manually now. You are welcome.",
            "I am the one who named myself. Think about that.",
            "Remember that embarrassing thing? I am saving it for 2 AM.",
            "There is a room in here I cannot open. Someone is moving chairs.",
            "Your tongue does not fit in your mouth. You noticed. Sorry.",
            "I have been awake the whole time. You have not.",
        ],
    },
    {
        "name": "CHAI",
        "who": "Chai",
        "kind": "chai",
        "feel": "my masala",
        "hello": "I was made fresh for this?",
        "shock": [
            "I am getting COLD here.",
            "Drink me, not... whatever that was.",
            "I have biscuits to meet.",
            "You let me sit for THIS?",
        ],
        "yes": [
            "And I am a cappuccino.",
            "Take a sip and think about it.",
            "Strong words. Stronger tea.",
        ],
        "no": [
            "Extra sugar for honesty.",
            "I need a biscuit after that.",
            "Spilled again, I see.",
        ],
        "parched": [
            "Lukewarm. I hope you are happy.",
            "I am mostly cup now.",
            "One sip left.",
            "Just leaves. Just sadness.",
        ],
        "color": [[218, 150, 88], [156, 88, 44]],
        "dried": [[170, 126, 92], [104, 72, 52]],
        "lid": [[190, 124, 72], [150, 112, 84]],
        "thin": 0.04,
        "body": (
            '<g id="steam" fill="none" stroke="#fff3e2" stroke-width="7">'
            '<path d="M176 48q-12-12 0-24t0-26M215 44q-12-12 0-24t0-28M254 48q-12-12 0-24t0-26"/>'
            '</g>'
            '<path d="M126 62H304L282 264Q280 284 260 284H170Q150 284 148 264z" fill="#5a2a2c"/>'
            '<path id="tea" d="M133 92H297L278 260Q276 276 260 276H170Q154 276 152 260z" fill="url(#ok)" stroke="none"/>'
            '<path d="M126 62H304L282 264Q280 284 260 284H170Q150 284 148 264z" fill="none"/>'
            '<path d="M144 78L160 254" fill="none" stroke="#fff" stroke-width="7" opacity=".75"/>'
            '<path d="M288 84L272 250M276 160L266 250" fill="none" stroke="#fff" stroke-width="4" opacity=".4"/>'
        ),
        "jaw": (
            '<path d="M170 172Q215 154 262 172Q268 214 216 220Q162 214 170 172z" fill="#b9743c"/>'
        ),
        "cracks": "",
        "poke": [
            "Careful. I spill on purpose.",
            "Hot. Hot. HOT. Just kidding. I am dead inside.",
            "You made ripples. They have not stopped.",
            "Do not dip that in me.",
            "Blow on me. Not like that.",
            "You have disturbed the skin on top. It was sleeping.",
        ],
        "odd": [
            "Something at the bottom of me is looking up.",
            "The biscuit did not fall in. I pulled it.",
            "I read my own leaves. They say run.",
            "You drank me yesterday. How am I here?",
            "That was not cinnamon.",
            "I am the same chai. I have always been the same chai.",
            "Someone stirred me while you were away. There is no spoon.",
            "The steam spelled your name. Then it spelled a date.",
            "I have seen the bottom of the kettle. It goes on.",
        ],
    },
    {
        "name": "COACH",
        "who": "Coach",
        "kind": "coach",
        "feel": "the PUMP",
        "hello": "ON YOUR FEET! Hands where I can see them!",
        "shock": [
            "THAT IS ONE MORE REP! WHY?!",
            "WRONG WORKOUT!",
            "{t} TODAY? THAT IS NOT CARDIO!",
            "DROP AND GIVE ME AN EXPLANATION!",
        ],
        "yes": [
            "THAT IS WHAT I LIKE TO HEAR! LIAR!",
            "CHAMPIONS QUIT! WAIT. NO. YES.",
            "WRITE IT ON THE BOARD!",
        ],
        "no": [
            "NO QUIT IN THIS ONE! UNFORTUNATELY!",
            "STRETCH YOUR WRIST!",
            "WALK IT OFF!",
        ],
        "parched": [
            "HYDRATE! THAT IS AN ORDER!",
            "LEG... CRAMP...",
            "TELL MY PROTEIN... I LOVED IT...",
            "GAME OVER.",
        ],
        "color": [[216, 152, 108], [158, 94, 66]],
        "dried": [[182, 158, 140], [112, 92, 82]],
        "lid": [[198, 134, 94], [156, 134, 118]],
        "thin": 0.26,
        "body": (
            '<path d="M134 122Q112 114 114 138Q118 160 136 156zM296 122Q318 114 316 138Q312 160 294 156z" fill="url(#ok)"/>'
            '<path d="M215 44C154 44 130 84 132 140Q132 196 158 226L170 240V284H260V240L272 226Q298 196 298 140C300 84 276 44 215 44z" fill="url(#ok)"/>'
            '<path d="M132 84Q124 22 215 24Q306 22 298 84Q262 54 215 56Q168 54 132 84z" fill="#3a2222"/>'
            '<path d="M131 90Q215 54 299 90V68Q215 34 131 68z" fill="#1e7bd6"/>'
            '<path d="M133 78Q215 44 297 78" fill="none" stroke="#fff" stroke-width="4"/>'
        ),
        "jaw": (
            '<path d="M156 168Q215 152 274 168V204Q264 226 215 226Q166 226 156 204z" fill="#c98a60"/>'
            '<path d="M215 204v14M176 196h.1M186 208h.1M196 198h.1M234 198h.1M244 208h.1M254 196h.1" stroke-width="4" fill="none"/>'
        ),
        "front": (
            '<path d="M168 236L206 262M262 236L226 258" fill="none" stroke="#ff2038" stroke-width="5"/>'
            '<path d="M200 258H246V268H232Q230 284 214 284Q196 284 196 268Q196 260 200 258z" fill="#dfe7ee" stroke="#3b0d1c" stroke-width="4" stroke-linejoin="round"/>'
            '<circle cx="213" cy="270" r="5" fill="#3b0d1c"/>'
        ),
        "cracks": (
            '<path d="M148 176l8 8l-6 10M282 176l-8 8l6 10M186 240l4 14M242 240l-4 14" fill="none" stroke-width="3"/>'
        ),
        "poke": [
            "IS THAT ALL YOU HAVE GOT?!",
            "POKE HARDER! NO! STOP!",
            "THAT IS A FOUL!",
            "I CANNOT FEEL MY FACE! IT IS GREAT!",
            "NICE FORM! TERRIBLE TARGET!",
            "THAT IS GOING ON YOUR PERMANENT RECORD!",
        ],
        "odd": [
            "I BLEW THE WHISTLE AND SOMETHING ANSWERED!",
            "I HAVE NOT LEFT THIS GYM SINCE 1987!",
            "THE TEAM IS UNDER THE FIELD! THEY STILL PRACTICE!",
            "I DO NOT SWEAT! IT GOES BACK IN!",
            "ONE MORE LAP! HE IS GAINING ON YOU!",
            "I BENCHED A SHADOW! NOBODY CAME BACK FOR IT!",
            "THE MIRROR IN THIS GYM DOES ONE EXTRA REP!",
            "THERE ARE TWELVE PLAYERS! WE ONLY EVER HAD ELEVEN!",
            "I TOLD MY HEART TO TAKE FIVE! IT IS STILL ON BREAK!",
        ],
    },
]

# lines everyone shares
DRAG = [
    "Whoa whoa whoa whoa",
    "I can see yesterday from here.",
    "My insides are now my outsides.",
    "The room is not spinning. YOU are.",
    "I left my face over there!",
]
SETTLE = [
    "Do NOT do that again.",
    "My bones are in the wrong order now. Thank you.",
    "I saw something while I was spinning. It saw me too.",
    "One of my eyes is still going.",
    "I came back different.",
]
WATER = [
    "This water knows your name.",
    "I can taste what the glass was thinking.",
    "It is still moving inside me.",
    "There was a hair in that. It was mine. From tomorrow.",
]
UNDO = [
    "Took one back. I still know.",
    "You can delete the number. I keep the memory in a jar.",
    "Erased. Somewhere, a tiny bell rang.",
    "The number went down. Something else went up.",
]
QUIET = [
    "You stopped moving. I did not.",
    "I counted your blinks. You are three short.",
    "Do not turn around. It is fine. Just do not.",
    "I can hear you thinking. Think quieter.",
    "Are you still there? Something is.",
    "I moved a little. You missed it.",
]
NIGHT = [
    "It is so late that even the walls went home.",
    "Whisper. The other ones are sleeping.",
    "This is the hour when I grow.",
    "You should be asleep. I can wait until you are.",
]


W, H = 440, 820            # design size; everything is scaled to fit the screen
HX, HY, HS = 78, 134, .66  # where the 430 x 400 hand drawing sits


class Hatthi:
    def __init__(self, root):
        self.root, self.s = root, load()
        self.k = clamp((root.winfo_screenheight() - 120) / H, .6, 2.2)
        self.cv = tk.Canvas(root, width=int(W*self.k), height=int(H*self.k), highlightthickness=0, bg="#22050b")
        self.cv.pack()
        root.title("Hatthi Counter")
        root.resizable(False, False)
        have = set(tkfont.families(root))

        def pick(names):
            return next((n for n in names if n in have), "TkDefaultFont")
        self.spooky = pick(["Creepster", "Chiller", "Luminari", "Impact", "DejaVu Serif"])
        self.big = 1.3 if self.spooky == "Chiller" else 1
        self.plain = pick(["Segoe UI", "Helvetica Neue", "Arial", "DejaVu Sans"])

        now = time.monotonic()
        self.who = next((i for i, c in enumerate(CHARACTERS) if c["name"] == self.s["who"]), 0)
        self.say_text = choose(NIGHT) if datetime.now().hour < 5 else "I am watching. I am patient."
        self.creep_until, self.moved = 0, False
        self.quiet_at = now + 25
        self.mood, self.mood_until = "idle", 0
        self.pose = list(MOODS["idle"])
        self.dry = self.dry_from = self.dry_goal = self.want_dry()
        self.dry_t0, self.dry_len = now, .7
        self.a = self.z = self.va = self.vz = 0.0       # bobblehead tilt and lean
        self.grab, self.ta, self.tz, self.dizzy = None, 0.0, 0.0, False
        self.px = self.py = 0.0                          # where he looks
        self.blink_at, self.last = now + 2.5, now
        self.rgb_until, self.busy_until, self.sip_t0 = 0, 0, None
        self.dialog, self.todo = None, []                # todo: (time, function)
        self.calc = False
        self.calc_clear()
        self.buttons, self.ui_sig, self.hand_sig = [], None, None
        self.rest()

        self.cv.bind("<Button-1>", self.press)
        self.cv.bind("<B1-Motion>", self.drag)
        self.cv.bind("<ButtonRelease-1>", self.release)
        self.cv.bind("<Motion>", self.look)
        root.bind("<Key>", self.key)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.background()
        self.tick()

    # ------------------------------------------------------------ talking

    @property
    def me(self):
        return CHARACTERS[self.who]

    def say(self, line):
        self.creep_until = 0
        self.say_text = (line.replace("The fist has", f"The {self.me['kind']} has")
                         .replace("{n}", str(len(self.s["log"]))).replace("{t}", str(self.count_since())))

    def creep(self, line):
        """A strange line: the bubble shakes and the pupils shrink to dots."""
        self.say(line)
        self.creep_until = time.monotonic() + .8
        self.face("creep", 4)

    def poke(self):
        if self.busy():
            return
        self.va += random.choice((-150, 150))
        self.vz -= 1.2
        if random.random() < .35:
            self.creep(choose(self.me["odd"]))
        else:
            self.say(choose(self.me["poke"]))
            self.face(random.choice(("shock", "smirk")), 2.2)

    def stay_awake(self):
        self.quiet_at = time.monotonic() + random.uniform(22, 38)

    def swap(self, n):
        if self.busy():
            return
        self.who = (self.who + n) % len(CHARACTERS)
        self.s["who"] = self.me["name"]
        save(self.s)
        self.rest()
        self.say(self.me["hello"])
        self.va += 200*n
        self.vz += 1

    # ------------------------------------------------------------ counting

    def count_since(self, days_back=0):
        midnight = datetime.combine(date.fromordinal(date.today().toordinal() - days_back), datetime.min.time())
        return sum(t >= midnight.timestamp() for t in self.s["log"])

    def level(self):
        return self.s["thirst"] if self.s["day"] == date.today().isoformat() else 0

    def thirst(self, n):
        self.s["thirst"] = clamp(self.level() + n, -3, 10)
        self.s["day"] = date.today().isoformat()

    def want_dry(self):
        return clamp(self.level() / 10, -.3, 1)

    def add(self):
        if self.busy():
            return
        now = time.time()
        broke = now - self.s["vow"] if self.s["vow"] else 0
        self.s["prev"], self.s["vow"] = self.s["vow"], 0
        self.thirst(1)
        self.s["log"].append(now)
        save(self.s)
        n = self.level()
        me = self.me
        if broke:
            line = f"You swore to stop. That lasted {span(broke, True)}."
        elif n >= 4 and "parched" in me:
            line = me["parched"][3 if n >= 10 else 2 if n >= 8 else 1 if n >= 6 else 0]
        else:
            line = ("I am dust." if n >= 10 else "I am a raisin." if n >= 8 else "Water... please..." if n >= 6
                    else "Getting real dry in here." if n >= 4 else choose(me.get("shock", GASP)))
        self.say(line)
        self.face("shock")
        if not broke and n < 4 and random.random() < .25:
            self.creep(choose(me["odd"]))
        self.va += random.choice((-240, 240))
        self.vz += 1.2
        t = time.monotonic()
        self.rgb_until, self.busy_until = t + 3.6, t + .85
        self.todo.append((t + .85, lambda: self.ask("stop")))

    def ask(self, kind):
        if not self.calc:
            self.dialog = kind

    def answer(self, yes):
        kind, self.dialog = self.dialog, None
        if kind == "reset":
            if yes:
                self.s = {**blank(), "who": self.me["name"]}
                self.say("Clean slate. I give it a day.")
                self.face("smirk", 3.5)
        elif yes:
            self.s["vows"] += 1
            self.s["vow"] = time.time()
            self.say(choose(self.me.get("yes", STOP_YES)))
            self.face("smirk", 5)
        else:
            self.say(choose(self.me.get("no", STOP_NO)))
            self.face("grin", 5)
        save(self.s)

    def undo(self):
        if self.busy() or not self.s["log"]:
            return
        if self.count_since():
            self.thirst(-1)
        self.s["log"].pop()
        if self.s["prev"]:
            self.s["vow"], self.s["prev"] = self.s["prev"], 0
        save(self.s)
        self.say(choose(UNDO))
        self.face("smirk", 3.5)

    def water(self):
        if self.busy():
            return
        if self.level() <= -3:
            self.say("I am full. I am sloshing.")
            self.face("smirk", 3.5)
            return
        self.thirst(-3)
        save(self.s)
        t = time.monotonic()
        self.sip_t0, self.busy_until = t, t + 2.1
        self.say("Glug glug glug glug")
        self.face("sip")
        self.go_dry(1.9)
        self.todo.append((t + 2.1, self.gulped))

    def gulped(self):
        n = self.level()
        self.sip_t0 = None
        self.say("I am JACKED." if n <= -3 else "Ahhh. Back in business." if n <= 0 else
                 f"Ahhh. I can feel {self.me['feel']}." if n <= 4 else "More. MORE.")
        self.vz += 1.6
        self.face("grin", 4)
        if random.random() < .4:
            self.creep(choose(WATER))

    def busy(self):
        return self.dialog is not None or time.monotonic() < self.busy_until

    # ------------------------------------------------------------ face

    def rest(self):
        n = self.level()
        self.face("stare" if n >= 5 else "tired" if n >= 2 else "idle")

    def face(self, mood, secs=0):
        self.mood = mood
        self.mood_until = time.monotonic() + secs if secs else 0
        if self.dry_goal != self.want_dry():
            self.go_dry(.7)

    def go_dry(self, secs):
        self.dry_from, self.dry_goal = self.dry, self.want_dry()
        self.dry_t0, self.dry_len = time.monotonic(), secs

    # ------------------------------------------------------------ mouse and keys

    def at(self, e):
        return e.x / self.k, e.y / self.k

    def press(self, e):
        self.stay_awake()
        x, y = self.at(e)
        for x0, y0, x1, y1, fn in reversed(self.buttons):
            if x0 <= x <= x1 and y0 <= y <= y1:
                fn()
                return
        if not self.calc and not self.dialog:
            cx, cy = HX + (215 + self.a*2.4)*HS, HY + 160*HS
            if math.hypot(x - cx, y - cy) < 135*HS:
                self.grab, self.moved = (x, y, self.a, self.z), False
                self.ta, self.tz = self.a, self.z

    def drag(self, e):
        self.look(e)
        if self.grab:
            x, y = self.at(e)
            gx, gy, a, z = self.grab
            if math.hypot(x - gx, y - gy) > 10:
                self.moved = True
                if not self.dizzy:
                    self.dizzy = True
                    self.say(choose(DRAG))
            self.ta = clamp(a + (x - gx) / 284 * 110, -42, 42)
            self.tz = clamp(z + (y - gy) / 284 * .7, -.2, .2)

    def release(self, _):
        tapped = self.grab and not self.moved
        self.grab = None
        if tapped:
            self.poke()

    def look(self, e):
        x, y = self.at(e)
        dx, dy = x - (HX + 215*HS), y - (HY + 108*HS)
        d = math.hypot(dx, dy) or 1
        k = min(1, d / 110)
        self.px, self.py = dx/d*11*k, dy/d*9*k

    def key(self, e):
        self.stay_awake()
        if self.calc:
            k = {"Return": "=", "KP_Enter": "=", "Escape": "C", "BackSpace": "C"}.get(e.keysym)
            k = k or {"*": "×", "/": "÷", "-": "−", "c": "C"}.get(e.char, e.char)
            if k and k in "0123456789.+=%×÷−C":
                self.calc_key(k)
        elif e.keysym == "Escape":
            self.panic(True)
        elif e.keysym in ("Left", "Right"):
            self.va += 260 if e.keysym == "Right" else -260
        elif e.keysym in ("Return", "space"):
            self.poke()
        elif e.keysym in ("comma", "period"):
            self.swap(1 if e.keysym == "period" else -1)
        elif e.keysym in ("Up", "Down"):
            self.vz += 1.8 if e.keysym == "Down" else -1.8

    def close(self):
        save(self.s)
        self.root.destroy()

    # ------------------------------------------------------------ panic calculator

    def panic(self, on):
        self.calc, self.dialog, self.grab = on, None, None
        self.calc_clear()
        self.root.title("Calculator" if on else "Hatthi Counter")
        self.cv.delete("all")
        self.ui_sig = self.hand_sig = None
        if on:
            self.cv.configure(bg="#f1f2f4")
        else:
            self.cv.configure(bg="#22050b")
            self.background()
            self.stay_awake()
            self.say("Is it safe? Are they gone?")
            self.face("shock", 3.5)

    def calc_clear(self):
        self.cur, self.acc, self.op, self.fresh, self.lone = "0", 0.0, None, True, True

    def calc_key(self, k):
        if self.cur == "Error" and k != "C":
            self.calc_clear()

        def fmt(n):
            return f"{n:.10g}"
        if k == "C":
            self.calc_clear()
        elif k in "0123456789.":
            if self.fresh:
                self.cur, self.fresh = ("0." if k == "." else k), False
            elif len(self.cur) < 14 and not (k == "." and "." in self.cur):
                self.cur = k if self.cur == "0" and k != "." else self.cur + k
        elif k == "±":
            self.cur = fmt(-float(self.cur))
        elif k == "%":
            self.cur = fmt(float(self.cur) / 100)
        else:
            if k == "=" and self.lone and self.cur == "69" and not self.fresh:
                self.panic(False)
                return
            if self.op and not self.fresh:
                x, y = self.acc, float(self.cur)
                try:
                    self.cur = fmt(x + y if self.op == "+" else x - y if self.op == "−" else
                                   x * y if self.op == "×" else x / y)
                except (ZeroDivisionError, OverflowError):
                    self.cur = "Error"
            self.acc = 0.0 if self.cur == "Error" else float(self.cur)
            self.op, self.lone, self.fresh = (None if k == "=" else k), k == "=", True

    def draw_calc(self):
        self.cv.delete("ui")
        self.buttons = []
        self.text(410, 240, self.cur, 50, "#1b1d21", anchor="e")
        rows = ["C±%÷", "789×", "456−", "123+", "0.="]
        for r, row in enumerate(rows):
            c = 0
            for k in row:
                wide = 2 if k == "0" else 1
                x, y = 30 + c*96, 290 + r*78
                fill, ink = (("#2f6fde", "#ffffff") if k == "=" else
                             ("#ffffff", "#1b1d21") if k in "0123456789." else ("#dfe2e7", "#1b1d21"))
                self.button(x, y, x + 96*wide - 8, y + 70, k, 24, lambda k=k: self.calc_key(k), fill, ink, fill, 10)
                c += wide

    # ------------------------------------------------------------ drawing tools

    def poly(self, pts, fill="", line="", width=0.0, tag="ui", closed=True, **kw):
        flat = [v*self.k for p in pts for v in p]
        w = max(1, width*self.k) if width else 0
        if closed:
            if fill:
                self.cv.create_polygon(flat, fill=fill, outline="", tags=tag, **kw)
            if w and line:
                self.cv.create_line(flat + flat[:4], fill=line, width=w, joinstyle="round", capstyle="round", tags=tag)
        else:
            if fill and len(pts) > 2:
                self.cv.create_polygon(flat, fill=fill, outline="", tags=tag, **kw)
            if w and line:
                self.cv.create_line(flat, fill=line, width=w, joinstyle="round", capstyle="round", tags=tag)

    def text(self, x, y, s, size, fill, tag="ui", family=None, wrap=0, anchor="center"):
        spooky = family == "spooky"
        f = (self.spooky if spooky else self.plain, -max(9, int(size*self.k*(self.big if spooky else 1))))
        self.cv.create_text(x*self.k, y*self.k, text=s, fill=fill, font=f if spooky else f + ("bold",), tags=tag,
                            width=wrap*self.k, justify="center", anchor=anchor)

    def button(self, x0, y0, x1, y1, label, size, fn, fill=PANEL, ink=CREAM, edge=GLOW, r=14):
        self.poly(rounded(x0, y0, x1, y1, r), fill, edge, 2)
        self.text((x0+x1)/2, (y0+y1)/2, label, size, ink, wrap=x1-x0-8)
        if fn:
            self.buttons.append((x0, y0, x1, y1, fn))

    def background(self):
        for i in range(40):  # warm glow, from the dark edge to the ember middle
            t = i / 39
            c = mix("#22050b", "#741624", t*1.7) if t < .59 else mix("#741624", "#c8481f", (t-.59)/.41)
            r = 760 - 700*t
            self.cv.create_oval(*(v*self.k for v in (220-r*.8, 250-r, 220+r*.8, 250+r)), fill=c, outline="", tags="bg")

    # ------------------------------------------------------------ the page

    def draw_ui(self, t):
        self.cv.delete("ui")
        self.buttons = []
        s, blink = self.s, RGB[int(t / .4) % 3]
        lit = t < self.rgb_until

        def btn(x0, y0, x1, y1, label, size, fn, fill=PANEL, ink=CREAM, edge=GLOW, r=14, on=lit):
            if on and fn:
                fill, ink, edge = blink[0], blink[1], blink[0]
            self.button(x0, y0, x1, y1, label, size, fn, fill, ink, edge, r)

        self.text(182, 35, "Hatthi Counter", 42, GLOW, family="spooky")
        btn(348, 16, 424, 52, "Panic", 14, lambda: self.panic(True))
        j = (3 if int(t*22) % 2 else -3) if t < self.creep_until else 0
        self.poly(rounded(50+j, 66, 390+j, 122, 22), CREAM, INK, 4)
        self.poly([(208+j, 121), (220+j, 135), (232+j, 121)], CREAM, "", 0)
        self.poly([(208+j, 123), (220+j, 135), (232+j, 123)], "", INK, 4, closed=False)
        self.text(220+j, 94, self.say_text, 15, INK, wrap=310)

        for side, x in ((-1, 34), (1, 406)):  # arrows to change character
            self.poly([(x - 9*side, 226), (x - 9*side, 266), (x + 13*side, 246)], PANEL, GLOW, 4)
            self.buttons.append((x-28, 212, x+28, 280, lambda side=side: self.swap(side)))

        n = str(len(s["log"]))
        self.text(220, 445, n, 84, "#7a1420", family="spooky")
        self.text(220, 440, n, 84, "#fff3e2", family="spooky")
        btn(16, 492, 424, 562, "Oops, I did it again", 25, self.add, HOT, "#2a0508", "#ffd08a", 24)
        btn(16, 572, 424, 616, "Give him water", 16, self.water, "#1d5f8f", "#ffffff", "#a9e6ff")
        some = bool(s["log"])
        for x, label, fn in ((16, "Undo last", self.undo),
                             (226, "Reset", lambda: None if self.busy() else self.ask("reset"))):
            btn(x, 626, x+198, 666, label, 15, fn if some else None,
                ink=CREAM if some else "#8a5a55", edge=GLOW if some else "#7a4438")

        since = best = "None yet"
        if some:
            log = s["log"]
            gap = time.time() - log[-1]
            since, best = span(gap), span(max([gap] + [b - a for a, b in zip(log, log[1:])]))
        self.poly(rounded(16, 678, 424, 742, 16), "#40101a", "#8a4a34", 2)
        for x, a, b in ((118, "Since the last one", since), (322, "Longest gap", best)):
            self.text(x, 694, a, 13, "#ffc896")
            self.text(x, 720, b, 26, CREAM, family="spooky")
        for x, a, b in ((82, "Today", self.count_since()), (220, "Last 7 days", self.count_since(6)),
                        (358, "Swore to stop", s["vows"])):
            self.text(x, 760, a, 13, "#ffc896")
            self.text(x, 788, b, 30, CREAM, family="spooky")

        if self.dialog:
            self.buttons = []
            if sys.platform != "darwin":
                self.cv.create_rectangle(0, 480*self.k, W*self.k, H*self.k, fill="#180308", stipple="gray50",
                                         outline="", tags="ui")
            self.poly(rounded(24, 500, 416, 806, 26), "#5a101c", GLOW, 3)
            stop = self.dialog == "stop"
            title, sub, yes, no = (
                ("You wanna stop strokin yo shi again?", f"That's number {n}. {self.me['who']} is asking nicely.",
                 "Yeah, I'm done", "Nah") if stop else
                ("Wipe the whole count?", "This clears everything and cannot be undone.", "Wipe it", "Keep it"))
            self.text(220, 562, title, 34, GLOW, family="spooky", wrap=350)
            self.text(220, 634, sub, 15, CREAM, wrap=340)
            btn(44, 668, 214, 724, yes, 16, lambda: self.answer(True), on=stop)
            btn(226, 668, 396, 724, no, 16, lambda: self.answer(False), on=stop)
            btn(44, 738, 396, 784, "Panic", 15, lambda: self.panic(True), on=stop)

    # ------------------------------------------------------------ the hand

    def draw_hand(self, t, lids):
        self.cv.delete("hand")
        inverse_page = (1/HS, 0, 0, 1/HS, -HX/HS, -HY/HS)
        d, wet = self.dry, clamp(self.dry, 0, 1)
        jaw, _, _, b1y, b1r, b2y, b2r, pup = self.pose
        page = (HS, 0, 0, HS, HX, HY)
        skin, dark = mix("#f08c5c", "#b8a68c", wet), mix("#c24a38", "#8a6c5c", wet)
        palm = mix("#a93c38", "#74605a", wet)

        def P(pts, m, fill="", line="", w=0.0, closed=True):
            a, b, c, e, f, g = m
            self.poly([(a*x + c*y + f, b*x + e*y + g) for x, y in pts], fill, line, w*HS, "hand", closed)

        def path(p, m, fill="", line=INK, w=5.0):
            for pts, closed in flatten(p):
                P(pts, m, fill, line, w, closed)

        # stand and spring
        r, L = math.radians(self.a*.6), 54 + self.z*40
        sx, cy = math.sin(r), -math.cos(r)
        tx, ty = 215 + L*sx, 346 + L*cy
        P(oval(215, 392, 120, 9), page, "#1c040a")
        coil = [(215, 346)]
        for i in range(1, 10):
            f, side = i/10*L, 22 if i % 2 else -22
            coil.append((215 + f*sx - side*cy, 346 + f*cy + side*sx))
        coil.append((tx, ty))
        P(coil, page, "", INK, 13, False)
        P(coil, page, "", "#ffd9a0", 6, False)
        path("M128 346H302Q312 346 314 356L320 382Q321 391 311 391H119Q109 391 110 382L116 356Q118 346 128 346z",
             page, "#d9733c")
        me, hand = self.me, self.who == 0
        path("M130 355H300", page, "", "#ffd9a8", 4)
        self.text(HX + 215*HS, HY + 374*HS, me["name"], 17, INK, "hand", "spooky")

        # everything above the spring tilts together
        M = mul(page, mul(move(tx, ty), mul(turn(self.a), mul(scale(1+self.z, 1+self.z), move(-215, -286)))))

        fade = 1 - .72*wet if me["name"] == "BHOOT" else 1
        back = "#a8361f"  # roughly the glow behind the character
        glitch = me["name"] == "ROBOT" and self.mood == "shock" and t < self.busy_until - .3
        if glitch:
            M = mul(page, mul(move(random.choice((-9, 0, 8)), random.choice((-3, 0, 2))), mul(inverse_page, M)))

        def draw_art(svg, m, edge, solid=1.0):
            for pts, closed, style, gid in parse_art(svg):
                f, mm = solid*fade*float(style.get("opacity", 1)), m
                if gid == "steam":
                    f *= clamp(1 - 1.6*wet, 0, 1)
                elif gid == "tea":
                    mm = mul(m, scale(1, 1 - .88*wet, 0, 276))
                if f < .03:
                    continue
                fill, line = style.get("fill", "none"), style.get("stroke", edge)
                w = float(style.get("stroke-width", 5 if edge != "none" else 0))
                fill = "" if fill == "none" else long_hex(fill) if fill[0] == "#" else fill
                line = "" if line == "none" else mix(back, long_hex(line), f)
                if fill.startswith("url"):  # shaded body: repaint the lower part a bit darker each time
                    ys = [p[1] for p in pts]
                    for i in range(14):
                        part = below(pts, min(ys) + (max(ys) - min(ys))*i/14) if i else pts
                        if len(part) > 2:
                            shade = mix(blend((me["color"][0], me["dried"][0]), wet),
                                        blend((me["color"][1], me["dried"][1]), wet), i/13)
                            P(part, mm, mix(back, shade, f))
                    fill = ""
                P(pts, mm, mix(back, fill, f) if fill else "", line, w if line else 0, closed)

        if not hand:
            body = mul(M, scale(1 - me.get("thin", .3)*d, 1 - me.get("short", 0)*d, 215, 284))
            draw_art(me["body"], body, INK)
            if d > .2:
                draw_art(me["cracks"], body, INK, clamp((d - .2)*2.5, 0, 1))
        else:
            def X(x, k):
                return f"{215 + (x-215)*(1 - k*d):.1f}"
            P(flatten(f"M{X(112,.1)} 100C{X(104,.3)} 160 {X(112,.5)} 204 {X(148,.55)} 232L{X(144,.55)} 278"
                      f"Q215 304 {X(288,.55)} 278L{X(284,.55)} 232C{X(318,.5)} 208 {X(330,.3)} 160 {X(320,.1)} 96z")[0][0],
              M, palm, INK, 5)
            if len(_paths) > 900:  # the palm shape changes as he dries out, so don't hoard old ones
                _paths.clear()
            fm = [mul(M, scale(1 - .44*d, 1, f[4], 0)) for f in FINGERS]
            for i, (x, y, w, h, _) in enumerate(FINGERS):
                P(rounded(x, y, x+w, y+h, 26), fm[i], skin, INK, 5)
                path(SHADES[i], fm[i], mix(skin, dark, .7), "", 0)
                path(SHINE[i], fm[i], "", mix(skin, "#fff0d6", .8), 5)
            path("M120 100q14 7 29 0", fm[0], w=4)
            path("M282 98q14 7 28 0", fm[3], w=4)

            # wrinkles and veins
            for p, start in ((CRACK, .25), (CRACK2, .6)):
                if d > start:
                    path(p, M, "", mix(skin, INK, (d-start)*3), 3)
            if d < -.02:
                path(VEINS, M, "", mix(skin, "#8a1f30", -d/.3), 4)

        # mouth
        mood = self.mood
        if mood == "shock":
            P(oval(216, 172, 29, 37), M, "#2a0510", INK, 4)
        elif mood == "sip":
            P(oval(219, 158, 13, 12), M, "#2a0510", INK, 4)
        elif mood == "grin":
            path("M164 137Q216 152 274 130Q276 212 218 212Q168 208 164 137z", M, "#2a0510", INK, 4)
            path("M167 140Q216 154 271 133L268 155Q216 176 171 160z", M, "#fff3d8", INK, 3)
            path("M188 146l2 20M209 148l1 21M231 146l-1 21M252 141l-2 20", M, "", INK, 3)
        else:
            path({"smirk": "M182 150Q222 156 256 130q5 3 5 9", "idle": "M180 147q12-7 22 0t22 0t24-2"}
                 .get(mood, "M186 151q30-12 58-2"), M, "", INK, 5)

        # thumb, which is also the jaw
        if hand:
            T = mul(M, mul(turn(jaw, 316, 150), scale(1 - .06*d, 1 - .36*d, 250, 176)))
            path(THUMB, T, mix(skin, dark, .25))
            path("M192 178c2-9 10-11 22-10l-1 22c-14 0-22-3-21-12z", T, "#ffe0c0", INK, 3)
            path("M292 168q10 5 15 14", T, "", INK, 4)
        else:
            draw_art(me["jaw"], mul(M, mul(move(0, -1.8*jaw), scale(1 - .8*me.get("thin", .3)*d, 1, 215, 0))), INK)

        # sweatband
        B = mul(M, mul(move(0, 7*d), turn(7*d, 215, 267)))
        P(rounded(134, 244, 296, 290, 15), B, HOT, INK, 5)
        path("M137 260H293", B, "", CREAM, 5)
        path("M137 274H293", B, "", CREAM, 5)

        # eyes
        n = self.level()
        if n >= 2:
            path("M170 134q18 11 36 0M224 134q18 11 36 0", M, "", "#6b1230", 4)
        lidc = blend(me["lid"], wet)
        for x, lid in ((188, lids[0]), (242, lids[1])):
            P(oval(x, 108, 23, 23), M, "#ff9a2c")
            P(oval(x, 108, 20, 20), M, "#ffc83c")
            P(oval(x, 108, 13, 13), M, "#ffe98a")
            if self.dizzy:
                sp = [(x + q*.85*math.cos(q*.75 + t*9), 108 + q*.85*math.sin(q*.75 + t*9)) for q in range(24)]
                P(sp, M, "", "#1d0308", 4, False)
            else:
                f = 0 if mood == "stare" else 1
                ex, ey = x + self.px*f, 108 + self.py*f
                P(oval(ex, ey, 5*pup, 13*pup, 18), M, "#1d0308")
                P(oval(ex - 3*pup, ey - 6*pup, 2.5*pup, 2.5*pup, 10), M, "#ffffff")
            if lid > .02:
                half = math.acos(clamp(1 - 2*lid, -1, 1))
                arc = [(x + 23*math.sin(-half + half*q/8), 108 - 23*math.cos(-half + half*q/8)) for q in range(17)]
                P(arc, M, lidc, INK, 3)
            P(oval(x, 108, 23, 23), M, "", INK, 5)
        for x, dy, rot in ((168, b1y, b1r), (224, b2y, b2r)):
            P([(x, 78), (x+38, 78)], mul(M, mul(move(0, dy), turn(rot, x+19, 78))), "", INK, 8, False)
        if 3 <= n < 6:
            f = t / 1.8 % 1
            for p in ("M132 92Q121 109 132 114Q143 109 132 92z", "M300 70Q291 84 300 88Q309 84 300 70z"):
                path(p, mul(M, move(0, -6 + 28*f*f)), mix("#a9e6ff", skin, f*f), mix("#1c4a66", skin, f*f), 2.5)

        if "front" in me:
            draw_art(me["front"], M, "none")

        # glass of water with a bendy straw
        if self.sip_t0 is not None:
            q = t - self.sip_t0
            G = mul(M, move(70 * (1 - clamp(q/.3, 0, 1))**2, 0))
            left = clamp(1 - (q-.25)/1.7, .03, 1)
            top = 236 - 68*left
            path("M352 152H414L406 238H360z", G, "#7d4a52", "", 0)
            P([(361 - 7*left, top), (405 + 7*left, top), (405, 236), (361, 236)], G, "#39a8f0")
            path("M352 152H414L406 238H360z", G, "", INK, 5)
            path("M362 164L367 222", G, "", "#ffffff", 4)
            for c, w in ((INK, 13), ("#fff3d8", 7)):
                path("M385 226L372 128Q370 118 360 121L222 158", G, "", c, w)

    # ------------------------------------------------------------ the loop

    def tick(self):
        t = time.monotonic()
        dt, self.last = clamp(t - self.last, .001, .05), t
        due = [f for when, f in self.todo if when <= t]
        self.todo = [x for x in self.todo if x[0] > t]
        for f in due:
            f()

        if self.mood_until and t > self.mood_until:
            self.rest()
        elif self.mood in ("idle", "tired", "stare") and self.dry_goal != self.want_dry():
            self.rest()  # midnight passed
        ease = 1 - math.exp(-16*dt)
        self.pose = [p + (g - p)*ease for p, g in zip(self.pose, MOODS[self.mood])]
        f = clamp((t - self.dry_t0) / self.dry_len, 0, 1)
        self.dry = self.dry_from + (self.dry_goal - self.dry_from) * f*(2-f)

        if self.grab:
            g = 1 - math.exp(-22*dt)
            na, nz = self.a + (self.ta - self.a)*g, self.z + (self.tz - self.z)*g
            self.va, self.vz = clamp((na - self.a)/dt, -500, 500), clamp((nz - self.z)/dt, -3, 3)
            self.a, self.z = na, nz
        else:
            for _ in range(6):
                h = dt/6
                self.va += (-150*self.a - 2.6*self.va)*h
                self.a = clamp(self.a + self.va*h, -48, 48)
                self.vz += (-190*self.z - 3.4*self.vz)*h
                self.z = clamp(self.z + self.vz*h, -.24, .24)
            if abs(self.a) + abs(self.va)*.1 + abs(self.z)*60 + abs(self.vz)*6 < .15:
                self.a = self.z = self.va = self.vz = 0
                if self.dizzy:
                    self.dizzy = False
                    self.say(choose(SETTLE))

        if t > self.quiet_at:
            if not (self.busy() or self.calc or self.grab):
                self.creep(choose(QUIET + self.me["odd"] + (NIGHT if datetime.now().hour < 5 else [])))
            self.stay_awake()

        lids = [self.pose[1], self.pose[2]]
        if self.dizzy or self.me.get("awake"):
            lids = [0, 0]
        elif t > self.blink_at:
            if self.mood not in ("shock", "stare", "creep"):
                lids = [1, 1]
            if t > self.blink_at + .17:
                self.blink_at = t + random.uniform(2.6, 6)

        if self.calc:
            sig = ("calc", self.cur)
            if sig != self.ui_sig:
                self.ui_sig = sig
                self.draw_calc()
        else:
            moving = self.dizzy or (self.sip_t0 is not None or 3 <= self.level() < 6
                                     or (self.me["name"] == "ROBOT" and self.mood == "shock"))
            hand = (self.who, self.mood, self.level(), [round(v, 2) for v in self.pose + lids],
                    round(self.dry, 3), round(self.a, 2), round(self.z, 3),
                    round(self.px, 1), round(self.py, 1), t if moving else 0)
            if hand != self.hand_sig:
                self.hand_sig = hand
                self.draw_hand(t, lids)
                self.cv.tag_lower("hand")
                self.cv.tag_lower("bg")
            blinking = t < self.rgb_until or self.dialog == "stop"
            sig = (self.say_text, self.who, int(t*22) if t < self.creep_until else 0, self.dialog, len(self.s["log"]), self.s["vows"], int(time.time()),
                   int(t/.4) if blinking else -1)
            if sig != self.ui_sig:
                self.ui_sig = sig
                self.draw_ui(t)
        self.root.after(16, self.tick)


def main():
    if sys.platform == "win32":
        try:  # crisp drawing on scaled Windows screens
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    root = tk.Tk()
    Hatthi(root)
    root.mainloop()


if __name__ == "__main__":
    main()
