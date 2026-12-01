package com.fmweather.grandneo.bridge07;

/** Live callback state, independent of the last synchronous FM status read. */
final class RdsState {
    private long frequency;
    private String ps, rt;
    private boolean received;
    private boolean receiving;
    private long contentAt = -1;
    private long psAt=-1,rtAt=-1,anyAt=-1,rtPlusAt=-1,piEccAt=-1,afStartedAt=-1,afReceivedAt=-1;
    private int[] rtPlus;
    private Integer pi,ecc;
    private Long afFrequency;
    private void clearStation() {
        ps=null;rt=null;received=false;contentAt=-1;psAt=-1;rtAt=-1;anyAt=-1;
        rtPlus=null;rtPlusAt=-1;pi=null;ecc=null;piEccAt=-1;
    }
    private void clearAf(){afStartedAt=-1;afReceivedAt=-1;afFrequency=null;}
    synchronized void invalidate(){receiving=false;clearStation();clearAf();}

    synchronized void beginTune(long khz) {
        frequency=khz;clearStation();clearAf();
    }
    synchronized void observeFrequency(long khz) {
        if (frequency != khz) {frequency=khz;clearStation();anyAt=Math.max(afStartedAt,afReceivedAt);}
    }
    synchronized void setReceiving(boolean enabled) {
        if(receiving!=enabled) {
            clearStation();clearAf();
            receiving=enabled;
        }
    }
    synchronized void observeReceiver(long khz,boolean on,boolean enabled) {
        observeFrequency(khz);setReceiving(on && enabled);
    }
    synchronized void accept(long khz, String newPs, String newRt, long monotonicMs) {
        if(!receiving)return;
        if (khz > 0 && frequency > 0 && frequency != khz) return;
        if (khz > 0) frequency = khz;
        if (newPs != null) {ps = newPs;psAt=nonempty(newPs)?monotonicMs:-1;}
        if (newRt != null) {rt = newRt;rtAt=nonempty(newRt)?monotonicMs:-1;}
        if (nonempty(newPs) || nonempty(newRt)) { received = true; contentAt = monotonicMs; }
        anyAt=Math.max(anyAt,monotonicMs);
    }
    // PI/ECC and RT+ callbacks have no channel argument; station attribution is best effort.
    synchronized void acceptRtPlus(int[] tags,long at) {
        if(!receiving || tags==null || tags.length!=6)return;
        rtPlus=tags.clone();rtPlusAt=at;anyAt=Math.max(anyAt,at);
    }
    synchronized void acceptPiEcc(int p,int e,long at) {
        if(!receiving)return;
        pi=Integer.valueOf(p);ecc=Integer.valueOf(e);piEccAt=at;anyAt=Math.max(anyAt,at);
    }
    synchronized void acceptAfStarted(long at){if(receiving){afStartedAt=at;anyAt=Math.max(anyAt,at);}}
    synchronized void acceptAfReceived(long khz,long at){if(receiving){afFrequency=Long.valueOf(khz);afReceivedAt=at;anyAt=Math.max(anyAt,at);}}
    private static boolean nonempty(String value) { return value != null && value.trim().length() > 0; }
    synchronized Snapshot snapshot() { return new Snapshot(frequency, ps, rt, received, contentAt,receiving,psAt,rtAt,anyAt,rtPlus,rtPlusAt,pi,ecc,piEccAt,afStartedAt,afReceivedAt,afFrequency); }
    static final class Snapshot {
        final long frequency, contentAt,psAt,rtAt;
        final String ps, rt;
        final long anyAt,rtPlusAt,piEccAt,afStartedAt,afReceivedAt;
        final int[] rtPlus;
        final Integer pi,ecc;
        final Long afFrequency;
        final boolean received,receiving;
        Snapshot(long frequency, String ps, String rt, boolean received, long contentAt,boolean receiving,long psAt,long rtAt) {
            this(frequency,ps,rt,received,contentAt,receiving,psAt,rtAt,contentAt,null,-1,null,null,-1,-1,-1,null);
        }
        Snapshot(long frequency,String ps,String rt,boolean received,long contentAt,boolean receiving,long psAt,long rtAt,long anyAt,int[] rtPlus,long rtPlusAt,Integer pi,Integer ecc,long piEccAt,long afStartedAt,long afReceivedAt,Long afFrequency){
            this.anyAt=anyAt;this.rtPlus=rtPlus==null?null:rtPlus.clone();this.rtPlusAt=rtPlusAt;this.pi=pi;this.ecc=ecc;this.piEccAt=piEccAt;this.afStartedAt=afStartedAt;this.afReceivedAt=afReceivedAt;this.afFrequency=afFrequency;
            this.frequency=frequency;this.ps=ps;this.rt=rt;this.received=received;this.contentAt=contentAt;this.receiving=receiving;this.psAt=psAt;this.rtAt=rtAt;
        }
    }
}
