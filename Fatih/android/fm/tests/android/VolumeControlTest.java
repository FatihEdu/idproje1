package com.fmweather.grandneo.bridge07;

/** User regression: 7/15 must not overwrite an unacknowledged 8/15 or repeated-key target. */
public final class VolumeControlTest {
    private static int checks;
    private static void check(boolean value,String message){checks++;if(!value)throw new AssertionError(message);}
    public static void main(String[] args){
        VolumeControl level=new VolumeControl();
        check(!level.available() && !level.step(1),"unknown state cannot invent a volume");
        level.observe(7,15,true);
        check(level.available() && level.actual()==7 && level.maximum()==15,"use actual hardware range");
        check(level.step(1) && level.target()==8,"first plus means 8, not Android's music stream");
        level.observe(7,15,true);
        check(level.actual()==7 && level.target()==8,"a poll of the old 7/15 cannot reset the target");
        check(level.takeRequest()==8,"send the target");
        check(level.takeRequest()==-1,"only one volume request may be outstanding");
        check(level.step(1) && level.step(1) && level.target()==10,"rapid key repeat accumulates a target");
        level.observe(7,15,true);
        check(level.actual()==7 && level.target()==10,"old readback stays separate during key repeat");
        level.complete(true);level.observe(8,15,true);
        check(level.target()==10 && level.actual()==8,"ACK for 8 must preserve a newer target of 10");
        check(level.takeRequest()==10,"coalesce remaining repeats into one request");
        level.observe(10,15,true);level.complete(true);
        check(!level.pending() && level.actual()==10,"ACK and real readback settle the volume");
        level.observe(4,15,true);
        check(level.actual()==4,"external ADB or another actor's adjustment is reflected");
        level.step(1);check(level.takeRequest()==5,"new adjustment starts at the latest actual value");
        level.complete(false);level.observe(4,15,true);
        check(!level.pending() && level.actual()==4,"a failed setter cannot claim the requested 5");
        level.step(-1);level.step(-1);level.step(-1);level.step(-1);
        check(level.target()==0 && !level.step(-1),"volume cannot become negative");
        check(level.takeRequest()==0,"zero is a valid volume request, not an empty sentinel");
        level.observe(0,15,true);level.complete(true);
        for(int i=0;i<1000;i++)level.step(1);
        check(level.target()==15 && level.takeRequest()==15,"long-held volume-up clamps at the real maximum");
        for(int i=0;i<1000;i++)level.step(1);
        check(level.takeRequest()==-1,"long hold cannot enqueue hundreds of Binder setters");
        level.observe(15,15,true);level.complete(true);
        check(!level.pending() && !level.step(1),"holding at the upper bound does not resend");
        level.observe(-1,-1,false);
        check(!level.available() && !level.step(1),"power off makes volume unavailable");
        level.observe(16,15,true);
        check(!level.available(),"out-of-range readback is not trusted");
        level.observe(7,0,true);
        check(!level.available(),"an invalid range is not made up");
        level.observe(7,15,true);level.step(1);level.step(-1);
        check(level.takeRequest()==-1 && !level.pending(),"opposite taps can cancel before IPC");
        level.step(1);level.takeRequest();level.step(1);level.cancel();
        check(!level.pending() && level.actual()==7,"leaving the screen cancels only unsent targets");
        level.observe(7,15,true);level.step(1);level.takeRequest();level.step(1);
        level.complete(false);
        check(!level.pending(),"timeout/error cancels queued repeats instead of silently retrying");
        System.out.println("Volume control production JVM regression PASS: "+checks+" checks");
    }
}
