package com.fmweather.grandneo.gpstime.v10;

import android.app.Notification;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.location.GpsSatellite;
import android.location.GpsStatus;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.PowerManager;
import android.os.SystemClock;
import android.provider.Settings;
import java.io.FileDescriptor;
import java.io.PrintWriter;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.TimeZone;
import java.util.TreeMap;
import java.util.UUID;
import org.json.JSONArray;
import org.json.JSONObject;

public final class GpsTimeService extends Service
        implements LocationListener, GpsStatus.NmeaListener, GpsStatus.Listener {

    private static final String INTERVAL_PREFS = "gps_runtime_config_v09";
    private static final String INTERVAL_KEY = "update_interval_ms";
    private static final long WAKE_LOCK_TIMEOUT_MS = 90000L;
    private static final long WAKE_LOCK_RENEW_MS = 30000L;
    private static final int NOTIFICATION_ID = 42;
    private static final int MAX_RESPONSES = 16;

    private static volatile GpsTimeService active;

    private final String sessionId = UUID.randomUUID().toString();
    private final LinkedHashMap<String, JSONObject> responses = new LinkedHashMap<String, JSONObject>();
    private final TreeMap<String, Integer> nmeaTypes = new TreeMap<String, Integer>();

    private HandlerThread workerThread;
    private Handler worker;
    private SharedPreferences intervalPrefs;
    private LocationManager manager;
    private TimeKeeper timeKeeper;
    private PowerManager.WakeLock wakeLock;

    private volatile boolean closing = false;
    private long gpsUpdateIntervalMs = GpsIntervalValidator.DEFAULT_INTERVAL_MS;
    private String intervalConfigResult = "DEFAULT";
    private boolean running = false;
    private boolean fixReceived = false;
    private boolean nmeaReceived = false;
    private boolean nmeaListenerRegistered = false;
    private boolean gpsStatusListenerRegistered = false;
    private boolean gpsNavigating = false;

    private long wakeAcquiredAtMs = -1L;
    private long notificationAtMs = -1L;
    private long gpsUtcMillis = 0L;
    private long gpsElapsedNs = 0L;
    private long nmeaUtcMillis = 0L;
    private long nmeaElapsedMs = 0L;
    private long lastFixMonoMs = 0L;
    private final PositionState position = new PositionState();

    private String nmeaType = "";
    private String lastError = "";
    private String lastRequestId = "";
    private String lastAction = "";
    private int sequence = 0;
    private int events = 0;

    private int statusEvents = 0;
    private int gpsStartedEvents = 0;
    private int gpsStoppedEvents = 0;
    private int satelliteEvents = 0;
    private int firstFixEvents = 0;
    private int lastTimeToFirstFixMs = -1;
    private int satellitesVisible = 0;
    private int satellitesUsedInFix = 0;
    private int satellitesPositiveSnr = 0;
    private int satellitesEphemeris = 0;
    private int satellitesAlmanac = 0;
    private float strongestSatelliteSnr = 0.0f;
    private JSONArray satelliteDetails = new JSONArray();

    private int rawNmea = 0;
    private int rmc = 0;
    private int gga = 0;
    private int gsa = 0;
    private int gsv = 0;
    private int zda = 0;
    private int otherNmea = 0;
    private int rmcValid = 0;
    private int rmcInvalid = 0;
    private long lastNmeaMonoMs = 0L;
    private long lastStatusMonoMs = 0L;
    private long lastSatelliteMonoMs = 0L;
    private String lastNmeaSentenceType = "";
    private int nmeaChecksumValid = 0;
    private int nmeaChecksumInvalid = 0;
    private int nmeaChecksumMissing = 0;
    private int rmcTimePresent = 0;
    private int rmcDatePresent = 0;
    private int rmcCandidates = 0;
    private String lastRmcTimeField = "";
    private String lastRmcDateField = "";
    private String lastRmcNavigationStatus = "";
    private String lastGgaTimeField = "";
    private String lastGgaFixQuality = "";
    private String lastGsaFixType = "";
    private String lastOtherNmeaType = "";
    private boolean lastRmcChecksumValid = false;
    private long unverifiedUtcMillis = 0L;
    private long unverifiedUtcCaptureMonoMs = 0L;

    private final Runnable renewWakeLock = new Runnable() {
        @Override
        public void run() {
            if (closing) {
                return;
            }
            synchronized (GpsTimeService.this) {
                if (running) {
                    try {
                        acquireTimedWakeLock();
                    } catch (RuntimeException e) {
                        lastError = "WAKE_LOCK_ERROR: " + e;
                    }
                    updateNotification(false);
                } else if (wakeLock != null && wakeLock.isHeld()) {
                    wakeLock.release();
                }
            }
            if (!closing && worker != null) {
                worker.postDelayed(this, WAKE_LOCK_RENEW_MS);
            }
        }
    };

    private static String iso(long millis) {
        SimpleDateFormat df = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSS'Z'", Locale.US);
        df.setTimeZone(TimeZone.getTimeZone("UTC"));
        return df.format(new Date(millis));
    }

    /** Same-process live UI access only; no exported Binder. */
    static JSONObject uiSnapshot() {
        GpsTimeService service = active;
        return service == null ? null : service.snapshotObject();
    }

    @Override
    public void onCreate() {
        super.onCreate();
        manager = (LocationManager) getSystemService(Context.LOCATION_SERVICE);
        timeKeeper = new TimeKeeper(this);
        intervalPrefs = getSharedPreferences(INTERVAL_PREFS, Context.MODE_PRIVATE);
        long saved = intervalPrefs.getLong(INTERVAL_KEY, GpsIntervalValidator.DEFAULT_INTERVAL_MS);
        if (GpsIntervalValidator.valid(saved)) {
            gpsUpdateIntervalMs = saved;
        } else {
            intervalConfigResult = "INVALID_SAVED_INTERVAL_USING_DEFAULT";
        }
        PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
        wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "FMWeather:GpsTimeBridge");
        wakeLock.setReferenceCounted(false);

        workerThread = new HandlerThread("gps-time-worker");
        workerThread.start();
        worker = new Handler(workerThread.getLooper());
        active = this;
        worker.postDelayed(renewWakeLock, WAKE_LOCK_RENEW_MS);
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent == null ? "start" : intent.getStringExtra("action");
        if (action == null) {
            action = "start";
        }
        String reqId = intent == null ? "" : intent.getStringExtra("request_id");
        if (reqId == null) {
            reqId = "";
        }
        int seq = intent == null ? 0 : intent.getIntExtra("sequence", 0);

        synchronized (this) {
            lastRequestId = reqId;
            lastAction = action;
            sequence = seq;
        }

        if ("stop".equals(action)) {
            stopSampling();
            recordResponse(reqId, seq, action, true, null);
            stopSelf();
            return START_NOT_STICKY;
        }
        if ("status".equals(action)) {
            recordResponse(reqId, seq, action, true, null);
            return START_STICKY;
        }
        if ("configure".equals(action)) {
            String err = configureInterval(intent);
            recordResponse(reqId, seq, action, err == null, err);
            return START_STICKY;
        }
        if (!"start".equals(action)) {
            String err = "UNSUPPORTED_ACTION: " + action;
            synchronized (this) {
                lastError = err;
            }
            recordResponse(reqId, seq, action, false, err);
            return START_STICKY;
        }

        String err = startSampling();
        recordResponse(reqId, seq, action, err == null, err);
        return START_STICKY;
    }

    private synchronized void recordResponse(String reqId, int seq, String action, boolean ok, String err) {
        String key = reqId.length() > 0 ? reqId : (action + "_" + seq + "_" + SystemClock.elapsedRealtime());
        try {
            JSONObject r = new JSONObject();
            r.put("request_id", reqId);
            r.put("sequence", seq);
            r.put("action", action);
            r.put("ok", ok);
            r.put("error", err == null ? JSONObject.NULL : err);
            r.put("completed_monotonic_ms", SystemClock.elapsedRealtime());
            responses.put(key, r);
            while (responses.size() > MAX_RESPONSES) {
                responses.remove(responses.keySet().iterator().next());
            }
        } catch (Exception ignored) {
        }
    }

    private synchronized String configureInterval(Intent intent) {
        if (intent == null || !intent.hasExtra("interval_ms")) {
            intervalConfigResult = "REJECTED_MISSING_INTERVAL_MS";
            return intervalConfigResult;
        }
        long requested = intent.getLongExtra("interval_ms", -1L);
        if (!GpsIntervalValidator.valid(requested)) {
            intervalConfigResult = "REJECTED_OUT_OF_RANGE_1000_TO_3600000_MS";
            return intervalConfigResult;
        }
        final long old = gpsUpdateIntervalMs;
        if (requested == old) {
            intervalConfigResult = "UNCHANGED";
            return null;
        }
        if (running) {
            try {
                manager.removeUpdates(this);
                manager.requestLocationUpdates(LocationManager.GPS_PROVIDER, requested, 0, this);
            } catch (Exception e) {
                try {
                    manager.removeUpdates(this);
                    manager.requestLocationUpdates(LocationManager.GPS_PROVIDER, old, 0, this);
                } catch (Exception rollback) {
                    lastError = "GPS_INTERVAL_ROLLBACK_FAILED: " + rollback;
                }
                intervalConfigResult = "REJECTED_APPLY_FAILED: " + e;
                return intervalConfigResult;
            }
        }
        if (!intervalPrefs.edit().putLong(INTERVAL_KEY, requested).commit()) {
            if (running) {
                try {
                    manager.removeUpdates(this);
                    manager.requestLocationUpdates(LocationManager.GPS_PROVIDER, old, 0, this);
                } catch (Exception rollback) {
                    lastError = "GPS_INTERVAL_ROLLBACK_FAILED: " + rollback;
                }
            }
            intervalConfigResult = "REJECTED_PERSIST_FAILED";
            return intervalConfigResult;
        }
        gpsUpdateIntervalMs = requested;
        intervalConfigResult = running ? "APPLIED_AND_PERSISTED" : "PERSISTED_FOR_NEXT_START";
        updateNotification(true);
        return null;
    }

    private void acquireTimedWakeLock() {
        if (wakeLock != null) {
            wakeLock.acquire(WAKE_LOCK_TIMEOUT_MS);
            wakeAcquiredAtMs = SystemClock.elapsedRealtime();
        }
    }

    private void updateNotification(boolean force) {
        long now = SystemClock.elapsedRealtime();
        if (!force && notificationAtMs >= 0L && now - notificationAtMs < 2000L) {
            return;
        }
        if (!running && !force) {
            return;
        }
        String text = fixReceived
            ? "GNSS fix aktif · aralık " + (gpsUpdateIntervalMs / 1000L) + " sn"
            : nmeaReceived ? "NMEA UTC tahmini (doğrulanmamış)" : "GNSS UTC bekleniyor · " + satellitesVisible + " uydu";
        Intent openIntent = new Intent(this, DebugActivity.class);
        PendingIntent openPi = PendingIntent.getActivity(this, 0, openIntent, PendingIntent.FLAG_UPDATE_CURRENT);
        Intent stopIntent = new Intent(this, GpsTimeService.class)
            .putExtra("action", "stop")
            .putExtra("request_id", "notif_stop_" + now)
            .putExtra("sequence", 0);
        PendingIntent stopPi = PendingIntent.getService(this, 42, stopIntent, PendingIntent.FLAG_UPDATE_CURRENT);

        Notification note = new Notification.Builder(this)
            .setSmallIcon(android.R.drawable.ic_menu_mylocation)
            .setContentTitle("GPS Time Bridge v10")
            .setContentText(text)
            .setContentIntent(openPi)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .addAction(android.R.drawable.ic_menu_close_clear_cancel, "Durdur", stopPi)
            .build();
        startForeground(NOTIFICATION_ID, note);
        notificationAtMs = now;
    }

    private synchronized String startSampling() {
        if (running) {
            acquireTimedWakeLock();
            updateNotification(true);
            return null;
        }
        try {
            acquireTimedWakeLock();
            nmeaListenerRegistered = manager.addNmeaListener(this);
            gpsStatusListenerRegistered = manager.addGpsStatusListener(this);
            manager.requestLocationUpdates(LocationManager.GPS_PROVIDER, gpsUpdateIntervalMs, 0, this);
            running = true;
            lastError = "";
            updateNotification(true);
            return null;
        } catch (Exception e) {
            lastError = e.toString();
            stopSampling();
            return lastError;
        }
    }

    private synchronized void stopSampling() {
        if (manager != null) {
            try { manager.removeUpdates(this); } catch (Exception ignored) {}
            try { manager.removeNmeaListener(this); } catch (Exception ignored) {}
            try { manager.removeGpsStatusListener(this); } catch (Exception ignored) {}
        }
        nmeaListenerRegistered = false;
        gpsStatusListenerRegistered = false;
        gpsNavigating = false;
        if (wakeLock != null && wakeLock.isHeld()) {
            wakeLock.release();
        }
        running = false;
        position.clear();
        stopForeground(true);
    }

    @Override
    public void onDestroy() {
        closing = true;
        active = null;
        if (worker != null) {
            worker.removeCallbacks(renewWakeLock);
        }
        stopSampling();
        if (workerThread != null) {
            workerThread.quit();
        }
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public synchronized void onLocationChanged(Location l) {
        if (!running || l == null || !LocationManager.GPS_PROVIDER.equals(l.getProvider())) {
            return;
        }
        // Position validity is deliberately independent of UTC / rollover validation.
        position.observe(l.getLatitude(), l.getLongitude(), l.hasAccuracy(), l.getAccuracy(),
            l.getElapsedRealtimeNanos() / 1000000L, SystemClock.elapsedRealtime());
        if (!timeKeeper.accept(l)) {
            return;
        }
        gpsUtcMillis = timeKeeper.correctedFixUtc();
        gpsElapsedNs = l.getElapsedRealtimeNanos();
        lastFixMonoMs = SystemClock.elapsedRealtime();
        fixReceived = true;
        events++;
        updateNotification(false);
    }

    @Override
    public void onStatusChanged(String provider, int status, Bundle extras) {}

    @Override
    public void onProviderEnabled(String provider) {
        synchronized (this) {
            if ("GPS provider disabled".equals(lastError)) {
                lastError = "";
            }
        }
    }

    @Override
    public void onProviderDisabled(String provider) {
        synchronized (this) {
            if (LocationManager.GPS_PROVIDER.equals(provider)) position.clear();
            lastError = "GPS provider disabled";
        }
    }

    @Override
    public synchronized void onGpsStatusChanged(int event) {
        statusEvents++;
        lastStatusMonoMs = SystemClock.elapsedRealtime();
        if (event == GpsStatus.GPS_EVENT_STARTED) {
            gpsStartedEvents++;
            gpsNavigating = true;
        } else if (event == GpsStatus.GPS_EVENT_STOPPED) {
            gpsStoppedEvents++;
            gpsNavigating = false;
        } else if (event == GpsStatus.GPS_EVENT_FIRST_FIX) {
            firstFixEvents++;
        }
        if (event == GpsStatus.GPS_EVENT_SATELLITE_STATUS || event == GpsStatus.GPS_EVENT_FIRST_FIX) {
            if (event == GpsStatus.GPS_EVENT_SATELLITE_STATUS) {
                satelliteEvents++;
                lastSatelliteMonoMs = lastStatusMonoMs;
            }
            try {
                GpsStatus state = manager.getGpsStatus(null);
                if (state != null) {
                    if (event == GpsStatus.GPS_EVENT_FIRST_FIX) {
                        lastTimeToFirstFixMs = state.getTimeToFirstFix();
                    }
                    int seen = 0, used = 0, positive = 0, eph = 0, alm = 0;
                    float maxSnr = 0.0f;
                    JSONArray details = new JSONArray();
                    for (GpsSatellite sat : state.getSatellites()) {
                        seen++;
                        if (sat.usedInFix()) used++;
                        if (sat.getSnr() > 0.0f) positive++;
                        if (sat.hasEphemeris()) eph++;
                        if (sat.hasAlmanac()) alm++;
                        if (sat.getSnr() > maxSnr) maxSnr = sat.getSnr();
                        if (details.length() < 16) {
                            JSONObject item = new JSONObject();
                            item.put("prn", sat.getPrn());
                            item.put("snr_db", sat.getSnr());
                            item.put("has_ephemeris", sat.hasEphemeris());
                            item.put("has_almanac", sat.hasAlmanac());
                            item.put("used_in_fix", sat.usedInFix());
                            details.put(item);
                        }
                    }
                    satellitesVisible = seen;
                    satellitesUsedInFix = used;
                    satellitesPositiveSnr = positive;
                    satellitesEphemeris = eph;
                    satellitesAlmanac = alm;
                    strongestSatelliteSnr = maxSnr;
                    satelliteDetails = details;
                }
            } catch (Exception e) {
                lastError = "GPS_STATUS: " + e;
            }
        }
    }

    @Override
    public synchronized void onNmeaReceived(long timestamp, String nmea) {
        if (!running || nmea == null) {
            return;
        }
        String trimmed = nmea.trim();
        if (!trimmed.startsWith("$")) {
            return;
        }
        int star = trimmed.indexOf('*');
        String[] p = trimmed.substring(0, star < 0 ? trimmed.length() : star).split(",", -1);
        if (p.length == 0) {
            return;
        }
        String type = p[0];
        rawNmea++;
        lastNmeaMonoMs = SystemClock.elapsedRealtime();
        lastNmeaSentenceType = type;
        Integer before = nmeaTypes.get(type);
        nmeaTypes.put(type, Integer.valueOf(before == null ? 1 : before.intValue() + 1));

        boolean checksumOk = NmeaTimeParser.checksumOk(trimmed);
        if (star < 0) {
            nmeaChecksumMissing++;
        } else if (checksumOk) {
            nmeaChecksumValid++;
        } else {
            nmeaChecksumInvalid++;
        }

        if (type.endsWith("RMC")) {
            rmc++;
            lastRmcTimeField = p.length > 1 ? p[1] : "";
            lastRmcNavigationStatus = p.length > 2 ? p[2] : "";
            lastRmcDateField = p.length > 9 ? p[9] : "";
            lastRmcChecksumValid = checksumOk;
            if (lastRmcTimeField.length() >= 6) rmcTimePresent++;
            if (lastRmcDateField.length() == 6) rmcDatePresent++;
            if (checksumOk && "A".equals(lastRmcNavigationStatus)) {
                rmcValid++;
            } else {
                rmcInvalid++;
            }
            if (p.length > 9 && checksumOk) {
                Long candidate = NmeaTimeParser.parseRawRmc(lastRmcTimeField, lastRmcDateField);
                if (candidate != null) {
                    unverifiedUtcMillis = candidate.longValue();
                    unverifiedUtcCaptureMonoMs = lastNmeaMonoMs;
                    rmcCandidates++;
                }
            }
        } else if (type.endsWith("GGA")) {
            gga++;
            lastGgaTimeField = p.length > 1 ? p[1] : "";
            lastGgaFixQuality = p.length > 6 ? p[6] : "";
        } else if (type.endsWith("GSA")) {
            gsa++;
            lastGsaFixType = p.length > 2 ? p[2] : "";
        } else if (type.endsWith("GSV")) {
            gsv++;
        } else if (type.endsWith("ZDA")) {
            zda++;
        } else {
            otherNmea++;
            lastOtherNmeaType = type;
        }

        if (checksumOk && (type.endsWith("RMC") || type.endsWith("ZDA"))
                && timeKeeper.acceptNmea(trimmed, lastNmeaMonoMs)) {
            ClockPolicy.Anchor a = timeKeeper.nmeaAnchor();
            nmeaUtcMillis = a.utc;
            nmeaElapsedMs = a.mono;
            nmeaType = type;
            nmeaReceived = true;
            events++;
        }
    }

    private synchronized JSONObject snapshotObject() {
        JSONObject o = new JSONObject();
        try {
            long now = SystemClock.elapsedRealtime();
            long wall = System.currentTimeMillis();
            o.put("version", "v10");
            o.put("bridge_version", "0.10.0");
            o.put("session_id", sessionId);
            o.put("running", running);
            o.put("last_action", lastAction);
            o.put("request_id", lastRequestId);
            o.put("sequence", sequence);
            o.put("wall_utc", iso(wall)); // diagnostic only
            o.put("elapsed_realtime_ms", now);

            o.put("gps_update_interval_ms", gpsUpdateIntervalMs);
            o.put("gps_min_distance_m", 0);
            o.put("gps_interval_config_result", intervalConfigResult);
            o.put("gps_provider_enabled", manager != null && manager.isProviderEnabled(LocationManager.GPS_PROVIDER));
            o.put("auto_time", Settings.Global.getInt(getContentResolver(), Settings.Global.AUTO_TIME, 0) == 1);

            o.put("wake_lock_held", wakeLock != null && wakeLock.isHeld());
            o.put("wake_lock_last_acquired_ms", wakeAcquiredAtMs);
            o.put("wake_lock_timeout_ms", WAKE_LOCK_TIMEOUT_MS);
            o.put("wake_lock_renew_interval_ms", WAKE_LOCK_RENEW_MS);

            o.put("gps_fix_received", fixReceived);
            o.put("nmea_utc_received", nmeaReceived);
            o.put("gps_status_listener_registered", gpsStatusListenerRegistered);
            o.put("nmea_listener_registered", nmeaListenerRegistered);
            o.put("gps_status_events", statusEvents);
            o.put("gps_started_events", gpsStartedEvents);
            o.put("gps_stopped_events", gpsStoppedEvents);
            o.put("gps_navigating_event_state", gpsNavigating);
            o.put("gps_satellite_status_events", satelliteEvents);
            o.put("gps_first_fix_events", firstFixEvents);
            o.put("gps_time_to_first_fix_ms", lastTimeToFirstFixMs < 0 ? JSONObject.NULL : lastTimeToFirstFixMs);
            o.put("satellites_visible", satellitesVisible);
            o.put("satellites_used_in_fix", satellitesUsedInFix);
            o.put("strongest_satellite_snr_db", strongestSatelliteSnr);
            o.put("satellites_positive_snr", satellitesPositiveSnr);
            o.put("satellites_with_ephemeris", satellitesEphemeris);
            o.put("satellites_with_almanac", satellitesAlmanac);
            o.put("satellite_details", satelliteDetails);
            o.put("satellite_details_truncated", satellitesVisible > 16);
            o.put("last_status_age_ms", lastStatusMonoMs == 0L ? JSONObject.NULL : Long.valueOf(now - lastStatusMonoMs));
            o.put("last_satellite_report_age_ms", lastSatelliteMonoMs == 0L ? JSONObject.NULL : Long.valueOf(now - lastSatelliteMonoMs));

            o.put("nmea_raw_total", rawNmea);
            o.put("nmea_rmc", rmc);
            o.put("nmea_gga", gga);
            o.put("nmea_gsa", gsa);
            o.put("nmea_gsv", gsv);
            o.put("nmea_zda", zda);
            o.put("nmea_other", otherNmea);
            o.put("nmea_rmc_valid", rmcValid);
            o.put("nmea_rmc_invalid", rmcInvalid);
            o.put("nmea_last_type", lastNmeaSentenceType);
            o.put("nmea_last_any_age_ms", lastNmeaMonoMs == 0L ? JSONObject.NULL : Long.valueOf(now - lastNmeaMonoMs));
            o.put("nmea_type_counts", new JSONObject(nmeaTypes));
            o.put("nmea_checksum_valid", nmeaChecksumValid);
            o.put("nmea_checksum_invalid", nmeaChecksumInvalid);
            o.put("nmea_checksum_missing", nmeaChecksumMissing);
            o.put("rmc_time_field_present_count", rmcTimePresent);
            o.put("rmc_date_field_present_count", rmcDatePresent);
            o.put("last_rmc_time_field_utc_hhmmss", lastRmcTimeField);
            o.put("last_rmc_date_field_ddmmyy", lastRmcDateField);
            o.put("last_rmc_navigation_status", lastRmcNavigationStatus);
            o.put("last_rmc_checksum_valid", lastRmcChecksumValid);
            o.put("last_gga_time_field_utc_hhmmss", lastGgaTimeField);
            o.put("last_gga_fix_quality", lastGgaFixQuality);
            o.put("last_gsa_fix_type", lastGsaFixType);
            o.put("last_other_nmea_type", lastOtherNmeaType);
            o.put("rmc_unverified_utc_candidates_count", rmcCandidates);
            o.put("gps_navigating_state_known_from_started_stopped", gpsStartedEvents + gpsStoppedEvents > 0);

            if (unverifiedUtcCaptureMonoMs > 0L) {
                long candidate = unverifiedUtcMillis + (now - unverifiedUtcCaptureMonoMs);
                o.put("rmc_unverified_last_utc", iso(unverifiedUtcMillis));
                o.put("rmc_unverified_age_ms", now - unverifiedUtcCaptureMonoMs);
                o.put("rmc_unverified_extrapolated_utc", iso(candidate));
                o.put("rmc_unverified_vs_system_wall_ms", candidate - wall);
                o.put("rmc_unverified_warning",
                    "RAW DATE: may require rollover correction; not proof of GPS synchronization");
            }

            if (fixReceived) {
                long corrected = gpsUtcMillis + (now - gpsElapsedNs / 1000000L);
                o.put("gps_fix_utc", iso(gpsUtcMillis));
                o.put("gps_fix_age_ms", now - lastFixMonoMs);
                o.put("gps_corrected_utc", iso(corrected));
                o.put("gps_vs_wall_ms", corrected - wall);
            }
            if (nmeaReceived) {
                long corrected = nmeaUtcMillis + (now - nmeaElapsedMs);
                o.put("nmea_type", nmeaType);
                o.put("nmea_last_utc", iso(nmeaUtcMillis));
                o.put("nmea_age_ms", now - nmeaElapsedMs);
                o.put("nmea_estimated_utc", iso(corrected));
                o.put("nmea_vs_wall_ms", corrected - wall);
            }

            timeKeeper.append(o, now);
            JSONObject pos = new JSONObject();
            String positionState = position.state(now, running, o.optBoolean("gps_provider_enabled", false));
            boolean validPosition = "VALID".equals(positionState);
            pos.put("state", positionState);
            pos.put("valid", validPosition);
            pos.put("source", validPosition ? "GPS_PROVIDER" : JSONObject.NULL);
            pos.put("latitude", validPosition ? Double.valueOf(position.latitude) : JSONObject.NULL);
            pos.put("longitude", validPosition ? Double.valueOf(position.longitude) : JSONObject.NULL);
            pos.put("accuracy_m", validPosition ? Double.valueOf(position.accuracy) : JSONObject.NULL);
            pos.put("fix_age_ms", position.hasFix() ? Long.valueOf(position.age(now)) : JSONObject.NULL);
            pos.put("fix_elapsed_ms", position.hasFix() ? Long.valueOf(position.fixMono) : JSONObject.NULL);
            pos.put("max_age_ms", PositionState.MAX_AGE_MS);
            pos.put("last_rejection", position.lastRejection == null ? JSONObject.NULL : position.lastRejection);
            o.put("position", pos);

            JSONArray replies = new JSONArray();
            for (JSONObject r : responses.values()) {
                replies.put(r);
            }
            o.put("responses", replies);
            o.put("events", events);
            o.put("last_error", lastError);
            return o;
        } catch (Exception ex) {
            try {
                return new JSONObject().put("error", "snapshot failure: " + ex);
            } catch (Exception ignored) {
                return new JSONObject();
            }
        }
    }

    @Override
    protected void dump(FileDescriptor fd, PrintWriter w, String[] args) {
        w.println("FMGPS_JSON:" + snapshotObject().toString());
    }
}
