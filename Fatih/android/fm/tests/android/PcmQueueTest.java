package com.fmweather.grandneo.bridge07;
public final class PcmQueueTest {
    static int checks;
    static void check(boolean b){checks++;if(!b)throw new AssertionError("check "+checks);}
    static void balance(PcmQueue q){long[] c=q.counts();check(c[0]==c[1]+c[2]+c[3]+c[4]+c[5]);}
    public static void main(String[] args)throws Exception{
        PcmQueue q=new PcmQueue(2);q.offer(new byte[8]);check(q.counts()[3]==2);balance(q);
        q.enable(true);q.offer(new byte[12]);q.offer(new byte[4]);q.offer(new byte[8]);check(q.counts()[2]==3);balance(q);
        PcmQueue.Chunk a=q.take();check(a.first==5&&a.frames()==1);q.finish(a,1);balance(q);
        a=q.take();check(a.first==6&&a.frames()==2);q.finish(a,1);check(q.counts()[2]==4);balance(q);
        q.offer(new byte[4]);q.enable(false);check(q.counts()[2]==5);q.offer(new byte[4]);balance(q);
        q.enable(true);q.offer(new byte[8]);a=q.take();q.close();q.finish(a,0);balance(q);check(q.take()==null);
        try{q.offer(new byte[3]);throw new AssertionError();}catch(IllegalArgumentException expected){checks++;}
        q.enable(true);q.offer(new byte[4]);check(q.take()==null);balance(q);
        System.out.println("PCM queue PASS: "+checks+" checks");
    }
}
