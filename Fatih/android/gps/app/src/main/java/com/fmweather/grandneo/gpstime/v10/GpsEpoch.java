package com.fmweather.grandneo.gpstime.v10;

/** Commissioning era, NOT derived from Android wall time. One known rollover only. */
public final class GpsEpoch {
    public static final long PERIOD_MS = 619315200000L;
    public static final long MIN_MS = 1767225600000L; // 2026-01-01 UTC
    public static final long MAX_MS = 2366841600000L; // 2045-01-01 UTC (exclusive)
    private GpsEpoch() {}
    public static boolean valid(long t) { return t >= MIN_MS && t < MAX_MS; }
    public static Long correct(long raw) {
        if (valid(raw)) return Long.valueOf(raw);
        if (raw >= MIN_MS - PERIOD_MS && raw < MAX_MS - PERIOD_MS)
            return Long.valueOf(raw + PERIOD_MS);
        return null;
    }
    public static int weeks(long raw, long corrected) { return raw == corrected ? 0 : 1024; }
}
