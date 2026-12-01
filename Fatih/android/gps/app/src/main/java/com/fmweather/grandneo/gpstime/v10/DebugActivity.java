package com.fmweather.grandneo.gpstime.v10;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONObject;

/** Live same-process diagnostic UI for Grand Neo (API 17). */
public final class DebugActivity extends Activity {
    private final Handler uiHandler = new Handler(Looper.getMainLooper());
    private int uiSeq = 0;

    private TextView headerStatus;
    private TextView timeValue;
    private TextView timeMeta;
    private TextView satMeta;
    private TextView positionMeta;
    private TextView serviceMeta;
    private TextView errorView;

    private final Runnable pollTask = new Runnable() {
        @Override
        public void run() {
            renderSnapshot();
            uiHandler.postDelayed(this, 1000L);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(Color.parseColor("#111722"));
        scroll.setFillViewport(true);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(14);
        root.setPadding(pad, pad, pad, pad);
        scroll.addView(root);

        TextView title = new TextView(this);
        title.setText("FM GPS Time Bridge v10");
        title.setTextColor(Color.parseColor("#E8F1FF"));
        title.setTextSize(20f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        root.addView(title);

        headerStatus = new TextView(this);
        headerStatus.setText("Servis durumu okunuyor...");
        headerStatus.setTextColor(Color.parseColor("#7CE8C4"));
        headerStatus.setTextSize(13f);
        headerStatus.setPadding(0, dp(2), 0, dp(10));
        root.addView(headerStatus);

        // Time Card
        LinearLayout timeCard = card(root, "GNSS ZAMAN");
        timeValue = new TextView(this);
        timeValue.setText("--");
        timeValue.setTextColor(Color.WHITE);
        timeValue.setTextSize(18f);
        timeValue.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        timeCard.addView(timeValue);

        timeMeta = bodyText(timeCard);

        // Controls row 1: Start / Stop
        LinearLayout row1 = buttonRow(root);
        addButton(row1, "Başlat", "#1D6F42", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                sendCommand("start", -1L);
            }
        });
        addButton(row1, "Durdur", "#8B2635", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                sendCommand("stop", -1L);
            }
        });

        // Controls row 2: Interval presets
        LinearLayout row2 = buttonRow(root);
        addButton(row2, "1 sn", "#263B5E", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                sendCommand("configure", 1000L);
            }
        });
        addButton(row2, "10 sn", "#263B5E", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                sendCommand("configure", 10000L);
            }
        });
        addButton(row2, "60 sn", "#263B5E", new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                sendCommand("configure", 60000L);
            }
        });

        positionMeta = bodyText(card(root, "GPS KONUM"));

        // Satellite & NMEA card
        LinearLayout satCard = card(root, "UYDU VE NMEA");
        satMeta = bodyText(satCard);

        // Service & Power card
        LinearLayout svcCard = card(root, "SERVİS VE GÜÇ");
        serviceMeta = bodyText(svcCard);

        errorView = new TextView(this);
        errorView.setTextColor(Color.parseColor("#FF8A80"));
        errorView.setTextSize(12f);
        errorView.setPadding(dp(4), dp(8), dp(4), dp(4));
        root.addView(errorView);

        setContentView(scroll);
    }

    @Override
    protected void onResume() {
        super.onResume();
        renderSnapshot();
        uiHandler.removeCallbacks(pollTask);
        uiHandler.postDelayed(pollTask, 1000L);
    }

    @Override
    protected void onPause() {
        uiHandler.removeCallbacks(pollTask);
        super.onPause();
    }

    private void sendCommand(String action, long intervalMs) {
        Intent i = new Intent(this, GpsTimeService.class);
        i.putExtra("action", action);
        i.putExtra("request_id", "ui_" + action + "_" + (++uiSeq));
        i.putExtra("sequence", uiSeq);
        if (intervalMs > 0L) {
            i.putExtra("interval_ms", intervalMs);
        }
        startService(i);
        uiHandler.postDelayed(new Runnable() {
            @Override
            public void run() {
                renderSnapshot();
            }
        }, 250L);
    }

    private void renderSnapshot() {
        JSONObject s = GpsTimeService.uiSnapshot();
        if (s == null) {
            headerStatus.setText("Servis aktif değil · Başlat'a dokun");
            headerStatus.setTextColor(Color.parseColor("#FFCA64"));
            timeValue.setText("UNAVAILABLE");
            timeMeta.setText("Henüz servis örneği yok. ADB veya Başlat ile servisi başlatın.");
            positionMeta.setText("Konum yok");
            satMeta.setText("-");
            serviceMeta.setText("Çalışıyor: hayır");
            errorView.setText("");
            return;
        }

        boolean running = s.optBoolean("running", false);
        String source = s.optString("time_source", "UNAVAILABLE");
        String quality = s.optString("time_quality", "UNAVAILABLE");
        boolean auth = s.optBoolean("time_is_authoritative_utc", false);
        String estUtc = s.isNull("time_estimated_utc") ? "--" : s.optString("time_estimated_utc", "--");
        String fixAge = s.isNull("time_monotonic_fix_age_ms")
            ? "--"
            : (s.optLong("time_monotonic_fix_age_ms") / 1000L) + " sn";
        String rollover = s.isNull("time_rollover_weeks") ? "--" : s.optLong("time_rollover_weeks") + " hafta";
        String nmeaAge = s.isNull("time_nmea_observation_age_ms") ? "--" : s.optLong("time_nmea_observation_age_ms") + " ms";

        headerStatus.setText((running ? "ÇALIŞIYOR" : "DURDU") + " · " + source + " (" + quality + ")");
        headerStatus.setTextColor(auth ? Color.parseColor("#4CE0B3") : Color.parseColor("#FFCA64"));
        timeValue.setText(estUtc);
        timeMeta.setText(
            "Bağımsız doğrulanmış UTC: " + (auth ? "EVET" : "HAYIR")
                + "\nFix yaşı: " + fixAge
                + " · Rollover: " + rollover
                + "\nNMEA gözlem yaşı: " + nmeaAge
                + "\nKabul/Red fix: " + s.optLong("time_anchor_valid_location_count")
                + " / " + s.optLong("time_anchor_rejected_location_count")
                + "\nAynı boot UUID: " + (s.optBoolean("time_boot_matches_saved_anchor") ? "evet" : "hayır")
        );

        JSONObject pos = s.optJSONObject("position");
        if (pos != null && pos.optBoolean("valid", false)) {
            positionMeta.setText(pos.optDouble("latitude") + ", " + pos.optDouble("longitude")
                + "\nDoğruluk: " + pos.optDouble("accuracy_m") + " m · Yaş: " + pos.optLong("fix_age_ms") + " ms");
        } else {
            positionMeta.setText(pos == null ? "Konum yok" : pos.optString("state", "NO_FIX"));
        }
        satMeta.setText(
            "Görünür / Fix: " + s.optInt("satellites_visible")
                + " / " + s.optInt("satellites_used_in_fix")
                + " · Max SNR: " + s.optDouble("strongest_satellite_snr_db", 0.0)
                + "\nEfemeris / Almanak: " + s.optInt("satellites_with_ephemeris")
                + " / " + s.optInt("satellites_with_almanac")
                + "\nNMEA toplam: " + s.optInt("nmea_raw_total")
                + " · RMC geçerli/geçersiz: " + s.optInt("nmea_rmc_valid")
                + "/" + s.optInt("nmea_rmc_invalid")
                + "\nChecksum ok/hata/yok: " + s.optInt("nmea_checksum_valid")
                + "/" + s.optInt("nmea_checksum_invalid")
                + "/" + s.optInt("nmea_checksum_missing")
        );

        serviceMeta.setText(
            "Güncelleme aralığı: " + (s.optLong("gps_update_interval_ms") / 1000L) + " sn"
                + " (" + s.optString("gps_interval_config_result", "-") + ")"
                + "\nWakeLock: " + (s.optBoolean("wake_lock_held") ? "tutuluyor (90s yenilemeli)" : "serbest")
                + "\nGPS sağlayıcı: " + (s.optBoolean("gps_provider_enabled") ? "açık" : "kapalı")
                + "\nSon komut: " + s.optString("last_action", "-")
        );

        String err = s.optString("last_error", "");
        errorView.setText(err.length() > 0 ? "Son hata: " + err : "");
    }

    private LinearLayout card(LinearLayout parent, String heading) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(Color.parseColor("#1B2433"));
        bg.setCornerRadius(dp(8));
        bg.setStroke(dp(1), Color.parseColor("#2B3A52"));
        box.setBackgroundDrawable(bg);
        int p = dp(12);
        box.setPadding(p, p, p, p);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(10);
        box.setLayoutParams(lp);

        TextView h = new TextView(this);
        h.setText(heading);
        h.setTextColor(Color.parseColor("#8FA8C8"));
        h.setTextSize(11f);
        h.setTypeface(Typeface.DEFAULT_BOLD);
        h.setPadding(0, 0, 0, dp(4));
        box.addView(h);

        parent.addView(box);
        return box;
    }

    private TextView bodyText(LinearLayout parent) {
        TextView tv = new TextView(this);
        tv.setTextColor(Color.parseColor("#DCE6F5"));
        tv.setTextSize(13f);
        tv.setPadding(0, dp(4), 0, 0);
        parent.addView(tv);
        return tv;
    }

    private LinearLayout buttonRow(LinearLayout parent) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(8);
        row.setLayoutParams(lp);
        parent.addView(row);
        return row;
    }

    private void addButton(LinearLayout row, String label, String hexBg, View.OnClickListener click) {
        Button b = new Button(this);
        b.setText(label);
        b.setTextColor(Color.WHITE);
        b.setTextSize(13f);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(Color.parseColor(hexBg));
        bg.setCornerRadius(dp(6));
        b.setBackgroundDrawable(bg);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
            0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f);
        lp.leftMargin = dp(3);
        lp.rightMargin = dp(3);
        b.setLayoutParams(lp);
        b.setOnClickListener(click);
        row.addView(b);
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
}
