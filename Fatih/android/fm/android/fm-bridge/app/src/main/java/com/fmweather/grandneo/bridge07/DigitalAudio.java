package com.fmweather.grandneo.bridge07;

import android.content.Context;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.os.Environment;
import android.content.SharedPreferences;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import android.os.SystemClock;
import java.io.*;
import java.net.*;
import java.util.UUID;
import org.json.JSONObject;

/** Single capture owner. No disk writes; bounded queue and isolated sink. */
final class DigitalAudio {
    static final int RATE=44100, CHANNELS=2, SOURCE=9;
    private static DigitalAudio shared;
    static synchronized DigitalAudio obtain(Context c){if(shared==null)shared=new DigitalAudio(c.getApplicationContext());return shared;}
    private final Context context;
    private volatile String lastSaved;
    private volatile Session current;
    DigitalAudio(Context c){context=c;}
    private File recordDir(){return new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MUSIC),"FMWeather");}
    private String newName(String id)throws IOException{
        if(!Environment.MEDIA_MOUNTED.equals(Environment.getExternalStorageState()))throw new IOException("RECORD_STORAGE_UNAVAILABLE");
        if(RecordingFile.pending(recordDir())!=null)throw new IOException("RECORD_NAME_PENDING");
        SharedPreferences prefs=context.getSharedPreferences("fm_recordings",0);long n=prefs.getLong("number",0)+1;
        if(n<1||!prefs.edit().putLong("number",n).commit())throw new IOException("RECORD_COUNTER_FAILED");
        return RecordingFile.defaultName(new SimpleDateFormat("yyyy-MM-dd HH-mm-ss",Locale.US).format(new Date()),id,n);
    }
    synchronized void saveRecording(String id,String name)throws IOException {
        if(current!=null&&"record".equals(current.mode)&&current.alive())throw new IOException("RECORD_STILL_ACTIVE");
        lastSaved=RecordingFile.save(recordDir(),id,name).getAbsolutePath();
    }
    boolean recordActive(){Session s=current;return s!=null&&"record".equals(s.mode)&&s.alive();}
    boolean streamActive(){Session s=current;return s!=null&&"stream".equals(s.mode)&&s.alive();}
    synchronized void start(String mode) throws Exception {
        Session old=current;
        if(old!=null && old.mode.equals(mode) && !old.stop && old.alive())return;
        stop();
        if(!"stream".equals(mode)&&!"record".equals(mode))throw new IllegalArgumentException("INVALID_DIGITAL_MODE");
        Session s=new Session(mode);current=s;s.begin();
    }
    synchronized void stop() throws Exception {
        Session s=current;if(s==null)return;
        s.requestStop();
        long deadline=SystemClock.elapsedRealtime()+1800;
        for(Thread t:new Thread[]{s.capture,s.sink})if(t!=null){long remaining=deadline-SystemClock.elapsedRealtime();if(remaining>0)t.join(remaining);}
        if(s.alive()||s.cleanupFailed){s.fail("DIGITAL_STOP_UNCONFIRMED");throw new IllegalStateException("DIGITAL_STOP_UNCONFIRMED");}
    }
    JSONObject snapshot(){Session s=current;JSONObject o=s==null?Json.object("state","IDLE","mode",null,"a2dp_reported_on",null):s.snapshot();
        try {RecordingFile.Pending p=RecordingFile.pending(recordDir());
            o.put("recording_pending",p==null?JSONObject.NULL:Json.object("recording_id",p.id,"default_name",p.name,"partial",p.partial,"bytes",p.file.length()));
            o.put("recording_incomplete_count",RecordingFile.incompleteCount(recordDir()));
            o.put("recording_directory",recordDir().getAbsolutePath());o.put("last_saved_recording",lastSaved==null?JSONObject.NULL:lastSaved);
        }catch(Exception e){try{o.put("recording_store_error",Json.bounded(e.toString(),500));}catch(Exception ignored){}}
        return o;
    }
    void shutdown(){Session s=current;if(s!=null)s.requestStop();}
    boolean active(){Session s=current;return s!=null&&s.alive();}
    private final class Session {
        final String mode,id=UUID.randomUUID().toString(),token=UUID.randomUUID().toString().replace("-","");
        final PcmQueue queue=new PcmQueue(32); // up to ~1.49s at 2048 frames/read
        final ServerSocket server;
        volatile Socket client;
        volatile Thread capture,sink;
        volatile boolean stop,recording,connected,cleanupFailed;
        volatile String error,lastClientError;
        final long startedAt=SystemClock.elapsedRealtime();
        volatile long lastRead=-1,lastWrite=-1;
        volatile int peak;
        final String recordingName;
        volatile long recordedFrames;
        Session(String mode)throws IOException{
            this.mode=mode;
            recordingName="record".equals(mode)?newName(id):null;
            if("stream".equals(mode)) {ServerSocket ss=new ServerSocket();try{ss.bind(new InetSocketAddress(InetAddress.getByName("127.0.0.1"),0),1);ss.setSoTimeout(500);}catch(IOException e){close(ss);throw e;}server=ss;}else server=null;
        }
        boolean alive(){return (capture!=null&&capture.isAlive())||(sink!=null&&sink.isAlive());}
        void begin(){
            if(server!=null)sink=new Thread(new Runnable(){public void run(){network();}},"fm-pcm-sink");
            capture=new Thread(new Runnable(){public void run(){capture();}},"fm-pcm-capture");
            try{if(sink!=null)sink.start();capture.start();}catch(RuntimeException e){fail(e.toString());throw e;}
        }
        void requestStop(){stop=true;queue.close();close(server);close(client);}
        void fail(String why){if(error==null)error=Json.bounded(why,500);requestStop();}
        void capture(){
            AudioRecord r=null;boolean started=false;RecordingFile file=null;
            try{
                int min=AudioRecord.getMinBufferSize(RATE,AudioFormat.CHANNEL_IN_STEREO,AudioFormat.ENCODING_PCM_16BIT);
                if(min<=0)throw new IOException("AudioRecord min buffer="+min);
                r=new AudioRecord(SOURCE,RATE,AudioFormat.CHANNEL_IN_STEREO,AudioFormat.ENCODING_PCM_16BIT,Math.max(min*2,16384));
                if(r.getState()!=AudioRecord.STATE_INITIALIZED||r.getSampleRate()!=RATE||r.getChannelCount()!=CHANNELS||r.getAudioSource()!=SOURCE)throw new IOException("AudioRecord format/source mismatch");
                if(stop)return;
                if(recordingName!=null)file=new RecordingFile(recordDir(),recordingName);
                if(stop)return;
                r.startRecording();started=true;
                if(r.getRecordingState()!=AudioRecord.RECORDSTATE_RECORDING)throw new IOException("AudioRecord start failed");
                recording=true;short[] buf=new short[4096];long lastPositive=SystemClock.elapsedRealtime();
                while(!stop){
                    int n=r.read(buf,0,buf.length);
                    if(stop)break;
                    if(n<0||n%2!=0)throw new IOException("AudioRecord read="+n);
                    if(n==0){if(SystemClock.elapsedRealtime()-lastPositive>5000)throw new IOException("AudioRecord no data");SystemClock.sleep(10);continue;}
                    byte[] bytes=new byte[n*2];int p=0;
                    for(int i=0;i<n;i++){int v=buf[i];p=Math.max(p,Math.abs(v));bytes[2*i]=(byte)v;bytes[2*i+1]=(byte)(v>>8);}
                    peak=p;lastRead=lastPositive=SystemClock.elapsedRealtime();
                    if(file!=null){file.write(bytes);recordedFrames=file.frames();}else queue.offer(bytes);
                    // Close a stalled TCP client; capture is never blocked by it.
                    Socket c=client;if(connected&&c!=null&&lastWrite>=0&&lastRead-lastWrite>5000)close(c);
                }
            }catch(Exception e){if(!stop||recordingName!=null)fail(e.toString());}
            catch(LinkageError e){fail(e.toString());}
            finally{
                recording=false;requestStop();
                if(r!=null){if(started)try{r.stop();}catch(RuntimeException e){cleanupFailed=true;fail(e.toString());}try{r.release();}catch(RuntimeException e){cleanupFailed=true;fail(e.toString());}}
                if(file!=null)try{file.finish(error!=null);}catch(IOException e){fail(e.toString());}
            }
        }
        void network(){
            try{
                while(!stop){
                    Socket s;try{s=server.accept();}catch(SocketTimeoutException e){continue;}
                    client=s;
                    try{
                        s.setSoTimeout(2000);s.setTcpNoDelay(true);
                        InputStream in=s.getInputStream();byte[] auth=new byte[33];new DataInputStream(in).readFully(auth);
                        if(!(token+"\n").equals(new String(auth,"US-ASCII")))throw new IOException("bad stream token");
                        if(stop)break;
                        DataOutputStream out=new DataOutputStream(new BufferedOutputStream(s.getOutputStream(),16384));
                        out.write(("FMP1 "+id+"\n").getBytes("US-ASCII"));out.flush();
                        lastWrite=SystemClock.elapsedRealtime();connected=true;queue.enable(true);lastClientError=null;
                        while(!stop){PcmQueue.Chunk c=queue.take();if(c==null)break;int delivered=0;
                            try{out.writeLong(c.first);out.writeInt(c.bytes.length);out.write(c.bytes);out.flush();delivered=c.frames();lastWrite=SystemClock.elapsedRealtime();}
                            finally{queue.finish(c,delivered);}
                        }
                    }catch(Exception e){if(!stop)lastClientError=Json.bounded(e.toString(),500);}
                    finally{queue.enable(false);connected=false;close(s);client=null;}
                }
            }catch(Exception e){if(!stop)fail(e.toString());}finally{close(server);}
        }
        JSONObject snapshot(){long now=SystemClock.elapsedRealtime();long[] c=queue.counts();if(recordingName!=null){long n=recordedFrames;c=new long[]{n,n,0,0,0,0};}boolean alive=alive();
            String state=error!=null?"ERROR":stop?(alive?"STOPPING":"STOPPED"):now-(lastRead<0?startedAt:lastRead)>5000?"STALLED":recording&&lastRead>=0?"RUNNING":"STARTING";
            return Json.object("state",state,"mode",mode,"session_id",id,"source",SOURCE,"sample_rate",RATE,"channels",CHANNELS,"bits_per_sample",16,"encoding","PCM_S16LE",
                "port",server==null||stop?null:Integer.valueOf(server.getLocalPort()),"token",server==null||stop?null:token,"stream_connected",connected,"a2dp_reported_on",null,"bluetooth_route_verified",false,
                "captured_frames",c[0],"handed_to_sink_frames",c[1],"dropped_frames",c[2],"no_sink_frames",c[3],"queued_frames",c[4],"in_flight_frames",c[5],
                "recording_frames",recordingName==null?null:Long.valueOf(recordedFrames),"recording_default_name",recordingName,
                "last_read_age_ms",lastRead<0?null:Long.valueOf(now-lastRead),"peak_last_chunk",peak,"error",error,"last_client_error",lastClientError,"cleanup_unconfirmed",cleanupFailed||stop&&alive);
        }
    }
    // API 17 sockets do not implement java.io.Closeable.
    private static void close(Socket c){if(c!=null)try{c.close();}catch(IOException ignored){}}
    private static void close(ServerSocket c){if(c!=null)try{c.close();}catch(IOException ignored){}}
}
