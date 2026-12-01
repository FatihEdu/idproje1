package com.fmweather.grandneo.bridge07;

/** Regression for native gain 15 + Android speaker volume 0 and missing policy route. */
public final class RadioAudioTest {
    private static int checks;
    private static void check(boolean ok,String message){checks++;if(!ok)throw new AssertionError(message);}
    private static final class Rig {
        final StringBuilder calls=new StringBuilder();
        long nativeVolume=15,nativeMax=15;int streamVolume=0,streamMax=15;
        boolean speaker,ignoreRoute,ignoreStream,ignoreNative,failNative,mute;
        final RadioAudio controller=new RadioAudio(new RadioAudio.Tuner(){
            public void speaker(boolean value){calls.append("native-route;");if(failNative)throw new IllegalStateException("NATIVE_FAILED");}
            public void volume(long value){calls.append("native-volume;");if(failNative)throw new IllegalStateException("NATIVE_FAILED");if(!ignoreNative)nativeVolume=value;}
            public long volume(){return nativeVolume;}
            public long maximum(){return nativeMax;}
        },new RadioAudio.Output(){
            public void speaker(boolean value){calls.append("android-route;");if(!ignoreRoute)speaker=value;}
            public boolean speaker(){return speaker;}
            public void volume(int value){calls.append("android-volume;");if(!ignoreStream)streamVolume=value;}
            public int volume(){return streamVolume;}
            public int maximum(){return streamMax;}
            public void syncMute(){calls.append("mute;");mute=streamVolume==0;}
        });
        String failure(boolean route,long value){
            try{if(route)controller.speaker(value!=0);else controller.volume(value);return "NO_ERROR";}
            catch(Exception e){return e.getMessage();}
        }
    }
    public static void main(String[] args) throws Exception {
        Rig r=new Rig();r.controller.speaker(true);
        check(r.speaker,"speaker must reach Android policy, not only FMPlayer");
        check(r.calls.toString().equals("native-route;android-route;native-volume;android-volume;mute;"),"routing and destination volume precede mute synchronization");
        check(r.mute && r.streamVolume==0,"choosing a route must not invent a nonzero volume");
        r.calls.setLength(0);r.streamVolume=5;r.controller.speaker(false);
        check(!r.speaker && !r.mute && r.nativeVolume==5,"headset selection preserves its stream level and synchronizes tuner gain");
        r=new Rig();r.ignoreRoute=true;
        check(r.failure(true,1).equals("AUDIO_POLICY_ROUTE_MISMATCH"),"a denied or ignored policy setter cannot report success");
        check(!r.calls.toString().contains("mute;"),"failed routing does not clear HAL mute");
        r=new Rig();r.failNative=true;
        check(r.failure(true,1).equals("NATIVE_FAILED"),"native route failure is surfaced");
        check(r.calls.toString().equals("native-route;"),"native route failure does not apply an unrelated Android route");
        r=new Rig();r.controller.volume(5);
        check(r.nativeVolume==5 && r.streamVolume==5,"15 native / 0 stream becomes the explicitly requested 5 in both planes");
        check(!r.mute,"positive verified volume releases the tuning HAL mute");
        check(r.calls.toString().equals("native-volume;android-volume;mute;"),"stream and tuner setters both run before unmuting");
        r.controller.volume(0);
        check(r.nativeVolume==0 && r.streamVolume==0 && r.mute,"zero remains intentional silence");
        r=new Rig();r.ignoreStream=true;
        check(r.failure(false,5).equals("AUDIO_STREAM_VOLUME_MISMATCH"),"native readback alone cannot acknowledge volume");
        check(!r.calls.toString().contains("mute;"),"rejected stream volume does not unmute");
        r=new Rig();r.ignoreNative=true;
        check(r.failure(false,5).equals("VOLUME_MISMATCH"),"native readback remains checked");
        r=new Rig();r.streamMax=7;
        check(r.failure(false,5).equals("AUDIO_VOLUME_RANGE_MISMATCH") && r.calls.length()==0,"different scales require an explicit contract, not an invented conversion");
        r=new Rig();r.nativeMax=0;
        check(r.failure(false,0).equals("AUDIO_VOLUME_RANGE_MISMATCH") && r.calls.length()==0,"an unavailable range must not write audio settings");
        r=new Rig();
        check(r.failure(false,-1).equals("INVALID_VOLUME") && r.calls.length()==0,"negative values are rejected before mutation");
        check(r.failure(false,16).equals("INVALID_VOLUME") && r.calls.length()==0,"out-of-range values are rejected before mutation");
        r.controller.volume(15);check(r.nativeVolume==15 && r.streamVolume==15,"the actual reported maximum is accepted");
        r=new Rig();r.failNative=true;
        check(r.failure(false,5).equals("NATIVE_FAILED") && r.calls.toString().equals("native-volume;"),"native volume failure is not hidden by an Android-only success");
        System.out.println("Radio audio production JVM regression PASS: "+checks+" checks");
    }
}
