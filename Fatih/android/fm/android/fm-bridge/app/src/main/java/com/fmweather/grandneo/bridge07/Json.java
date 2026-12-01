package com.fmweather.grandneo.bridge07;

import org.json.JSONObject;

final class Json {
    static JSONObject object(Object... pairs) {
        JSONObject o = new JSONObject();
        try {
            for (int i = 0; i < pairs.length; i += 2) {
                o.put(String.valueOf(pairs[i]), pairs[i + 1] == null ? JSONObject.NULL : pairs[i + 1]);
            }
        } catch (Exception e) { throw new IllegalArgumentException(e); }
        return o;
    }
    static String bounded(String s, int max) {
        if (s == null) return null;
        return s.length() <= max ? s : s.substring(0, max);
    }
}
