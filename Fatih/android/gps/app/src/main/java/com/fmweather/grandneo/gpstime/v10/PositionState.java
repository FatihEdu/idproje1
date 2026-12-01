package com.fmweather.grandneo.gpstime.v10;

/** In-memory GPS_PROVIDER position; never derives coordinates from UTC or invalid RMC. */
final class PositionState {
    static final long MAX_AGE_MS = 120000L;
    double latitude, longitude, accuracy;
    long fixMono = -1L;
    String lastRejection;
    boolean hasFix() { return fixMono > 0L; }
    long age(long now) { return now - fixMono; }
    void clear() { fixMono = -1L; lastRejection = null; }
    private static boolean finite(double n) { return !Double.isNaN(n) && !Double.isInfinite(n); }
    boolean observe(double lat, double lon, boolean hasAccuracy, double acc, long fix, long now) {
        String error = null;
        if (!finite(lat) || !finite(lon) || lat < -90 || lat > 90 || lon < -180 || lon > 180) error = "INVALID_COORDINATES";
        else if (!hasAccuracy || !finite(acc) || acc <= 0) error = "INVALID_ACCURACY";
        else if (fix <= 0 || fix > now || now - fix > MAX_AGE_MS) error = "INVALID_FIX_AGE";
        else if (hasFix() && fix <= fixMono) error = "NON_ADVANCING_FIX";
        if (error != null) { lastRejection = error; return false; }
        latitude = lat; longitude = lon; accuracy = acc; fixMono = fix; lastRejection = null;
        return true;
    }
    String state(long now, boolean running, boolean providerEnabled) {
        if (!running) return "STOPPED";
        if (!providerEnabled) return "PROVIDER_DISABLED";
        if (!hasFix()) return "NO_FIX";
        if (age(now) < 0 || age(now) > MAX_AGE_MS) return "STALE";
        return "VALID";
    }
}
