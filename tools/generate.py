"""Generates the Calendar Card plugin's manifest and card template.

    python tools/generate.py

The Java code publishes every event as data.cal, soonest first. Everything a
card setting changes is worked out here in the template, so the card editor's
preview follows each setting at once. An event leaves the list the minute it
ends (the template reads `now`, so the card redraws each minute), unless it
ended today: then it stays, faded, until midnight ("Keep today's ended events").
A day with nothing left has no row at all.
"""
import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parents[1]
VERSION = "0.2.0"

DAY = "'yyyy-MM-dd'"
SIZE = "clamp(config.size ?? 18, 10, 48)"
DETAIL = "round(size * 0.78)"
# Monday to Sunday, distinct at a glance and dark enough for white text.
WEEKDAYS = ["#1e66c9", "#b3541e", "#2e7d4f", "#7b3fb5", "#c2255c", "#0b7285", "#8a6d00"]

# An event already going on counts as today.
shown_day = lambda e: f"date(max({e}.start, now.ms), {DAY})"

root_let = {
    "size": f"={SIZE}",
    "detail": f"={DETAIL}",
    "layout": "=config.layout ?? 'agenda'",
    "style": "=config.row_style ?? 'tint'",
    "today": f"=date(now.ms, {DAY})",
    "tomorrow": f"=date(now.ms + 86400000, {DAY})",
    # The card's own calendars, else the ones the kiosk shows.
    "source": "=len(config.calendars ?? []) > 0 ? config.calendars : filter(calendars ?? [], c => !c.hidden)",
    # Midnight after the last day. A minute less, as `now` is read to the minute.
    "midnight": "=now.ms - (now.hour * 60 + now.minute) * 60000",
    "until": "=now.ms - (now.hour * 60 + now.minute + 1) * 60000 + clamp(config.days ?? 7, 1, 60) * 86400000",
    "rows": ("=slice(filter(data.cal.events ?? [], e => (e.end > now.ms || ((config.keep_past ?? true) && !e.all_day && e.end > midnight))"
             " && e.start < until"
             " && any(source, c => c.entity == e.cal)), 0, clamp(config.events ?? 4, 1, 20))"),
    "failed": "=filter(source, c => contains(data.cal.errors ?? [], c.entity))",
}

row_let = {
    "day": f"={shown_day('item')}",
    # Ended earlier today, and kept: drawn faded.
    "done": "=item.end <= now.ms",
    "first": f"=index == 0 || {shown_day('rows[index - 1]')} != day",
    "calendar": "=find(source, c => c.entity == item.cal)",
    "kiosk_calendar": "=find(calendars ?? [], c => c.entity == item.cal)",
    "rule": ("=find(config.rules ?? [], r => len(r.text ?? '') > 0"
             " && contains(lower(item.title + ' ' + item.location), lower(r.text)))"),
    # A color left alone in a list row can read as empty or as white.
    "own": "=(len(calendar.color ?? '') > 0 && lower(calendar.color) != '#ffffff') ? calendar.color : (kiosk_calendar.color ?? skin.primary)",
    "by_day": f"={json.dumps(WEEKDAYS)}[(day == today ? now.weekday : item.weekday) - 1]",
    "color": ("=(len(rule.color ?? '') > 0 && lower(rule.color) != '#ffffff') ? rule.color"
              " : (config.color_by == 'day' ? by_day : own)"),
    "ink": ("=done ? alpha(config.text_color ?? skin.text, 0.45)"
            " : (config.text_color ?? (style == 'solid' ? '#ffffff' : skin.text))"),
    "soft": ("=done ? alpha(config.text_color ?? skin.muted, 0.6)"
             " : (config.text_color ?? (style == 'solid' ? '#ffffff' : skin.muted))"),
    "last": f"=date(item.end - 1, {DAY})",
    "when": ("=item.all_day ? (last != day ? 'Until ' + date(item.end - 1, 'EEE, MMM d') : 'All day')"
             " : (item.start <= now.ms && !done ? 'Now until ' + (last != day ? date(item.end, 'EEE') + ' ' : '') + time(item.end)"
             " : time(item.start) + ((config.show_end ?? true) && item.end > item.start"
             " ? ' – ' + (last != day ? date(item.end, 'EEE') + ' ' : '') + time(item.end) : ''))"),
    "where": "=(config.show_location ?? true) ? item.location : ''",
    "whose": ("=(config.show_calendar ?? false) ? (len(calendar.label ?? '') > 0 ? calendar.label"
              " : (kiosk_calendar.name ?? name(item.cal) ?? '')) : ''"),
    "info": "=when + (len(where) > 0 ? ' · ' + where : '') + (len(whose) > 0 ? ' · ' + whose : '')",
}

TITLE_WEIGHT = "=rule.bold == true ? 'bold' : (config.weight ?? 'bold')"
INFO_WEIGHT = "=(config.bold_details ?? false) ? 'bold' : 'medium'"

date_badge = {
    "type": "column", "width": "=round(size * 2.6)", "align": "center", "gap": 2,
    "children": [
        {"type": "text", "visible": "=first", "text": "=upper(date(max(item.start, now.ms), 'EEE'))",
         "size": "=round(size * 0.68)", "weight": "bold", "max_lines": 1,
         "color": "=day == today ? skin.primary : skin.muted"},
        {"type": "box", "visible": "=first", "radius": 8, "padding": [2, 7],
         "fill": "=day == today ? alpha(skin.primary, 0.18) : alpha(skin.primary, 0)",
         "child": {"type": "text", "text": "=date(max(item.start, now.ms), 'd')", "size": "=size", "weight": "bold",
                   "max_lines": 1, "color": "=day == today ? skin.primary : skin.text"}},
    ],
}
# The template has no box width on a column, so the badge sits in a box that has one.
date_badge = {"type": "box", "width": date_badge.pop("width"), "visible": "=layout == 'agenda'", "child": date_badge}

event_box = {
    "type": "box", "flex": 1, "radius": 10, "clip": True,
    "padding": "=style == 'bar' ? 2 : 8",
    "fill": ("=style == 'solid' ? (done ? alpha(color, 0.3) : color)"
             " : (style == 'tint' ? alpha(color, clamp(config.strength ?? 25, 5, 80) / 100 * (done ? 0.35 : 1))"
             " : alpha(color, 0))"),
    "child": {
        "type": "row", "gap": 10, "align": "center",
        "children": [
            {"type": "box", "visible": "=style != 'solid'", "width": 5, "radius": 3, "fill": "=done ? alpha(color, 0.35) : color",
             "height": "=layout == 'compact' ? round(size * 1.3) : round(size * 1.3 + detail * 1.3)"},
            {"type": "text", "visible": "=layout == 'compact'", "max_lines": 1, "size": "=detail", "weight": "bold",
             "color": "=ink", "text": "=day == today ? 'Today' : (day == tomorrow ? 'Tmrw' : date(item.start, 'EEE d'))"},
            {"type": "column", "flex": 1, "align": "start", "gap": 1, "children": [
                {"type": "text", "text": "=item.title", "size": "=size", "weight": TITLE_WEIGHT,
                 "color": "=ink", "max_lines": 1},
                {"type": "text", "visible": "=layout != 'compact'", "text": "=info", "size": "=detail",
                 "weight": INFO_WEIGHT, "color": "=soft", "max_lines": 1},
            ]},
            {"type": "text", "visible": "=layout == 'compact'", "text": "=when", "size": "=detail",
             "weight": INFO_WEIGHT, "color": "=soft", "max_lines": 1},
        ],
    },
}

template = {
    "type": "box", "padding": 10, "let": root_let,
    "child": {
        "type": "column", "align": "stretch", "gap": 6,
        "children": [
            {"type": "text", "visible": "=len(config.title ?? '') > 0", "text": "=config.title", "size": "=size",
             "weight": "bold", "color": "skin.text", "max_lines": 1},
            {"type": "text", "visible": "=len(rows) == 0 && len(failed) == 0", "size": "=detail", "color": "skin.muted",
             "max_lines": 2, "align": "center",
             "text": ("=data.cal == null ? 'Loading…' : (len(source) == 0 ? 'Add a calendar in this card\\'s settings'"
                      " : (any(source, c => !contains(data.cal.loaded ?? [], c.entity))"
                      " ? 'Loading… a calendar you just added shows once you save' : (config.empty_text ?? 'Nothing coming up')))")},
            {"type": "repeat", "items": "=rows", "gap": 6, "template": {
                "type": "column", "align": "stretch", "gap": 4, "let": row_let,
                "children": [
                    {"type": "text", "visible": "=layout == 'upnext' && first", "size": "=round(size * 0.72)",
                     "weight": "bold", "max_lines": 1, "color": "=day == today ? skin.primary : skin.muted",
                     "text": ("=day == today ? 'TODAY' : (day == tomorrow ? 'TOMORROW'"
                              " : upper(date(item.start, 'EEEE, MMM d')))")},
                    {"type": "row", "gap": 8, "align": "center", "children": [date_badge, event_box]},
                ],
            }},
            {"type": "text", "visible": "=len(failed) > 0", "size": "=detail", "color": "red", "max_lines": 2,
             "text": "='Can\\'t read ' + join(map(failed, c => c.entity), ', ')"},
        ],
    },
}

select = lambda key, name, default, *options: {
    "key": key, "type": "select", "name": name, "default": default,
    "options": [{"value": v, "label": l} for v, l in options]}
number = lambda key, name, default, lo, hi, step=1: {
    "key": key, "type": "number", "name": name, "min": lo, "max": hi, "step": step, "default": default}
switch = lambda key, name, default: {"key": key, "type": "switch", "name": name, "default": default}

manifest = {
    "schemaVersion": 1,
    "apiVersion": 1,
    "id": "ks-calendar-card",
    "name": "Calendar Card",
    "version": VERSION,
    "minAndroidSdk": 26,
    "minAppVersion": "2026.12.22",
    "entryClass": "io.github.elderhvacman.calendarcard.CalendarCard",
    "description": ("Upcoming events from one or more Home Assistant calendars in color coded rows, by calendar, "
                    "weekday or words in the title. Today's ended events stay, faded, until midnight; empty days leave the card."),
    "author": "Elder-HVAC-Man",
    "license": "MIT",
    "icon": "icon.png",
    "capabilities": ["dashboard.card", "host.read", "ha"],
    "settings": [],
    "commands": [],
    "dashboard": {"cards": [{
        "key": "calendar",
        "name": "Color Calendar",
        "description": "Upcoming events in color coded rows. Today's ended events stay faded; empty days are left out.",
        "icon": "mdi:calendar-text",
        "group": "information",
        "template": "cards/calendar.json",
        "size": {"columns": 12, "rows": "auto"},
        "settings": [
            {"key": "calendars", "type": "list", "name": "Calendars (none: the kiosk's own)", "addTitle": "Add calendar",
             "maxItems": 16, "row": {"title": "entity", "subtitle": "label"}, "fields": [
                 {"key": "entity", "type": "entity", "title": "Calendar", "domains": ["calendar"], "required": True},
                 {"key": "color", "type": "color", "title": "Color (white: the kiosk's color)"},
                 {"key": "label", "type": "string", "title": "Name"}]},
            {"key": "rules", "type": "list", "name": "Colors by word", "addTitle": "Add word", "maxItems": 24,
             "row": {"title": "text"}, "fields": [
                 {"key": "text", "type": "string", "title": "Word in the title or location", "required": True},
                 {"key": "color", "type": "color", "title": "Color (white: no change)"},
                 {"key": "bold", "type": "boolean", "title": "Always bold"}]},
            select("color_by", "Color the other rows by", "calendar", ("calendar", "Calendar"), ("day", "Day of the week")),
            select("layout", "Layout", "agenda", ("agenda", "Agenda (date at the left)"),
                   ("upnext", "Up next (day headings)"), ("compact", "Compact (one line each)")),
            select("row_style", "Row style", "tint", ("bar", "Color bar only"), ("tint", "Tinted row"), ("solid", "Solid row")),
            number("strength", "Tint strength (%)", 25, 5, 80, 5),
            number("days", "Days ahead", 7, 1, 60),
            number("events", "Most events", 4, 1, 20),
            number("size", "Text size", 18, 10, 48),
            select("weight", "Title weight", "bold", ("medium", "Normal"), ("semibold", "Semibold"), ("bold", "Bold")),
            switch("bold_details", "Bold time and location", False),
            {"key": "text_color", "type": "color", "name": "Text color"},
            switch("keep_past", "Keep today's ended events (faded)", True),
            switch("show_end", "Show the end time", True),
            switch("show_location", "Show the location", True),
            switch("show_calendar", "Show the calendar's name", False),
            {"key": "title", "type": "text", "name": "Title"},
            {"key": "empty_text", "type": "text", "name": "Text when nothing is coming up", "default": "Nothing coming up"},
        ],
    }]},
}

(OUT / "assets/cards").mkdir(parents=True, exist_ok=True)
for path, value in (("assets/cards/calendar.json", template), ("kiosk-satellite-plugin.json", manifest)):
    (OUT / path).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
card = manifest["dashboard"]["cards"][0]
assert len(card["name"]) <= 40 and len(card["description"]) <= 120, len(card["description"])
assert len(card["settings"]) <= 24
for s in card["settings"]:
    assert len(s["name"]) <= 40, s
print("template bytes:", len(json.dumps(template)))
