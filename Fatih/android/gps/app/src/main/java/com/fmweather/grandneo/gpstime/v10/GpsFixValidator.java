package com.fmweather.grandneo.gpstime.v10;

/** Validation rules for accepting genuine GPS_PROVIDER Location timestamps. */
public final class GpsFixValidator {
    public static final long MIN_UTC_MS = 1577836800000L; // 2020-01-01T00:00:00Z
    public static final long MAX_UTC_MS = 4102444800000L; // 2100-01-01T00:00:00Z
    public static final long MAX_AGE_MS = 120000L;
    public static final long MAX_FUTURE_SKEW_MS = 2000L;

    private GpsFixValidator() {}

    public static boolean isValidUtc(long utcMs) {
        return utcMs >= MIN_UTC_MS && utcMs < MAX_UTC_MS;
    }

    public static String validate(long gpsUtcMs, long fixElapsedMs, long nowElapsedMs) {
        if (!isValidUtc(gpsUtcMs)) {
            return "GPS_UTC_OUT_OF_RANGE";
        }
        if (fixElapsedMs <= 0L) {
            return "GPS_FIX_MONOTONIC_UNAVAILABLE";
        }
        long age = nowElapsedMs - fixElapsedMs;
        if (age < -MAX_FUTURE_SKEW_MS) {
            return "GPS_FIX_MONOTONIC_IN_FUTURE";
        }
        if (age > MAX_AGE_MS) {
            return "GPS_FIX_TOO_OLD";
        }
        return "ACCEPT";
    }

    public static void main(String[] args) {
        long t = 1793261581000L;
        check("ACCEPT", validate(t, 500000L, 501000L));
        check("ACCEPT", validate(t, 501000L, 500000L));
        check("GPS_UTC_OUT_OF_RANGE", validate(1341100800000L, 500000L, 501000L));
        check("GPS_UTC_OUT_OF_RANGE", validate(MAX_UTC_MS, 500000L, 501000L));
        check("GPS_FIX_MONOTONIC_UNAVAILABLE", validate(t, 0L, 501000L));
        check("GPS_FIX_MONOTONIC_IN_FUTURE", validate(t, 510000L, 501000L));
        check("GPS_FIX_TOO_OLD", validate(t, 1000L, 501000L));
        System.out.println("GpsFixValidator: 7/7 PASS");
    }

    private static void check(String expected, String got) {
        if (!expected.equals(got)) {
            throw new AssertionError(expected + " != " + got);
        }
    }
}
