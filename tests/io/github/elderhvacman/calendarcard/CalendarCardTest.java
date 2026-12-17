package io.github.elderhvacman.calendarcard;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeSet;
import me.jxl.kiosk.plugins.PluginHost;

/** Runs the plugin against a stand-in for Kiosk Satellite and Home Assistant. */
public final class CalendarCardTest {
    static final class Call {
        Map<String, Object> message;
        PluginHost.CommandCallback callback;
        String entity() { return (String) CalendarCard.map(message.get("target")).get("entity_id"); }
        void answer(Object... events) {
            callback.onResult(true, map("response", map(entity(), map("events", Arrays.asList(events)))), null);
        }
        void fail(String error) { callback.onResult(false, null, error); }
    }

    static final class Host implements PluginHost {
        final List<Call> calls = new ArrayList<>();
        final TreeSet<String> subscribed = new TreeSet<>();
        List<Object> cards = new ArrayList<>(), kiosk = new ArrayList<>();
        Map<String, Object> data;
        int published;
        String status;
        boolean error;

        @Override public void executeCommand(String command, Map<String, Object> arguments, CommandCallback callback) {
            if (command.equals("getCardSettings")) callback.onResult(true, map("cards", map("calendar", cards)), null);
            else if (command.equals("getCalendars")) callback.onResult(true, map("calendars", kiosk), null);
            else throw new AssertionError(command);
        }
        @Override public void subscribe(String event) { assert subscribed.add(event) : event; }
        @Override public void unsubscribe(String event) { assert subscribed.remove(event) : event; }
        @Override public void haCall(Map<String, Object> message, CommandCallback callback) {
            Call call = new Call();
            call.message = message;
            call.callback = callback;
            calls.add(call);
        }
        @Override public void publishCardData(String key, Map<String, Object> value) {
            assert key.equals("cal");
            data = value;
            published++;
        }
        @Override public void status(String message, boolean isError) { status = message; error = isError; }
        @Override public void log(String message) {}
        @Override public void showWindow(String title, String message, String button) {}
        @Override public void hideWindow() {}

        Call last() { return calls.get(calls.size() - 1); }
        List<?> list(String key) { return (List<?>) data.get(key); }
        Object title(int i) { return ((Map<?, ?>) list("events").get(i)).get("title"); }
    }

    static Map<String, Object> map(Object... pairs) {
        Map<String, Object> map = new HashMap<>();
        for (int i = 0; i < pairs.length; i += 2) map.put((String) pairs[i], pairs[i + 1]);
        return map;
    }

    static Map<String, Object> event(String title, String start, String end) {
        return map("summary", title, "start", start, "end", end);
    }

    static Map<String, Object> card(int days, String... entities) {
        List<Object> rows = new ArrayList<>();
        for (String entity : entities) rows.add(map("entity", entity));
        return map("days", days, "calendars", rows);
    }

    public static void main(String[] args) throws Exception {
        mergesCalendars();
        tooLargeAndFailures();
        limits();
        System.out.println("ok   Java, " + java.time.ZoneId.systemDefault());
    }

    static void mergesCalendars() {
        Host host = new Host();
        host.cards.add(card(30, "calendar.work", "light.not_a_calendar"));
        host.kiosk.add(map("entity", "calendar.home"));
        CalendarCard plugin = new CalendarCard();
        plugin.start(host, Collections.emptyMap());
        assert host.subscribed.toString().equals("[calendars.state, cards.settings, ha.entity.calendar.home, ha.entity.calendar.work]") : host.subscribed;

        // One request at a time, a read-only call that asks for its response.
        assert host.calls.size() == 1;
        Call work = host.last();
        assert work.entity().equals("calendar.work") && work.message.get("service").equals("get_events");
        assert Boolean.TRUE.equals(work.message.get("return_response"));
        Map<?, ?> range = CalendarCard.map(work.message.get("service_data"));
        long end = Event.millis((String) range.get("end_date_time"));
        assert end == Event.startOfDay(System.currentTimeMillis(), 30) : range;
        long start = Event.millis((String) range.get("start_date_time"));
        assert start == Event.startOfDay(System.currentTimeMillis(), 0) : range;

        work.answer(event("Late", "2026-12-19T10:00:00-06:00", "2026-12-19T11:00:00-06:00"),
            event("Broken", "soon", "later"), event("", "2026-12-19", "2026-12-20"));
        assert host.last().entity().equals("calendar.home");
        host.last().answer(event("Early", "2026-12-17T10:00:00-06:00", "2026-12-17T11:00:00-06:00"));
        assert host.list("events").size() == 3;
        assert host.title(0).equals("Early") && host.title(1).equals("Busy") && host.title(2).equals("Late");
        Map<?, ?> first = (Map<?, ?>) host.list("events").get(0);
        assert first.get("start").equals(1797523200000L) : first;
        Map<?, ?> whole = (Map<?, ?>) host.list("events").get(1);
        assert whole.get("all_day").equals(true) && whole.get("weekday").equals(6) : whole;
        assert host.list("loaded").size() == 2 && !host.error;

        // Nothing new: read again after a change, but publish nothing.
        int published = host.published, calls = host.calls.size();
        plugin.tick(System.currentTimeMillis());
        assert host.calls.size() == calls;
        plugin.onEvent("ks.ha.entity.calendar.home", Collections.emptyMap());
        plugin.tick(System.currentTimeMillis());
        assert host.calls.size() == calls + 1;
        host.last().answer(event("Late", "2026-12-19T10:00:00-06:00", "2026-12-19T11:00:00-06:00"), event("", "2026-12-19", "2026-12-20"));
        host.last().answer(event("Early", "2026-12-17T10:00:00-06:00", "2026-12-17T11:00:00-06:00"));
        assert host.published == published;

        // The card drops its calendar.
        host.cards.clear();
        plugin.onEvent("ks.cards.settings", Collections.emptyMap());
        assert !host.subscribed.contains("ha.entity.calendar.work") && host.list("events").size() == 1;
        Call late = host.last();
        plugin.stop();
        late.answer();
    }

    static void tooLargeAndFailures() {
        Host host = new Host();
        host.cards.add(card(20, "calendar.home"));
        CalendarCard plugin = new CalendarCard();
        plugin.start(host, Collections.emptyMap());
        while (host.calls.size() < 2) host.last().fail("too_large: 40 KB");
        long end = Event.millis((String) CalendarCard.map(host.last().message.get("service_data")).get("end_date_time"));
        assert end == Event.startOfDay(System.currentTimeMillis(), 10);
        host.last().answer(event("Kept", "2026-12-19", "2026-12-20"));

        // Old events stay through failures, and the card says so after three.
        for (int i = 1; i <= 3; i++) {
            plugin.onEvent("ks.ha.entity.calendar.home", Collections.emptyMap());
            plugin.tick(System.currentTimeMillis());
            host.last().fail("unreachable: no answer");
            assert host.list("events").size() == 1 && host.list("errors").size() == (i == 3 ? 1 : 0);
        }
        assert host.error && host.status.contains("unreachable");
        int calls = host.calls.size();
        plugin.tick(System.currentTimeMillis() + CalendarCard.RETRY_MS + 1);
        assert host.calls.size() == calls + 1;
        host.last().answer();
        assert host.list("errors").isEmpty() && host.list("events").isEmpty() && !host.error;
        plugin.stop();
    }

    static void limits() {
        char[] text = new char[500];
        Arrays.fill(text, '\u00e9');
        List<Object> many = new ArrayList<>();
        for (int i = 0; i < 400; i++) many.add(map("summary", new String(text), "location", new String(text), "start", "2026-12-19", "end", "2026-12-20"));
        List<Event> events = Event.parse("calendar.home", many);
        assert events.get(0).title.length() == 120;
        int kept = Event.toData(events).size();
        assert kept > 50 && kept < 150 : kept;
    }
}
