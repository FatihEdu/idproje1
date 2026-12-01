package com.fmweather.grandneo.bridge07;

import android.content.Context;
import android.os.Binder;
import android.os.IBinder;
import android.os.IInterface;
import android.os.Parcel;
import android.os.RemoteException;
import android.os.SystemClock;
import org.json.JSONArray;
import org.json.JSONObject;

/** Device-specific constants independently read from the supplied framework2.odex. */
final class SamsungFm implements RadioStartup.Tuner {
    static final String PLAYER = "com.samsung.media.fmradio.internal.IFMPlayer";
    static final String EVENTS = "com.samsung.media.fmradio.internal.IFMEventListener";
    interface Sink { void event(String kind, JSONObject payload); void died(); }
    private IBinder remote;
    private final Sink sink;
    private final Listener listener = new Listener();
    private boolean registered;
    private String requestedRoute;
    private long routeRequestedAt=-1;
    private final RdsState rdsState = new RdsState();
    private final SamsungAudio audio;
    private final RadioAudio audioControl;
    private final IBinder.DeathRecipient death = new IBinder.DeathRecipient() {
        public void binderDied() {
            synchronized (SamsungFm.this) { remote = null; registered = false;rdsState.setReceiving(false); }
            sink.died();
        }
    };
    SamsungFm(Sink sink,Context context) {
        this.sink=sink;audio=new SamsungAudio(context);
        audioControl=new RadioAudio(new RadioAudio.Tuner(){
            public void speaker(boolean value) throws Exception {call(39,0,Long.valueOf(value?1:0),null);}
            public void volume(long value) throws Exception {call(34,0,Long.valueOf(value),null);}
            public long volume() throws Exception {return number(36);}
            public long maximum() throws Exception {return number(41);}
        },audio);
    }
    private synchronized IBinder service() throws Exception {
        if (remote == null || !remote.isBinderAlive()) {
            registered = false;
            IBinder b = (IBinder) Class.forName("android.os.ServiceManager").getMethod("getService", String.class).invoke(null, "FMPlayer");
            if (b == null) throw new RemoteException("FM_BINDER_DEAD: FMPlayer missing");
            if (!PLAYER.equals(b.getInterfaceDescriptor())) throw new SecurityException("Unexpected FM interface");
            b.linkToDeath(death, 0);
            remote = b;
        }
        return remote;
    }
    private Object call(int code, int kind, Long argument, IBinder callback) throws Exception {
        Parcel data = Parcel.obtain(), reply = Parcel.obtain();
        try {
            data.writeInterfaceToken(PLAYER);
            if (code == 1 || code == 2) data.writeStrongBinder(callback);
            else if (code == 3 || code == 34) data.writeLong(argument.longValue());
            else if (code == 39) data.writeInt(argument.longValue()!=0?1:0);
            if (!service().transact(code, data, reply, 0)) throw new RemoteException("Unknown FM transaction");
            reply.readException();
            if (kind == 1) return Boolean.valueOf(reply.readInt() != 0);
            if (kind == 2) return Long.valueOf(reply.readLong());
            return null;
        } finally { reply.recycle(); data.recycle(); }
    }
    private boolean bool(int code) throws Exception { return ((Boolean) call(code, 1, null, null)).booleanValue(); }
    private long number(int code) throws Exception { return ((Long) call(code, 2, null, null)).longValue(); }
    public void power(boolean enabled) throws Exception {
        if(!enabled)rdsState.setReceiving(false);
        call(enabled ? 4 : 5, 1, null, null);
        if (bool(6) != enabled) throw new IllegalStateException("FM_POWER_MISMATCH");
    }
    public void tune(long khz) throws Exception {
        if (khz < 87500 || khz > 108000 || khz % 50 != 0) throw new IllegalArgumentException("INVALID_FREQUENCY");
        rdsState.invalidate();rdsState.beginTune(khz);
        call(3, 0, Long.valueOf(khz), null);
        if (number(10) != khz) throw new IllegalStateException("FREQUENCY_MISMATCH");
        audio.syncMute();
    }
    public void listen() throws Exception {
        service();
        if (!registered) {
            call(1, 0, null, listener);
            registered = true;
        }
    }
    public void rds(boolean enabled) throws Exception {
        RdsControl.apply(new RdsControl.Hardware(){
            public boolean on() throws Exception{return bool(6);}
            public void listen() throws Exception{SamsungFm.this.listen();}
            public void set(boolean enabled) throws Exception{call(enabled?18:19,0,null,null);}
            public boolean enabled() throws Exception{return bool(28);}
        },rdsState,enabled);
    }
    // GT-I9060 framework2.odex IFMPlayer$Stub$Proxy: 23/24/29/30.
    public void af(boolean enabled) throws Exception {
        if(!bool(6))throw new IllegalStateException("FM_OFF");
        if(enabled && (!bool(28) || !rdsState.snapshot().receiving))throw new IllegalStateException("AF_REQUIRES_RDS");
        listen();call(enabled?23:24,0,null,null);
        if(bool(29)!=enabled)throw new IllegalStateException("AF_FLAG_MISMATCH");
    }
    public void cancelAf() throws Exception {
        if(!bool(6))throw new IllegalStateException("FM_OFF");
        call(30,0,null,null);
    }
    public void speaker(boolean enabled) throws Exception {
        if(!bool(6))throw new IllegalStateException("FM_OFF");
        audioControl.speaker(enabled);
        requestedRoute=enabled?"speaker":"headset";routeRequestedAt=SystemClock.elapsedRealtime();
    }
    public void volume(long value) throws Exception {
        if(!bool(6))throw new IllegalStateException("FM_OFF");
        audioControl.volume(value);
    }
    JSONObject status() throws Exception {
        boolean on=bool(6);long channel=number(10);boolean enabled=bool(28);rdsState.observeFrequency(channel);if(!on || !enabled || !registered)rdsState.setReceiving(false);
        Long volume=null,maximum=null;Integer streamVolume=null,streamMaximum=null;Boolean policySpeaker=null,afEnabled=null;String audioError=null,afError=null;
        try{afEnabled=Boolean.valueOf(bool(29));}catch(Exception e){afError=Json.bounded(e.toString(),250);}
        if(on)try{
            volume=Long.valueOf(number(36));maximum=Long.valueOf(number(41));
            policySpeaker=Boolean.valueOf(audio.speaker());streamVolume=Integer.valueOf(audio.volume());streamMaximum=Integer.valueOf(audio.maximum());
        }catch(Exception e){audioError=Json.bounded(e.toString(),250);}
        return Json.object("on", on, "frequency_khz", channel, "rds_enabled", enabled,
            "af_enabled",afEnabled,"af_status_error",afError,"headset", bool(37), "rssi_raw", number(44), "snr_raw", number(45),
            "rds_listener_registered", registered, "rds_content_state", rdsState.snapshot().received ? "received" : "not_received",
            "audio_route_requested",requestedRoute,"audio_route_request_monotonic_ms",routeRequestedAt,
            "audio_route_verified",false,"volume_raw",volume,"max_volume_raw",maximum,"audio_error",audioError,
            "audio_policy_speaker",policySpeaker,"audio_policy_matches_request",policySpeaker==null || requestedRoute==null?null:Boolean.valueOf(policySpeaker.booleanValue()=="speaker".equals(requestedRoute)),
            "stream_volume_raw",streamVolume,"stream_max_volume_raw",streamMaximum);
    }
    RdsState.Snapshot rdsSnapshot() { return rdsState.snapshot(); }
    void close() throws Exception {
        try { if (registered) call(2, 0, null, listener); }
        finally {
            registered = false;
            if (remote != null) remote.unlinkToDeath(death, 0);
            remote = null;
        }
    }
    private final class Listener extends Binder implements IInterface {
        Listener() { attachInterface(this, EVENTS); }
        @Override public IBinder asBinder() { return this; }
        private long[] boundedArray(Parcel data) {
            int n = data.readInt();
            if (n < 0) return null;
            if (n > 512) throw new IllegalArgumentException("scan array limit");
            long[] a = new long[n];
            for (int i = 0; i < n; i++) a[i] = data.readLong();
            return a;
        }
        @Override protected boolean onTransact(int code, Parcel data, Parcel reply, int flags) throws RemoteException {
            if (code == INTERFACE_TRANSACTION) { if (reply != null) reply.writeString(EVENTS); return true; }
            if (code < 1 || code > 18) return super.onTransact(code, data, reply, flags);
            try {
                if (data.dataSize() > 65536) throw new IllegalArgumentException("callback size limit");
                data.enforceInterface(EVENTS);
                JSONObject payload;
                String kind;
                switch (code) {
                    case 1: kind="fm_on"; payload=Json.object(); break;
                    case 2: kind="fm_off"; payload=Json.object("reason",data.readInt()); break;
                    case 3: kind="channel_found"; payload=Json.object("frequency_khz",data.readLong()); break;
                    case 4: kind="scan_started"; payload=Json.object(); break;
                    case 5: case 6:
                        kind=code==5?"scan_stopped":"scan_finished";
                        long[] found=boundedArray(data); JSONArray list=new JSONArray();
                        if(found!=null) for(long f:found) list.put(f);
                        payload=Json.object("channels_khz",list); break;
                    case 7:
                        kind="tuned";long tuned=data.readLong();rdsState.observeFrequency(tuned);
                        payload=Json.object("frequency_khz",tuned);break;
                    case 8: kind="headset_connected"; payload=Json.object(); break;
                    case 9: kind="headset_disconnected"; payload=Json.object(); break;
                    case 10:
                        kind="rds_ps_rt";
                        long channel=data.readLong();String ps=Json.bounded(data.readString(),64),rt=Json.bounded(data.readString(),4096);
                        payload=Json.object("frequency_khz",channel,"ps",ps,"rt",rt); break;
                    case 11:
                        kind="rds_rt_plus"; JSONArray tags=new JSONArray();
                        int[] rawTags=new int[6];for(int i=0;i<6;i++){rawTags[i]=data.readInt();tags.put(rawTags[i]);}
                        payload=Json.object("tags",tags); break;
                    case 12: kind="rds_enabled"; payload=Json.object(); break;
                    case 13: kind="rds_disabled"; payload=Json.object(); break;
                    case 14: kind="af_started"; payload=Json.object(); break;
                    case 15: kind="af_received"; payload=Json.object("frequency_khz",data.readLong()); break;
                    case 16: kind="volume_lock"; payload=Json.object(); break;
                    case 17: kind="record_finished"; payload=Json.object(); break;
                    case 18: kind="rds_pi_ecc"; payload=Json.object("pi",data.readInt(),"ecc",data.readInt()); break;
                    default: throw new IllegalArgumentException("Unknown callback");
                }
                if (data.dataAvail() != 0) throw new IllegalArgumentException("Unexpected callback fields");
                long at=SystemClock.elapsedRealtime();
                if(code==10)rdsState.accept(payload.optLong("frequency_khz"),payload.isNull("ps")?null:payload.optString("ps"),payload.isNull("rt")?null:payload.optString("rt"),at);
                else if(code==11){JSONArray t=payload.optJSONArray("tags");int[] raw=new int[6];for(int i=0;i<6;i++)raw[i]=t.optInt(i);rdsState.acceptRtPlus(raw,at);}
                else if(code==14)rdsState.acceptAfStarted(at);
                else if(code==15)rdsState.acceptAfReceived(payload.optLong("frequency_khz"),at);
                else if(code==18)rdsState.acceptPiEcc(payload.optInt("pi"),payload.optInt("ecc"),at);
                sink.event(kind, payload);
                if (reply != null) reply.writeNoException();
                return true;
            } catch (RuntimeException e) {
                sink.event("callback_error", Json.object("code",code,"message",Json.bounded(e.toString(),500)));
                if (reply != null) reply.writeException(e);
                return true;
            }
        }
    }
}
