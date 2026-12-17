package io.github.elderhvacman.calendarcard;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import me.jxl.kiosk.plugins.KioskPlugin;
import me.jxl.kiosk.plugins.PluginHost;

/**
 * Reads the events of every calendar the cards (or the kiosk's Settings > Calendar) name and publishes
 * them, merged and in order, as {@code data.cal}. The card's template picks, colors and draws them.
 */
public final class CalendarCard implements KioskPlugin {
    static final int MAX_CALENDARS = 16;      // Entity subscriptions a plugin may hold.
    static final int MIN_DAYS = 14;           // Read at least this far, so the editor can preview more days.
    static final int MAX_DAYS = 60;
    static final long REFRESH_MS = 5 * 60_000L;
    static final long RETRY_MS = 60_000L;
    static final int FAILS_SHOWN = 3;         // A calendar that loaded before keeps quiet for this many failures.

    /** What is known about one calendar. */
    private static final class Source {
        List<Event> events = Collections.emptyList();
        boolean loaded;
        int fails;
        String error = "";
        int maxDays = MAX_DAYS;               // Shrinks when the answer is over the 32 KB limit.
    }

    private PluginHost host;
    private ScheduledExecutorService timer;
    private final Map<String, Source> sources = new LinkedHashMap<>();
    private final List<String> queue = new ArrayList<>();
    private String reading;                   // The calendar being read, one at a time.
    private Set<String> cardCalendars = Collections.emptySet();
    private Set<String> kioskCalendars = Collections.emptySet();
    private int days = MIN_DAYS;
    private long nextRefresh;
    private Map<String, Object> published;

    @Override public synchronized void start(PluginHost host, Map<String, Object> settings) {
        this.host = host;
        nextRefresh = System.currentTimeMillis() + REFRESH_MS;
        host.subscribe("cards.settings");
        host.subscribe("calendars.state");
        readCards();
        host.executeCommand("getCalendars", Collections.emptyMap(), (ok, data, error) -> {
            if (ok) kiosk(data);
        });
        timer = Executors.newSingleThreadScheduledExecutor(task -> {
            Thread thread = new Thread(task, "calendar-card");
            thread.setDaemon(true);
            return thread;
        });
        timer.scheduleWithFixedDelay(() -> {
            try {
                tick(System.currentTimeMillis());
            } catch (RuntimeException error) {
                // The host is revoked while the plugin stops. The next tick tries again otherwise.
            }
        }, 5, 5, TimeUnit.SECONDS);
    }

    @Override public void configure(Map<String, Object> settings) {}
    @Override public void execute(String command, Map<String, Object> arguments) {}

    @Override public synchronized void onEvent(String event, Map<String, Object> payload) {
        if (host == null) return;
        if (event.equals("ks.cards.settings")) readCards();
        else if (event.equals("ks.calendars.state")) kiosk(payload);
        else if (event.startsWith("ks.ha.entity.")) soon();
    }

    @Override public synchronized void stop() {
        if (timer != null) timer.shutdownNow();
        timer = null;
        host = null;
        reading = null;
        queue.clear();
        sources.clear();
        published = null;
    }

    private void readCards() {
        host.executeCommand("getCardSettings", Collections.emptyMap(), (ok, data, error) -> {
            if (ok) cards(data);
            else report("Card settings: " + error);
        });
    }

    private synchronized void cards(Object data) {
        Set<String> found = new LinkedHashSet<>();
        int wanted = MIN_DAYS;
        for (Object item : list(map(map(data).get("cards")).get("calendar"))) {
            Map<?, ?> card = map(item);
            for (Object row : list(card.get("calendars"))) add(found, map(row).get("entity"));
            if (card.get("days") instanceof Number) wanted = Math.max(wanted, ((Number) card.get("days")).intValue());
        }
        cardCalendars = found;
        wanted = Math.min(MAX_DAYS, wanted);
        boolean further = wanted > days;
        days = wanted;
        follow(further);
    }

    private synchronized void kiosk(Object data) {
        Set<String> found = new LinkedHashSet<>();
        for (Object item : list(map(data).get("calendars"))) add(found, map(item).get("entity"));
        kioskCalendars = found;
        follow(false);
    }

    /** Follows exactly the calendars wanted now, the cards' own first, and reads the new ones, or all of them again. */
    private void follow(boolean all) {
        if (host == null) return;
        Set<String> wanted = new LinkedHashSet<>(cardCalendars);
        wanted.addAll(kioskCalendars);
        List<String> first = new ArrayList<>(wanted);
        wanted = new LinkedHashSet<>(first.subList(0, Math.min(MAX_CALENDARS, first.size())));
        for (String entity : new ArrayList<>(sources.keySet())) {
            if (wanted.contains(entity)) continue;
            sources.remove(entity);
            queue.remove(entity);
            host.unsubscribe("ha.entity." + entity);
        }
        for (String entity : wanted) {
            if (sources.containsKey(entity)) continue;
            sources.put(entity, new Source());
            host.subscribe("ha.entity." + entity);
        }
        publish();
        for (Map.Entry<String, Source> entry : sources.entrySet()) {
            String entity = entry.getKey();
            if ((all || (!entry.getValue().loaded && !entity.equals(reading))) && !queue.contains(entity)) queue.add(entity);
        }
        next();
    }

    /** A calendar's state changed: read again on the next tick, together with any others that did. */
    private void soon() { nextRefresh = 0; }

    synchronized void tick(long now) {
        if (host != null && now >= nextRefresh) refresh(now);
    }

    private void refresh(long now) {
        nextRefresh = now + REFRESH_MS;
        for (String entity : sources.keySet()) if (!queue.contains(entity)) queue.add(entity);
        next();
    }

    private void next() {
        if (host == null || reading != null || queue.isEmpty()) return;
        String entity = queue.remove(0);
        Source source = sources.get(entity);
        reading = entity;
        int span = Math.min(days, source.maxDays);
        long now = System.currentTimeMillis();
        Map<String, Object> range = new HashMap<>();
        // From midnight, so the card can keep today's ended events (faded) until the day is over.
        range.put("start_date_time", Event.iso(Event.startOfDay(now, 0)));
        range.put("end_date_time", Event.iso(Event.startOfDay(now, span)));
        Map<String, Object> message = new HashMap<>();
        message.put("type", "call_service");
        message.put("domain", "calendar");
        message.put("service", "get_events");
        message.put("service_data", range);
        message.put("target", Collections.singletonMap("entity_id", entity));
        message.put("return_response", true);
        try {
            host.haCall(message, (ok, data, error) -> answer(entity, span, ok, data, error));
        } catch (RuntimeException error) {
            reading = null;                   // Too many requests at once, or the plugin is stopping.
            failed(source, String.valueOf(error.getMessage()));
        }
    }

    private synchronized void answer(String entity, int span, boolean ok, Object data, String error) {
        if (host == null) return;
        reading = null;
        Source source = sources.get(entity);
        if (source != null) {
            Object response = map(map(data).get("response")).get(entity);
            if (ok && response != null) {
                source.events = Event.parse(entity, list(map(response).get("events")));
                source.loaded = true;
                source.fails = 0;
                source.error = "";
            } else if (!ok && error != null && error.startsWith("too_large") && span > 1) {
                source.maxDays = span / 2;
                queue.add(0, entity);
            } else {
                failed(source, ok ? "Home Assistant sent no events" : String.valueOf(error));
            }
            publish();
        }
        next();
    }

    private void failed(Source source, String error) {
        source.fails++;
        source.error = error;
        nextRefresh = Math.min(nextRefresh, System.currentTimeMillis() + RETRY_MS);
    }

    private void publish() {
        List<Event> all = new ArrayList<>();
        List<Object> loaded = new ArrayList<>(), errors = new ArrayList<>();
        String problem = "";
        for (Map.Entry<String, Source> entry : sources.entrySet()) {
            Source source = entry.getValue();
            all.addAll(source.events);
            if (source.loaded) loaded.add(entry.getKey());
            if (source.fails >= FAILS_SHOWN || (source.fails > 0 && !source.loaded)) {
                errors.add(entry.getKey());
                problem = entry.getKey() + ": " + source.error;
            }
        }
        Collections.sort(all);
        Map<String, Object> data = new HashMap<>();
        data.put("events", Event.toData(all));
        data.put("loaded", loaded);
        data.put("errors", errors);
        if (data.equals(published)) return;
        host.publishCardData("cal", data);
        published = data;
        if (problem.isEmpty()) host.status(loaded.size() + (loaded.size() == 1 ? " calendar, " : " calendars, ")
            + all.size() + (all.size() == 1 ? " event" : " events"), false);
        else report(problem);
    }

    private synchronized void report(String problem) {
        if (host != null) host.status(problem.substring(0, Math.min(900, problem.length())), true);
    }

    private static void add(Set<String> found, Object entity) {
        if (entity instanceof String && ((String) entity).matches("calendar\\.[a-z0-9_]{1,240}")) found.add((String) entity);
    }

    static Map<?, ?> map(Object value) { return value instanceof Map ? (Map<?, ?>) value : Collections.emptyMap(); }
    static List<?> list(Object value) { return value instanceof List ? (List<?>) value : Collections.emptyList(); }
}
