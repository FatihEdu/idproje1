package com.fmweather.grandneo.bridge07;

import android.app.Notification;
import android.app.ActivityManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.PowerManager;
import android.os.SystemClock;
import java.io.FileDescriptor;
import java.io.PrintWriter;
import java.util.LinkedHashMap;
import java.util.ArrayDeque;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;
import org.json.JSONArray;
import org.json.JSONObject;

public final class FmService extends Service {
    private static volatile FmService active;
    private HandlerThread thread;
    private Handler worker;
    private SamsungFm fm;
    private DigitalAudio digital;
    private EventJournal journal;
    private SharedPreferences desired;
    private PowerManager.WakeLock wake;
    private final String session = UUID.randomUUID().toString();
    private final LinkedHashMap<String,JSONObject> responses = new LinkedHashMap<String,JSONObject>();
    private final AtomicInteger pendingEvents = new AtomicInteger();
    private volatile StatusObservation<JSONObject> observation=new StatusObservation<JSONObject>(null,-1);
    private volatile JSONObject statusError;
    private volatile String controlInFlight;
    private volatile JSONObject lastError;
    private volatile long heartbeat;
    private volatile boolean closing;
    private volatile long callbackQueueDrops;
    private volatile long wakeAcquiredAt=-1, notificationAt=-1, queuedCount, overflowCount;
    private boolean uiVisible;
    private boolean stateInitialized;
    private volatile Boolean systemForeground;
    private volatile String foregroundCheckError;
    private volatile boolean foregroundRequested;
    private final ArrayDeque<JSONObject> recentEvents=new ArrayDeque<JSONObject>();
    private final Runnable uiPoll=new Runnable(){public void run(){
        if(closing || !uiVisible)return;
        try {readStatus();updateNotification(false);}
        catch(Exception e) {statusError=error("STATUS_ERROR",e);lastError=statusError;observation=new StatusObservation<JSONObject>(null,-1);}
        if(!closing && uiVisible)worker.postDelayed(this,1000);
    }};
    private final Runnable renew = new Runnable() {
        public void run() {
            if (closing) return;
            if (desired.getBoolean("running",false)) {
                try { holdWake(); } catch (RuntimeException e) { lastError=error("WAKE_LOCK_ERROR",e); }
            } else if (wake.isHeld()) wake.release();
            worker.postDelayed(this,30000);
        }
    };
    @Override public void onCreate() {
        super.onCreate();
        desired=getSharedPreferences("desired",MODE_PRIVATE);
        digital=DigitalAudio.obtain(this);
        journal=new EventJournal(this);
        PowerManager pm=(PowerManager)getSystemService(POWER_SERVICE);
        wake=pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"FMWeather:Bridge");
        wake.setReferenceCounted(false);
        thread=new HandlerThread("fm-binder-commands");thread.start();worker=new Handler(thread.getLooper());
        fm=new SamsungFm(new SamsungFm.Sink(){
            public void event(final String kind, final JSONObject payload) {
                if (closing) return;
                if (pendingEvents.incrementAndGet()>256) { pendingEvents.decrementAndGet(); callbackQueueDrops++; return; }
                worker.post(new Runnable(){public void run(){
                    try {
                        JSONObject event=journal.append(session,kind,payload);
                        if(event!=null) {
                            queuedCount++;
                            synchronized(recentEvents) {
                                recentEvents.addFirst(event);
                                while(recentEvents.size()>24)recentEvents.removeLast();
                            }
                        } else overflowCount=journal.overflow();
                    } catch(RuntimeException e){lastError=error("JOURNAL_ERROR",e);}
                    finally {pendingEvents.decrementAndGet();}
                    try{updateNotification(false);}catch(RuntimeException e){lastError=error("NOTIFICATION_ERROR",e);}
                }});
            }
            public void died() { digital.shutdown();observation=new StatusObservation<JSONObject>(null,-1);statusError=Json.object("code","FM_BINDER_DEAD","message","FMPlayer binder died");lastError=statusError; }
        },this);
        updateNotification(true);
        active=this;
        worker.post(new Runnable(){public void run(){
            if(desired.getInt("audio_contract",0)<1){
                SharedPreferences.Editor edit=desired.edit().putInt("audio_contract",1);
                if(desired.contains("volume")){
                    long legacy=desired.getLong("volume",0);edit.putLong("legacy_native_volume",legacy);
                    // A legacy positive tuner gain was not the Android playback volume.
                    // Preserve an intentional zero; otherwise keep the current stream level.
                    if(legacy>0)edit.remove("volume");
                }
                edit.commit();
            }
            queuedCount=journal.count();overflowCount=journal.overflow();checkForeground();
            if(desired.contains("running")){restore();stateInitialized=true;}
        }});
        worker.post(renew);
    }
    private void holdWake() {wake.acquire(90000);wakeAcquiredAt=SystemClock.elapsedRealtime();}
    private void checkForeground() {
        try {
            ActivityManager manager=(ActivityManager)getSystemService(ACTIVITY_SERVICE);
            systemForeground=null;
            for(ActivityManager.RunningServiceInfo info:manager.getRunningServices(200)) {
                if(getPackageName().equals(info.service.getPackageName()) && FmService.class.getName().equals(info.service.getClassName())) {
                    systemForeground=Boolean.valueOf(info.foreground);break;
                }
            }
            foregroundCheckError=null;
        } catch(RuntimeException e){systemForeground=null;foregroundCheckError=Json.bounded(e.toString(),250);}
    }
    private void updateNotification(boolean force) {
        long now=SystemClock.elapsedRealtime();
        if(!force && notificationAt>=0 && now-notificationAt<2000)return;
        StatusObservation<JSONObject> observed=observation;JSONObject status=observed.value;
        boolean fresh=observed.ageAt(now)>=0 && observed.ageAt(now)<=5000;
        String text=status==null || !fresh?"Köprü hazır · Canlı durum için dokun":status.optBoolean("on")?"FM açık · "+frequencyText(status.optLong("frequency_khz")):"FM kapalı · Köprü hazır";
        PendingIntent open=PendingIntent.getActivity(this,0,new Intent(this,DebugActivity.class),PendingIntent.FLAG_UPDATE_CURRENT);
        Intent stop=new Intent(this,FmService.class).putExtra("action","stop")
            .putExtra("request_id","notification_"+now).putExtra("sequence",0);
        PendingIntent stopAction=PendingIntent.getService(this,7,stop,PendingIntent.FLAG_UPDATE_CURRENT);
        Notification n=new Notification.Builder(this).setSmallIcon(R.drawable.ic_notification)
            .setContentTitle("FM Weather · 0.7r8").setContentText(text)
            .setSubText("Servis çalışıyor · Dokun: canlı durum")
            .setContentIntent(open).setOngoing(true).setAutoCancel(false).setOnlyAlertOnce(true).setShowWhen(false)
            .setPriority(Notification.PRIORITY_DEFAULT)
            .addAction(R.drawable.ic_notification,"FM kapat",stopAction).build();
        startForeground(7,n);foregroundRequested=true;notificationAt=now;
    }
    static String frequencyText(long khz) {return String.format(java.util.Locale.US,"%.3f MHz",khz/1000.0).replace('.',',');}
    /** Same-process UI only: no exported Binder, no ADB, no disk or FM transaction here. */
    static JSONObject uiSnapshot() {FmService service=active;return service==null?null:service.snapshot(false);}
    static void uiVisible(final boolean visible) {
        final FmService service=active;if(service==null || service.closing)return;
        service.worker.post(new Runnable(){public void run(){
            service.uiVisible=visible;service.worker.removeCallbacks(service.uiPoll);
            if(visible && !service.closing)service.worker.post(service.uiPoll);
        }});
    }
    private void readStatus() throws Exception {
        supported();
        JSONObject status=fm.status();
        if(!status.optBoolean("on") && digital.active())digital.shutdown();
        if(desired.getBoolean("running",false) && desired.getBoolean("rds",false)
                && status.optBoolean("on") && status.optBoolean("rds_enabled") && !status.optBoolean("rds_listener_registered")) {
            fm.listen();fm.rds(true);status=fm.status();
        }
        observation=new StatusObservation<JSONObject>(status,SystemClock.elapsedRealtime());
        JSONObject previous=statusError;statusError=null;if(previous!=null && lastError==previous)lastError=null;
    }
    private void startRadio() throws Exception {
        desired.edit().putBoolean("running",true).commit();holdWake();
        long frequency=desired.getLong("frequency",103000);
        RadioStartup.apply(fm,frequency,desired.getBoolean("rds",false),
            desired.contains("speaker")?Boolean.valueOf(desired.getBoolean("speaker",false)):null,
            desired.contains("volume")?Long.valueOf(desired.getLong("volume",0)):null);
    }
    @Override public int onStartCommand(final Intent intent,int flags,int startId) {
        if (intent == null) {
            worker.post(new Runnable(){public void run(){if(!stateInitialized){restore();stateInitialized=true;}}});
        } else {
            final String action=intent.getStringExtra("action");
            final String id=intent.getStringExtra("request_id");
            final int sequence=intent.getIntExtra("sequence",-1);
            if (id == null || !id.matches("[A-Za-z0-9_-]{1,64}") || action == null || sequence<0) {
                lastError=Json.object("code","INVALID_COMMAND","message","request_id, sequence ve action gerekli");
                return START_STICKY;
            }
            synchronized(responses) { if(responses.containsKey(id)) return START_STICKY; }
            worker.post(new Runnable(){public void run(){execute(action,id,sequence,intent);}});
        }
        return START_STICKY;
    }
    private void supported() {
        if(Build.VERSION.SDK_INT!=17 || !"GT-I9060".equals(Build.MODEL)) throw new IllegalStateException("UNSUPPORTED_DEVICE");
    }
    private void restore() {
        try {
            supported();
            if(desired.getBoolean("running",false)) {
                startRadio();
            } else if(desired.contains("running"))fm.power(false);
            readStatus();updateNotification(true);checkForeground();
        } catch(Exception e) {observation=new StatusObservation<JSONObject>(null,-1);lastError=error("RESTORE_ERROR",e);statusError=lastError;}
    }
    private void execute(String action,String id,int sequence,Intent intent) {
        if(closing)return;
        JSONObject failure=null;
        boolean control=!("status".equals(action)||"ping".equals(action)||"ack".equals(action)||"listen".equals(action));
        if(control)controlInFlight=action;
        try {
            supported();
            if ("start".equals(action)) {
                digital.stop();startRadio();
            } else if ("stop".equals(action)) {
                desired.edit().putBoolean("running",false).commit();
                try {digital.stop();} finally {try {fm.power(false);} finally {if(wake.isHeld())wake.release();}}
            } else if ("tune".equals(action)) {
                long khz=intent.getLongExtra("frequency_khz",-1);
                if(khz<87500 || khz>108000 || khz%50!=0)throw new IllegalArgumentException("INVALID_FREQUENCY");
                digital.stop();fm.tune(khz);desired.edit().putLong("frequency",khz).commit();
                fm.rds(desired.getBoolean("rds",false));
            } else if ("rds_on".equals(action)||"rds_off".equals(action)) {
                boolean enabled="rds_on".equals(action);fm.rds(enabled);desired.edit().putBoolean("rds",enabled).commit();
            } else if ("af_on".equals(action)||"af_off".equals(action)) {
                fm.af("af_on".equals(action));
            } else if ("af_cancel".equals(action)) {
                fm.cancelAf();
            } else if ("audio_speaker".equals(action)||"audio_headset".equals(action)||"audio_phone_speaker".equals(action)||"audio_wired_headset".equals(action)) {
                digital.stop();boolean speaker="audio_speaker".equals(action)||"audio_phone_speaker".equals(action);fm.speaker(speaker);desired.edit().putBoolean("speaker",speaker).commit();
            } else if ("audio_bluetooth".equals(action)) {
                throw new IllegalStateException("BLUETOOTH_MODE_REMOVED");
            } else if ("audio_stream_start".equals(action)||"audio_record_start".equals(action)) {
                if(!fm.status().optBoolean("on"))throw new IllegalStateException("FM_NOT_RUNNING");
                boolean record="audio_record_start".equals(action);
                if(record?digital.streamActive():digital.recordActive())throw new IllegalStateException("DIGITAL_MODE_BUSY");
                if(record&&digital.recordActive())throw new IllegalStateException("DIGITAL_ALREADY_RUNNING");
                digital.stop();fm.speaker(false);desired.edit().putBoolean("speaker",false).commit();
                digital.start(record?"record":"stream");
            } else if ("audio_record_stop".equals(action)) {
                if(digital.streamActive())throw new IllegalStateException("DIGITAL_MODE_BUSY");
                digital.stop();
                if(digital.snapshot().isNull("recording_pending"))throw new IllegalStateException("RECORD_NO_PENDING_FILE");
            } else if ("audio_record_save".equals(action)) {
                digital.saveRecording(intent.getStringExtra("recording_id"),intent.getStringExtra("filename"));
            } else if ("audio_stream_stop".equals(action)||"audio_digital_stop".equals(action)) {
                digital.stop();
            } else if ("volume".equals(action)) {
                long volume=intent.getLongExtra("volume",-1);fm.volume(volume);desired.edit().putLong("volume",volume).commit();
            } else if ("listen".equals(action)) {
                fm.listen();
            } else if ("ack".equals(action)) {
                journal.acknowledge(intent.getLongExtra("ack_seq",-1));
                queuedCount=journal.count();
            } else if (!"status".equals(action) && !"ping".equals(action)) {
                throw new IllegalArgumentException("INVALID_ACTION");
            }
            readStatus();
            heartbeat=sequence;lastError=null;
        } catch(Exception e) {
            String code=e instanceof SecurityException ? (action.startsWith("rds_")?"RDS_PERMISSION_ERROR":"FM_PERMISSION_ERROR")
                : e instanceof android.os.RemoteException ? "FM_BINDER_DEAD"
                : e instanceof IllegalArgumentException ? "INVALID_COMMAND"
                : String.valueOf(e.getMessage()).matches("[A-Z_]+") ? e.getMessage() : "FM_ERROR";
            failure=error(code,e);lastError=failure;
            try {readStatus();}catch(Exception ignored){observation=new StatusObservation<JSONObject>(null,-1);statusError=failure;}
        }
        if(control)controlInFlight=null;
        JSONObject response=Json.object("request_id",id,"sequence",sequence,"action",action,"ok",failure==null,
            "error",failure,"completed_monotonic_ms",SystemClock.elapsedRealtime());
        synchronized(responses) {
            responses.put(id,response);
            while(responses.size()>64)responses.remove(responses.keySet().iterator().next());
        }
        try {updateNotification(true);checkForeground();}catch(RuntimeException e){lastError=error("NOTIFICATION_ERROR",e);}
    }
    private static JSONObject error(String code,Exception e) {
        return Json.object("code",code,"message",Json.bounded(e.toString(),500));
    }
    private static Long ageOf(boolean active,long at,long now){return active && at>=0 && now>=at?Long.valueOf(now-at):null;}
    private static JSONArray tags(int[] values){if(values==null)return null;JSONArray result=new JSONArray();for(int v:values)result.put(v);return result;}
    private JSONObject snapshot(boolean includeJournal) {
        try {
            StatusObservation<JSONObject> observed=observation;
            RdsState.Snapshot rds=fm.rdsSnapshot();
            long now=SystemClock.elapsedRealtime();long age=observed.ageAt(now);
            JSONObject status=observed.value==null?null:new JSONObject(observed.value.toString());
            boolean rdsActive=status!=null && status.optBoolean("on") && status.optBoolean("rds_enabled")
                && status.optBoolean("rds_listener_registered") && rds.receiving && rds.frequency==status.optLong("frequency_khz");
            if(status!=null){
                status.put("rds_content_state",rdsActive && rds.received?"received":"not_received");
                status.put("rds_requested",desired.getBoolean("rds",false));
                status.put("rds_reception_state",!status.optBoolean("on")?"FM_OFF":!status.optBoolean("rds_enabled")?"DISABLED":!rdsActive?"NOT_ARMED":rds.anyAt<0?"WAITING":now-rds.anyAt>15000?"STALE":"RECEIVING");
            }
            JSONArray replies=new JSONArray(),events=new JSONArray();
            synchronized(responses){for(JSONObject response:responses.values())replies.put(response);}
            if(includeJournal)events=journal.page();
            else synchronized(recentEvents){for(JSONObject event:recentEvents)events.put(event);}
            return Json.object("protocol",1,"bridge_version","0.7.8","session_id",session,
                "heartbeat_seq",heartbeat,"monotonic_ms",now,"fm",status,"responses",replies,"events",events,
                "journal_overflow",includeJournal?journal.overflow():overflowCount,"journal_queued",queuedCount,
                "digital_audio",digital.snapshot(),"callback_queue_drops",callbackQueueDrops,"last_error",lastError,"app_uid",getApplicationInfo().uid,
                "status_observed_monotonic_ms",observed.observedAt,"status_age_ms",age<0?null:Long.valueOf(age),
                "status_error",statusError,"control_in_flight",controlInFlight,
                "service",Json.object("foreground_requested",foregroundRequested,"system_foreground",systemForeground,
                    "foreground_check_error",foregroundCheckError,"notification_id",7,"notification_monotonic_ms",notificationAt,
                    "wake_lock_held",wake.isHeld(),"wake_lock_last_acquired_ms",wakeAcquiredAt,
                    "wake_lock_timeout_ms",90000,"wake_lock_renew_interval_ms",30000,"desired_running",desired.getBoolean("running",false)),
                "rds",Json.object("ps",rdsActive?rds.ps:null,"rt",rdsActive?rds.rt:null,"frequency_khz",rds.frequency,
                    "last_content_monotonic_ms",rdsActive?rds.contentAt:-1,"content_age_ms",!rdsActive || rds.contentAt<0 || now<rds.contentAt?null:Long.valueOf(now-rds.contentAt),
                    "ps_observed_monotonic_ms",rdsActive?rds.psAt:-1,"rt_observed_monotonic_ms",rdsActive?rds.rtAt:-1,
                    "receiving",rdsActive,
                    "ps_age_ms",ageOf(rdsActive,rds.psAt,now),"rt_age_ms",ageOf(rdsActive,rds.rtAt,now),
                    "last_any_monotonic_ms",rdsActive?rds.anyAt:-1,"last_any_age_ms",ageOf(rdsActive,rds.anyAt,now),
                    "rt_plus_tags",rdsActive?tags(rds.rtPlus):null,"rt_plus_observed_monotonic_ms",rdsActive?rds.rtPlusAt:-1,"rt_plus_age_ms",ageOf(rdsActive,rds.rtPlusAt,now),
                    "pi",rdsActive?rds.pi:null,"ecc",rdsActive?rds.ecc:null,"pi_ecc_observed_monotonic_ms",rdsActive?rds.piEccAt:-1,"pi_age_ms",ageOf(rdsActive,rds.piEccAt,now),"ecc_age_ms",ageOf(rdsActive,rds.piEccAt,now),
                    "af_started_monotonic_ms",rdsActive?rds.afStartedAt:-1,"af_started_age_ms",ageOf(rdsActive,rds.afStartedAt,now),
                    "af_received_frequency_khz",rdsActive?rds.afFrequency:null,"af_received_monotonic_ms",rdsActive?rds.afReceivedAt:-1,"af_received_age_ms",ageOf(rdsActive,rds.afReceivedAt,now),
                    "af_list",null,"af_list_age_ms",null,"af_list_supported",false,"ct",null,"ct_age_ms",null,"ct_supported",false,"raw_blocks_supported",false,
                    "unscoped_callback_station_verified",false),
                "permissions",Json.object("access_fm_receiver",getPackageManager().checkPermission("android.permission.ACCESS_FM_RECEIVER",getPackageName())==PackageManager.PERMISSION_GRANTED,
                    "modify_audio_settings",getPackageManager().checkPermission("android.permission.MODIFY_AUDIO_SETTINGS",getPackageName())==PackageManager.PERMISSION_GRANTED,
                    "wake_lock",getPackageManager().checkPermission("android.permission.WAKE_LOCK",getPackageName())==PackageManager.PERMISSION_GRANTED));
        }catch(Exception e){throw new IllegalStateException("Snapshot failed",e);}
    }
    @Override protected void dump(FileDescriptor fd,PrintWriter writer,String[] args) {
        // ActivityManager enforces DUMP before dispatching here. On API17,
        // ActivityThread posts this callback to the app's main thread: the
        // original shell Binder identity is no longer available. Checking
        // checkCallingOrSelfPermission here would check our own app instead.
        // onBind returns null; service commands remain DUMP-protected in XML.
        try {
            writer.println("FMWEATHER_JSON:"+snapshot(true).toString());
        } catch(RuntimeException e) {writer.println("FMWEATHER_JOURNAL_ERROR:"+e.toString());}
    }
    @Override public IBinder onBind(Intent intent) {return null;}
    @Override public void onDestroy() {
        closing=true;
        digital.shutdown();
        active=null;foregroundRequested=false;
        if(wake.isHeld())wake.release();
        worker.removeCallbacks(renew);
        uiVisible=false;worker.removeCallbacks(uiPoll);
        worker.post(new Runnable(){public void run(){
            try{fm.close();}catch(Exception ignored){}
            journal.close();thread.quit();
        }});
        stopForeground(true);super.onDestroy();
    }
}
