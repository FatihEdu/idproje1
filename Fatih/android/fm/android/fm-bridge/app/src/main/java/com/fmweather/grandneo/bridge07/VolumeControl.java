package com.fmweather.grandneo.bridge07;

/** UI thread only: measured volume and an unacknowledged target are different values. */
final class VolumeControl {
    private long actual=-1,maximum=-1,target=-1,inFlight=-1;

    void observe(long value,long max,boolean radioOn) {
        if(!radioOn || max<=0 || max>1000 || value<0 || value>max) {
            actual=-1;maximum=-1;target=-1;
            return;
        }
        actual=value;maximum=max;
        if(target>max)target=max;
    }
    boolean available(){return actual>=0 && maximum>0;}
    long actual(){return actual;}
    long maximum(){return maximum;}
    long target(){return target>=0?target:inFlight;}
    boolean pending(){return target>=0 || inFlight>=0;}

    boolean step(int delta) {
        if(!available())return false;
        long base=target>=0?target:inFlight>=0?inFlight:actual;
        long next=Math.max(0,Math.min(maximum,base+delta));
        if(next==base)return false;
        target=next;
        return true;
    }
    /** At most one volume request may be outstanding. Repeated key presses coalesce. */
    long takeRequest() {
        if(!available() || inFlight>=0 || target<0)return -1;
        if(target==actual){target=-1;return -1;}
        inFlight=target;
        return inFlight;
    }
    void complete(boolean success) {
        long sent=inFlight;
        inFlight=-1;
        if(!success || target==sent)target=-1;
    }
    void cancel(){target=-1;inFlight=-1;}
}
