package com.fmweather.grandneo.gpstime.v10;

import android.content.Context;
import android.content.SharedPreferences;
import android.location.Location;
import android.os.SystemClock;
import java.io.BufferedReader;
import java.io.FileReader;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;
import org.json.JSONObject;

/** Same-boot holdover only. The Android wall/RTC clock is never a time input. */
public final class TimeKeeper {
    private static final String PREFS="fm_gps_anchor_v09";
    private static final long SAVE_PERIOD_MS=60000L;
    private final SharedPreferences prefs;
    private final String bootIdentity;
    private final ClockPolicy clock=new ClockPolicy();
    private long lastWrite=-1, writes, validLocations, rejectedLocations, acceptedNmea;
    private long lastAccuracyMm=-1;
    private boolean restored,persisted;
    private String lastRejectReason="",lastPersistError="";
    public TimeKeeper(Context context) {
        prefs=context.getSharedPreferences(PREFS,Context.MODE_PRIVATE);
        bootIdentity=readBoot();
        try {
            if (!bootIdentity.isEmpty() && bootIdentity.equals(prefs.getString("boot",""))) {
                clock.restore(read("fix"),read("nmea"),SystemClock.elapsedRealtime());
                restored=clock.fix()!=null || clock.nmea()!=null;
                persisted=restored;
                writes=prefs.getLong("writes",0);
            }
        } catch (RuntimeException e) { lastPersistError=e.toString(); }
    }
    private static String readBoot() {
        try {
            BufferedReader r=new BufferedReader(new FileReader("/proc/sys/kernel/random/boot_id"));
            try { String s=r.readLine(); return s!=null && s.trim().matches("[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")?s.trim():""; }
            finally {r.close();}
        } catch(Exception e){return "";}
    }
    private ClockPolicy.Anchor read(String key){
        if(!prefs.contains(key+"_raw"))return null;
        return new ClockPolicy.Anchor(prefs.getLong(key+"_raw",0),prefs.getLong(key+"_utc",0),prefs.getLong(key+"_mono",-1),prefs.getString(key+"_origin",""));
    }
    private void write(SharedPreferences.Editor e,String key,ClockPolicy.Anchor a){
        if(a==null){e.remove(key+"_raw").remove(key+"_utc").remove(key+"_mono").remove(key+"_origin");return;}
        e.putLong(key+"_raw",a.raw).putLong(key+"_utc",a.utc).putLong(key+"_mono",a.mono).putString(key+"_origin",a.origin);
    }
    private void save(long now){
        if(bootIdentity.isEmpty())return;
        if(lastWrite>=0 && now-lastWrite<SAVE_PERIOD_MS)return;
        try{
            SharedPreferences.Editor e=prefs.edit();
            e.putString("boot",bootIdentity).putLong("writes",writes+1);
            write(e,"fix",clock.fix());write(e,"nmea",clock.nmea());
            if(e.commit()){writes++;lastWrite=now;persisted=true;lastPersistError="";}
            else lastPersistError="commit returned false";
        }catch(RuntimeException e){lastPersistError=e.toString();}
    }
    public synchronized boolean accept(Location l){
        if(l==null || !"gps".equals(l.getProvider()) || !clock.acceptFix(l.getTime(),l.getElapsedRealtimeNanos()/1000000L,SystemClock.elapsedRealtime())){
            rejectedLocations++;lastRejectReason="INVALID_OR_STALE_GPS_LOCATION";return false;
        }
        validLocations++;lastRejectReason="";
        lastAccuracyMm=l.hasAccuracy()?(long)(l.getAccuracy()*1000f):-1;
        save(SystemClock.elapsedRealtime());return true;
    }
    public synchronized long correctedFixUtc(){return clock.fix().utc;}
    public synchronized boolean acceptNmea(String s,long mono){
        if(!clock.acceptNmea(s,mono))return false;
        acceptedNmea++;save(mono);return true;
    }
    public synchronized ClockPolicy.Anchor nmeaAnchor(){return clock.nmea();}
    private static String iso(long t){SimpleDateFormat f=new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSS'Z'",Locale.US);f.setTimeZone(TimeZone.getTimeZone("UTC"));return f.format(new Date(t));}
    private static Object age(ClockPolicy.Anchor a,long now){return a==null || a.age(now)==Long.MAX_VALUE?JSONObject.NULL:Long.valueOf(a.age(now));}
    public synchronized void append(JSONObject o,long now)throws Exception{
        ClockPolicy.Anchor a=clock.choose(now),f=clock.fix(),n=clock.nmea();
        String quality=clock.quality(a,now);
        boolean freshFix="GNSS_FIX_TIME".equals(quality);
        o.put("time_source",a==null?"UNAVAILABLE":a==f?"GPS_MONOTONIC":"NMEA_MONOTONIC");
        o.put("time_quality",quality);
        o.put("time_estimated_utc",a==null?JSONObject.NULL:iso(a.utc+a.age(now)));
        o.put("time_estimate_usable",a!=null);
        o.put("time_is_authoritative_utc",false);
        o.put("time_accuracy_bound_ms",JSONObject.NULL);
        o.put("time_last_verified_sync_age_ms",JSONObject.NULL);
        o.put("time_reference_is_fresh_gps",freshFix);
        o.put("time_monotonic_fix_age_ms",age(f,now));
        o.put("time_nmea_observation_age_ms",age(n,now));
        o.put("time_anchor_age_ms",age(a,now));
        o.put("time_anchor_origin",a==null?JSONObject.NULL:a.origin);
        o.put("time_anchor_raw_utc",a==null?JSONObject.NULL:iso(a.raw));
        o.put("time_anchor_gps_utc",a==null?JSONObject.NULL:iso(a.utc));
        o.put("time_anchor_elapsed_ms",a==null?JSONObject.NULL:Long.valueOf(a.mono));
        o.put("time_rollover_weeks",a==null?JSONObject.NULL:Integer.valueOf(GpsEpoch.weeks(a.raw,a.utc)));
        o.put("time_nmea_accepted_count",acceptedNmea);
        o.put("time_anchor_valid_location_count",validLocations);
        o.put("time_anchor_rejected_location_count",rejectedLocations);
        o.put("time_anchor_last_reject_reason",lastRejectReason);
        o.put("time_anchor_location_accuracy_mm",lastAccuracyMm<0?JSONObject.NULL:Long.valueOf(lastAccuracyMm));
        o.put("time_anchor_persisted",persisted);
        o.put("time_anchor_restored",restored);
        o.put("time_anchor_persist_writes",writes);
        o.put("time_anchor_persist_error",lastPersistError);
        o.put("time_boot_identity_method",bootIdentity.isEmpty()?"unavailable":"kernel_boot_uuid");
        o.put("time_boot_uuid_available",!bootIdentity.isEmpty());
        o.put("time_boot_matches_saved_anchor",!bootIdentity.isEmpty() && persisted);
        o.put("time_monotonic_continuity_proven",a!=null);
        o.put("time_holdover_limit_ms",ClockPolicy.HOLDOVER_LIMIT_MS);
        o.put("time_rtc_offset_at_fix_ms",JSONObject.NULL);
        o.put("time_rtc_estimate_utc",JSONObject.NULL);
        o.put("time_rtc_fallback_unverified",false);
        o.put("time_wall_clock_used_for_estimate",false);
    }
}
