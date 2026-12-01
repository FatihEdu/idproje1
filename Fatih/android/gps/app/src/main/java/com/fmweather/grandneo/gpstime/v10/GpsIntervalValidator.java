package com.fmweather.grandneo.gpstime.v10;

/** Bounds validator for GPS minimum location update interval. */
public final class GpsIntervalValidator {
    public static final long MIN_INTERVAL_MS = 1000L;
    public static final long MAX_INTERVAL_MS = 3600000L;
    public static final long DEFAULT_INTERVAL_MS = 1000L;

    private GpsIntervalValidator() {}

    public static boolean valid(long ms) {
        return ms >= MIN_INTERVAL_MS && ms <= MAX_INTERVAL_MS;
    }

    public static void main(String[] args) {
        if (valid(999L) || !valid(1000L) || !valid(10000L) || !valid(3600000L)
                || valid(3600001L) || valid(-1L) || valid(0L)) {
            throw new AssertionError("invalid bounds");
        }
        System.out.println("GpsIntervalValidator: 7/7 PASS");
    }
}
