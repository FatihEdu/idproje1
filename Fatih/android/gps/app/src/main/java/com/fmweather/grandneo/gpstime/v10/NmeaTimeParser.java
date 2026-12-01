package com.fmweather.grandneo.gpstime.v10;

import java.util.Calendar;
import java.util.TimeZone;

/** Strict NMEA checksum and UTC timestamp parser (pure Java 7, no Android deps). */
public final class NmeaTimeParser {
    private static final long MIN_UTC_MS = 315532800000L; // 1980-01-01 UTC, raw only
    private static final long MAX_UTC_MS = 4102444800000L; // 2100-01-01T00:00:00Z

    private NmeaTimeParser() {}

    public static boolean checksumOk(String sentence) {
        if (sentence == null) {
            return false;
        }
        String trimmed = sentence.trim();
        int star = trimmed.indexOf('*');
        if (!trimmed.startsWith("$") || star < 1 || star + 3 != trimmed.length()) {
            return false;
        }
        int hi = hexDigit(trimmed.charAt(star + 1));
        int lo = hexDigit(trimmed.charAt(star + 2));
        if (hi < 0 || lo < 0) {
            return false;
        }
        int expected = (hi << 4) | lo;
        int actual = 0;
        for (int i = 1; i < star; i++) {
            actual ^= trimmed.charAt(i);
        }
        return actual == expected;
    }

    /** Parses NMEA hhmmss[.sss] + ddmmyy with strict non-lenient calendar checks. */
    public static Long parseRmcTimeDate(String time, String date) {
        Long raw = parseRawRmc(time, date);
        return raw == null ? null : GpsEpoch.correct(raw.longValue());
    }

    public static Long parseRawRmc(String time, String date) {
        if (time == null || date == null || date.length() != 6 || time.length() < 6) {
            return null;
        }
        if (!allDigits(date, 0, 6)) {
            return null;
        }
        int dd = parseTwoDigits(date, 0);
        int mo = parseTwoDigits(date, 2);
        int yy = parseTwoDigits(date, 4);
        int year = yy >= 80 ? 1900 + yy : 2000 + yy;
        return buildUtcMillis(year, mo, dd, time);
    }

    /** Parses NMEA ZDA time (hhmmss[.sss]) and 4-digit year/month/day directly. */
    public static Long parseZda(String time, String day, String month, String year) {
        Long raw = parseRawZda(time, day, month, year);
        return raw == null ? null : GpsEpoch.correct(raw.longValue());
    }

    public static Long parseRawZda(String time, String day, String month, String year) {
        if (time == null || day == null || month == null || year == null) {
            return null;
        }
        if (year.length() != 4 || day.length() < 1 || day.length() > 2
                || month.length() < 1 || month.length() > 2) {
            return null;
        }
        if (!allDigits(year, 0, 4) || !allDigits(day, 0, day.length())
                || !allDigits(month, 0, month.length())) {
            return null;
        }
        int y = Integer.parseInt(year);
        int m = Integer.parseInt(month);
        int d = Integer.parseInt(day);
        return buildUtcMillis(y, m, d, time);
    }

    private static Long buildUtcMillis(int year, int month, int day, String time) {
        if (time.length() < 6 || !allDigits(time, 0, 6)) {
            return null;
        }
        int ms = 0;
        if (time.length() > 6) {
            if (time.charAt(6) != '.') {
                return null;
            }
            int fracLen = time.length() - 7;
            if (fracLen == 0) return null;
            if (fracLen > 0) {
                if (!allDigits(time, 7, time.length())) {
                    return null;
                }
                String frac = fracLen > 3 ? time.substring(7, 10) : time.substring(7);
                while (frac.length() < 3) {
                    frac = frac + "0";
                }
                ms = Integer.parseInt(frac);
            }
        }
        int hh = parseTwoDigits(time, 0);
        int mm = parseTwoDigits(time, 2);
        int ss = parseTwoDigits(time, 4);
        if (hh > 23 || mm > 59 || ss > 59 || month < 1 || month > 12 || day < 1 || day > 31) {
            return null;
        }
        try {
            Calendar c = Calendar.getInstance(TimeZone.getTimeZone("UTC"));
            c.setLenient(false);
            c.clear();
            c.set(Calendar.YEAR, year);
            c.set(Calendar.MONTH, month - 1);
            c.set(Calendar.DAY_OF_MONTH, day);
            c.set(Calendar.HOUR_OF_DAY, hh);
            c.set(Calendar.MINUTE, mm);
            c.set(Calendar.SECOND, ss);
            c.set(Calendar.MILLISECOND, ms);
            long utc = c.getTimeInMillis();
            if (utc < MIN_UTC_MS || utc >= MAX_UTC_MS) {
                return null;
            }
            return Long.valueOf(utc);
        } catch (IllegalArgumentException e) {
            return null;
        }
    }

    private static boolean allDigits(String s, int start, int end) {
        for (int i = start; i < end; i++) {
            char ch = s.charAt(i);
            if (ch < '0' || ch > '9') {
                return false;
            }
        }
        return true;
    }

    private static int parseTwoDigits(String s, int offset) {
        return (s.charAt(offset) - '0') * 10 + (s.charAt(offset + 1) - '0');
    }

    private static int hexDigit(char ch) {
        if (ch >= '0' && ch <= '9') return ch - '0';
        if (ch >= 'a' && ch <= 'f') return ch - 'a' + 10;
        if (ch >= 'A' && ch <= 'F') return ch - 'A' + 10;
        return -1;
    }

    public static void main(String[] args) {
        // Checksum tests
        checkTrue(checksumOk("$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6A"));
        checkTrue(checksumOk("$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6A\r\n"));
        checkFalse(checksumOk("$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6B"));
        checkFalse(checksumOk("$GPRMC,123519,A*6AEXTRA"));
        checkFalse(checksumOk("GPRMC,123519*00"));
        checkFalse(checksumOk(null));

        // RMC strict calendar tests
        Long valid = parseRmcTimeDate("123045.5", "201126");
        checkTrue(valid != null && (valid.longValue() % 1000L) == 500L);
        Long leapDay = parseRmcTimeDate("000000.000", "290224");
        checkTrue(leapDay != null);
        checkTrue(parseRmcTimeDate("000000", "290226") == null); // 2026 not leap year
        checkTrue(parseRmcTimeDate("000000", "320126") == null); // invalid day 32
        checkTrue(parseRmcTimeDate("1230457", "201126") == null); // missing dot
        checkTrue(parseRmcTimeDate("123045.12x", "201126") == null); // non-digit fraction
        checkTrue(parseRmcTimeDate("123045", "230394") == null); // before MIN_UTC_MS

        // ZDA tests
        Long zda = parseZda("142536.25", "20", "11", "2026");
        checkTrue(zda != null && (zda.longValue() % 1000L) == 250L);
        checkTrue(parseZda("142536", "31", "02", "2026") == null);

        System.out.println("NmeaTimeParser: 15/15 PASS");
    }

    private static void checkTrue(boolean cond) {
        if (!cond) throw new AssertionError("Expected true");
    }

    private static void checkFalse(boolean cond) {
        if (cond) throw new AssertionError("Expected false");
    }
}
