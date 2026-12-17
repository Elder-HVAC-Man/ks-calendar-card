package io.github.elderhvacman.calendarcard;

import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** One calendar event, with its times in milliseconds. Days are the kiosk's own time zone's. */
final class Event implements Comparable<Event> {
    static final int MAX_BYTES = 54_000;      // All of a plugin's card data has to stay under 64 KB.

    final String calendar, title, location;
    final long start, end;
    final boolean allDay;

    private Event(String calendar, String title, String location, long start, long end, boolean allDay) {
        this.calendar = calendar;
        this.title = title;
        this.location = location;
        this.start = start;
        this.end = end;
        this.allDay = allDay;
    }

    /** calendar.get_events gives a date such as 2026-12-19 for an all day event, else a time with its offset. */
    static List<Event> parse(String calendar, List<?> items) {
        List<Event> events = new ArrayList<>();
        for (Object item : items) {
            Map<?, ?> event = CalendarCard.map(item);
            String start = text(event.get("start"), 64), end = text(event.get("end"), 64);
            try {
                events.add(new Event(calendar, text(event.get("summary"), 120), text(event.get("location"), 120),
                    millis(start), millis(end), start.indexOf('T') < 0));
            } catch (RuntimeException ignored) {
                // An event without proper times cannot be placed on a day.
            }
        }
        return events;
    }

    static long millis(String time) {
        if (time.indexOf('T') >= 0) return OffsetDateTime.parse(time).toInstant().toEpochMilli();
        return LocalDate.parse(time).atStartOfDay(ZoneId.systemDefault()).toInstant().toEpochMilli();
    }

    static String iso(long millis) {
        return DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ssxxx").format(Instant.ofEpochMilli(millis).atZone(ZoneId.systemDefault()));
    }

    static long startOfDay(long millis, int daysLater) {
        ZoneId zone = ZoneId.systemDefault();
        return Instant.ofEpochMilli(millis).atZone(zone).toLocalDate().plusDays(daysLater).atStartOfDay(zone).toInstant().toEpochMilli();
    }

    /** The soonest events that fit, as the template reads them. */
    static List<Object> toData(List<Event> events) {
        List<Object> data = new ArrayList<>();
        int bytes = 0;
        for (Event event : events) {
            bytes += 160 + size(event.calendar) + size(event.title) + size(event.location);
            if (bytes > MAX_BYTES) break;
            Map<String, Object> row = new HashMap<>();
            row.put("cal", event.calendar);
            row.put("title", event.title.isEmpty() ? "Busy" : event.title);
            row.put("location", event.location);
            row.put("start", event.start);
            row.put("end", event.end);
            row.put("all_day", event.allDay);
            row.put("weekday", Instant.ofEpochMilli(event.start).atZone(ZoneId.systemDefault()).getDayOfWeek().getValue());
            data.add(row);
        }
        return data;
    }

    private static int size(String text) { return text.getBytes(StandardCharsets.UTF_8).length; }

    private static String text(Object value, int max) {
        String text = value instanceof String ? ((String) value).replaceAll("\\s+", " ").trim() : "";
        if (text.length() <= max) return text;
        int cut = Character.isHighSurrogate(text.charAt(max - 2)) ? max - 2 : max - 1;
        return text.substring(0, cut) + "\u2026";
    }

    @Override public int compareTo(Event other) {
        if (start != other.start) return Long.compare(start, other.start);
        if (allDay != other.allDay) return allDay ? -1 : 1;
        if (end != other.end) return Long.compare(end, other.end);
        return title.compareTo(other.title);
    }
}
