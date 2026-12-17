# Calendar Card

A Kiosk Satellite native-dashboard card for the coming events of one or more Home
Assistant calendars, in color coded rows. An event that ended today stays on the card,
faded, until midnight (or leaves the minute it ends, with **Keep today's ended events** off),
and a day with nothing left has no row, so there is no "Nothing else today".

Needs Kiosk Satellite 2026.12.22 or later and Android 8. Add it with **Add card > Color Calendar**.

## Settings

| Setting | Default |
| --- | --- |
| Calendars | None: the ones under the kiosk's **Settings > Calendar**. Each added calendar has a color and a name of its own |
| Colors by word | None. Rows whose title or location has the word take its color, and can always be bold. The first match wins |
| Color the other rows by | Calendar, or Day of the week |
| Layout | Agenda (date at the left), Up next (day headings) or Compact (one line each) |
| Row style | Tinted row, Solid row or Color bar only |
| Tint strength (%) | 25 |
| Days ahead | 7, today included (1 to 60) |
| Most events | 4 (1 to 20) |
| Text size | 18 (10 to 48). Times and dates follow it |
| Title weight | Bold |
| Bold time and location | Off |
| Text color | The skin's, or white on solid rows |
| Keep today's ended events (faded) | On |
| Show the end time, Show the location | On |
| Show the calendar's name | Off |
| Title | None |
| Text when nothing is coming up | `Nothing coming up` |

White as a list row's color means "not set". The card is as tall as its rows
(**Size > Fit to content**). To open the kiosk's calendar with a tap, set the card's
**Tap** action to Navigate, `ks://calendar`.

## What the code does

It asks Home Assistant for events with `calendar.get_events`, through the kiosk's own
connection, from midnight on, when a calendar changes and every five minutes. It only reads, changes
nothing in Home Assistant and contacts nothing else.

## Development

Edit `tools/generate.py`, not the JSON.

```sh
python tools/generate.py   # writes the manifest and assets/cards/calendar.json
python tools/test.py       # checks the template, and the Java code when JAVA_HOME and ANDROID_HOME are set
python tools/render.py preview.html
python tools/build.py      # writes dist/ks-calendar-card-<version>.zip
```

`sdk/` and the build tools are from jxlarrea/kiosk-satellite-plugins (Apache-2.0, see
`sdk/LICENSE`), `tools/expr_port.py` from datguytml/ks-clockdate-card (MIT).
