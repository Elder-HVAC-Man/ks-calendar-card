"""Draws the card's template as HTML, close to what Kiosk Satellite draws, for
the tests (the text of each row) and for a preview page:

    python tools/render.py preview.html
"""
import datetime as dt
import html
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import expr_port as ep  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / "kiosk-satellite-plugin.json").read_text(encoding="utf-8"))
TEMPLATE = json.loads((ROOT / "assets/cards/calendar.json").read_text(encoding="utf-8"))
DEFAULTS = {s["key"]: s["default"] for s in MANIFEST["dashboard"]["cards"][0]["settings"] if "default" in s}
SKIN = {"text": "#1c1b1f", "muted": "#6b6a70", "primary": "#1a73e8", "card": "#ffffff"}


class Scope(ep.Scope):
    def __init__(self, now, config, data, calendars):
        super().__init__(now, {**DEFAULTS, **config}, False)
        self.data, self.calendars = data, calendars

    def name(self, n):
        if n == "now":
            t = self.now
            return {"ms": int(t.timestamp() * 1000), "hour": t.hour, "minute": t.minute, "weekday": t.isoweekday()}
        return {"data": self.data, "calendars": self.calendars, "skin": SKIN, "config": self.config}.get(n)

    def call(self, fn, a):
        when = lambda v: dt.datetime.fromtimestamp(ep.to_num(v) / 1000)
        items = a[0] if a and isinstance(a[0], list) else []
        if fn == "date":
            return ep.dart_format(when(a[0]), a[1], False)
        if fn == "time":
            return ep.dart_format(when(a[0]), "h:mm a", False)
        if fn == "filter":
            return [x for x in items if ep.truthy(a[1](x))]
        if fn == "find":
            return next((x for x in items if ep.truthy(a[1](x))), None)
        if fn == "any":
            return any(ep.truthy(a[1](x)) for x in items)
        if fn == "map":
            return [a[1](x) for x in items]
        if fn == "slice":
            return a[0][int(a[1]):int(a[2])] if isinstance(a[0], (list, str)) else None
        if fn == "join":
            return a[1].join(map(ep.to_text, items))
        if fn == "contains":
            return a[1] in a[0] if isinstance(a[0], list) else ep.to_text(a[1]) in ep.to_text(a[0])
        if fn == "upper":
            return ep.to_text(a[0]).upper()
        if fn == "round":
            return int(ep.to_num(a[0]) + 0.5)
        if fn == "name":
            return a[0]
        if fn == "alpha":
            c = a[0].lstrip("#")
            return "rgba(%d,%d,%d,%s)" % (*(int(c[i:i + 2], 16) for i in (0, 2, 4)), a[1])
        return super().call(fn, a)


def draw(block, scope, texts, inside=""):
    v = lambda k, d=None: ep.evaluate(block[k], scope) if k in block else d
    if "let" in block:
        names = {}
        scope = ep.Locals(scope, names)
        for key, raw in block["let"].items():
            names[key] = ep.evaluate(raw, scope)
    if "visible" in block and not ep.truthy(v("visible")):
        return ""
    css = ["box-sizing:border-box"]
    if "flex" in block:
        css.append("flex:1;min-width:0")
    if "width" in block:
        css.append(f"width:{v('width')}px;flex:none")
    if "height" in block:
        css.append(f"height:{v('height')}px")
    kind, body = block["type"], ""
    if kind == "text":
        text = ep.to_text(v("text"))
        texts.append(text)
        weight = {"medium": 500, "semibold": 600, "bold": 700}[v("weight", "medium")]
        color = {"skin.text": SKIN["text"], "skin.muted": SKIN["muted"]}.get(v("color"), v("color"))
        css.append(f"font-size:{v('size')}px;font-weight:{weight};color:{color};line-height:1.25;white-space:nowrap;"
                   f"overflow:hidden;text-overflow:ellipsis;max-width:100%;text-align:{v('align', 'start')}")
        body = html.escape(text)
    elif kind == "box":
        pad = v("padding", 0)
        pad = pad if isinstance(pad, list) else [pad]
        css.append("padding:" + " ".join(f"{p}px" for p in pad) + f";border-radius:{v('radius', 0)}px;background:{v('fill', 'none')}")
        body = draw(block["child"], scope, texts) if "child" in block else ""
    elif kind in ("row", "column"):
        align = {"start": "flex-start", "stretch": "stretch"}.get(v("align"), "center")
        css.append(f"display:flex;flex-direction:{kind};gap:{v('gap', 0)}px;align-items:{align}")
        body = "".join(draw(c, scope, texts) for c in block["children"])
    elif kind == "repeat":
        css.append(f"display:flex;flex-direction:column;gap:{v('gap', 0)}px")
        for index, item in enumerate(v("items") or []):
            body += draw(block["template"], ep.Locals(scope, {"item": item, "index": index}), texts)
    else:
        raise ValueError(kind)
    return f'<div style="{";".join(css)}">{body}</div>'


def render(now, events, config=None, calendars=None, data=True, errors=(), loaded=None):
    """(HTML, texts drawn). Events: (calendar, title, start, end, all_day, location)."""
    if calendars is None:
        calendars = [{"entity": "calendar.home", "name": "Home", "color": "#2f7f79", "hidden": False}]
    ms = lambda t: int(t.timestamp() * 1000)
    rows = sorted(({"cal": c, "title": t, "location": where, "start": ms(a), "end": ms(b), "all_day": whole,
                    "weekday": a.isoweekday()} for c, t, a, b, whole, where in events), key=lambda e: e["start"])
    cal = {"events": rows, "loaded": loaded or ["calendar.home", "calendar.work"], "errors": list(errors)}
    texts = []
    out = draw(TEMPLATE, Scope(now, config or {}, {"cal": cal} if data else {}, calendars), texts)
    return out, texts


if __name__ == "__main__":
    D = dt.datetime
    now = D(2026, 12, 17, 13, 3)
    events = [
        ("calendar.home", "Dentist (already over)", D(2026, 12, 17, 9), D(2026, 12, 17, 10), False, ""),
        ("calendar.home", "Car payment - $250", D(2026, 12, 19), D(2026, 12, 20), True, ""),
        ("calendar.home", "Beach vacation", D(2026, 12, 21), D(2026, 12, 24), True, "Seaside Inn"),
        ("calendar.work", "Furnace check", D(2026, 12, 21, 14), D(2026, 12, 21, 15, 30), False, "Elm St"),
    ]
    cals = [{"entity": "calendar.home"}, {"entity": "calendar.work", "color": "#7b3fb5"}]
    rules = [{"text": "payment", "color": "#c62828"}, {"text": "vacation", "color": "#ef6c00"}]
    looks = [("Agenda, tinted (default)", {}), ("Agenda, solid + color by word", {"row_style": "solid", "rules": rules}),
             ("Agenda, by weekday, bold details", {"color_by": "day", "bold_details": True, "strength": 35}),
             ("Agenda, bar only, normal weight", {"row_style": "bar", "weight": "medium"}),
             ("Up next, tinted + color by word", {"layout": "upnext", "rules": rules}),
             ("Compact, solid", {"layout": "compact", "row_style": "solid", "rules": rules})]
    page = "".join(f'<div><p>{name}</p><div class=card>{render(now, events, {"calendars": cals, **c})[0]}</div></div>' for name, c in looks)
    pathlib.Path(sys.argv[1]).write_text(
        "<!DOCTYPE html><meta charset=utf-8><title>Calendar Card preview</title><style>body{font-family:Roboto,Arial;background:#e8e6e1;"
        "display:grid;grid-template-columns:repeat(2,460px);gap:8px 24px;padding:12px;margin:0}p{margin:4px;font-size:13px}"
        f".card{{background:#fff;border-radius:16px}}</style>{page}", encoding="utf-8")
