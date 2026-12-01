package com.fmweather.grandneo.bridge07;
import java.util.ArrayDeque;
/** Bounded drop-oldest queue; frame indices expose missing PCM to receiver. */
final class PcmQueue {
    static final class Chunk {
        final long first; final byte[] bytes;
        Chunk(long first, byte[] bytes){this.first=first;this.bytes=bytes;}
        int frames(){return bytes.length/4;}
    }
    private final ArrayDeque<Chunk> q=new ArrayDeque<Chunk>();
    private final int capacity;
    private boolean enabled, closed;
    private long captured,dropped,unattached,queued,inFlight,handed;
    PcmQueue(int capacity){if(capacity<1)throw new IllegalArgumentException();this.capacity=capacity;}
    synchronized void enable(boolean value){enabled=value&&!closed;discard();notifyAll();}
    private void discard(){while(!q.isEmpty()){int n=q.removeFirst().frames();queued-=n;dropped+=n;}}
    synchronized void offer(byte[] bytes){
        if(bytes.length==0 || bytes.length%4!=0)throw new IllegalArgumentException("partial frame");
        Chunk c=new Chunk(captured,bytes);captured+=c.frames();
        if(closed||!enabled){unattached+=c.frames();return;}
        if(q.size()==capacity){int n=q.removeFirst().frames();queued-=n;dropped+=n;}
        q.addLast(c);queued+=c.frames();notifyAll();
    }
    synchronized Chunk take() throws InterruptedException {
        while(q.isEmpty() && enabled && !closed)wait(250);
        if(q.isEmpty())return null;
        Chunk c=q.removeFirst();queued-=c.frames();inFlight+=c.frames();return c;
    }
    synchronized void finish(Chunk c,int n){if(n<0||n>c.frames())throw new IllegalArgumentException();inFlight-=c.frames();handed+=n;dropped+=c.frames()-n;}
    synchronized void close(){closed=true;enabled=false;discard();notifyAll();}
    synchronized long[] counts(){return new long[]{captured,handed,dropped,unattached,queued,inFlight};}
}
