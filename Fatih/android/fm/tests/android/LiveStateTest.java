package com.fmweather.grandneo.bridge07;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;

/** Regression cases derived from the user's 96.5/103 MHz, RDS-off and -14 ms logs. */
public final class LiveStateTest {
    private static int checks;
    private static void check(boolean value,String message){checks++;if(!value)throw new AssertionError(message);}
    private static LiveReading display(RdsState state,long age,boolean on,boolean rds,long frequency,long now){
        return new LiveReading(true,age,on,rds,frequency,state.snapshot(),now);
    }
    private static final class Tuner implements RadioStartup.Tuner {
        final List<String> calls=new ArrayList<String>();
        long frequency=103000,volume;boolean rds,speaker,failTune;
        public void power(boolean on){calls.add("power");frequency=87500;rds=false;}
        public void listen(){calls.add("listen");}
        public void tune(long f){calls.add("tune");if(failTune)throw new IllegalStateException("TUNE_FAILED");frequency=f;}
        public void rds(boolean enabled){calls.add("rds");rds=enabled;}
        public void speaker(boolean enabled){calls.add("speaker");speaker=enabled;}
        public void volume(long value){calls.add("volume");volume=value;}
    }
    public static void main(String[] args) throws Exception {
        RdsState state=new RdsState();state.observeReceiver(103000,true,true);state.accept(103000,"teoroloj",null,1000);
        check(display(state,239,true,true,103000,1794).showContent,"fresh real PS must be visible");
        RdsState.Snapshot old=state.snapshot();
        state.setReceiving(false);
        check(!state.snapshot().received && state.snapshot().ps==null,"RDS off must clear the old station text");
        state.accept(103000,"LATE",null,2000);
        check(state.snapshot().ps==null,"late callback while disabled must not revive PS");
        check(!display(state,100,true,false,103000,2100).showContent,"RDS off cannot display old live text");
        check(old.received && "teoroloj".equals(old.ps),"published old snapshot remains immutable");
        state.setReceiving(true);
        check(!state.snapshot().received,"RDS re-enable waits for new data");
        state.observeFrequency(96500);
        state.accept(103000,"OLD_STATION",null,2200);
        check(state.snapshot().ps==null,"retune rejects old-channel callbacks");
        state.accept(96500,"NEW",null,2300);
        check(display(state,104,true,true,96500,2400).showContent,"new station callback is live");
        check(!display(state,104,true,true,103000,2400).showContent,"content and measured channel must agree");
        state.accept(96500,null,"OLD RT",2400);state.accept(96500,"FRESH PS",null,18000);
        LiveReading mixed=display(state,100,true,true,96500,18100);
        check(mixed.showPs && !mixed.showRt,"new PS must not make an old RT appear current");
        check(!display(state,3001,true,true,96500,2400).fresh,"stale FM measurement is never live");
        check(!display(state,-14,true,true,96500,2400).fresh,"a negative age cannot claim live data");
        check(!display(state,100,true,true,96500,34000).showContent,"aged PS is not current content");
        state.observeReceiver(96500,false,false);
        check(state.snapshot().ps==null && !state.snapshot().receiving,"power off clears content and closes admission");
        check(!display(state,100,false,false,96500,2400).showContent,"power off hides even historical content");
        StatusObservation<String> previous=new StatusObservation<String>("before",100);
        StatusObservation<String> newer=new StatusObservation<String>("after",114);
        check(previous.ageAt(114)==14 && newer.ageAt(114)==0,"timestamp belongs to the same captured observation");
        check(new StatusObservation<String>(null,-1).ageAt(200)==-1,"unknown measurement has no age");
        check(newer.ageAt(100)==-1,"invalid ordering is unknown rather than a negative reported age");
        final AtomicReference<StatusObservation<Long>> shared=new AtomicReference<StatusObservation<Long>>(new StatusObservation<Long>(Long.valueOf(0),0));
        Thread writer=new Thread(new Runnable(){public void run(){for(long i=1;i<=50000;i++)shared.set(new StatusObservation<Long>(Long.valueOf(i),i));}});
        writer.start();boolean paired=true;
        for(int i=0;i<100000;i++){StatusObservation<Long> captured=shared.get();if(captured.value.longValue()!=captured.observedAt)paired=false;}
        writer.join();check(paired,"concurrent publication cannot mix a status and another status's timestamp");
        FrequencyInput input=new FrequencyInput();
        check(input.followsReceiver(),"the default input follows actual frequency, not a hard-coded 103 MHz");
        check("96,500".equals(FrequencyInput.mhz(96500)),"ADB retune formats the measured value");
        input.edited();check(input.isDraft() && !input.followsReceiver(),"an unsent edit is explicitly a draft");
        input.applied();check(input.followsReceiver(),"after tune acknowledgment, input follows the receiver");
        input.edited();input.discard();check(input.followsReceiver(),"manual refresh discards an unsent target");
        Tuner tuner=new Tuner();RadioStartup.apply(tuner,96500,true,Boolean.TRUE,Long.valueOf(4));
        check(tuner.frequency==96500 && tuner.rds,"power-on reset to 87.5 MHz must be corrected");
        check(tuner.speaker && tuner.volume==4,"restore explicitly selected audio settings");
        check(tuner.calls.toString().equals("[power, listen, tune, rds, speaker, volume]"),"settings follow power-on before success");
        Tuner plain=new Tuner();RadioStartup.apply(plain,103000,false,null,null);
        check(plain.calls.toString().equals("[power, listen, tune, rds]"),"no unsolicited route or volume selection");
        Tuner failing=new Tuner();failing.failTune=true;
        try{RadioStartup.apply(failing,96500,true,null,null);throw new AssertionError("failure swallowed");}
        catch(IllegalStateException expected){check(!failing.rds && failing.calls.toString().equals("[power, listen, tune]"),"tune failure cannot be reported as fully restored");}
        System.out.println("Live state/startup production JVM regression PASS: "+checks+" checks");
    }
}

