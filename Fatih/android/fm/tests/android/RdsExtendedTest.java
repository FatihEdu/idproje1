package com.fmweather.grandneo.bridge07;

public final class RdsExtendedTest {
    private static int checks;
    private static void check(boolean ok,String why){checks++;if(!ok)throw new AssertionError(why);}
    private static class Hardware implements RdsControl.Hardware {
        boolean powered=true,flag=true,failOn,failOff;int enables,disables,listens;
        public boolean on(){return powered;}
        public void listen(){listens++;}
        public void set(boolean on){if(on){enables++;if(!failOn)flag=true;}else{disables++;if(!failOff)flag=false;}}
        public boolean enabled(){return flag;}
    }
    public static void main(String[] args)throws Exception{
        RdsState state=new RdsState();state.observeFrequency(103000);
        Hardware hw=new Hardware();hw.powered=false;
        RdsControl.apply(hw,state,true);check(hw.enables==0 && hw.disables==0 && !state.snapshot().receiving,"no hardware RDS enable while FM off");
        hw.powered=true;RdsControl.apply(hw,state,true);check(hw.disables==1 && hw.enables==1 && hw.listens==1 && state.snapshot().receiving,"reset stale hardware flag even when already enabled");
        state.accept(103000,"METEOR",null,1000);state.acceptPiEcc(0x3123,0xe3,1200);
        int[] tags={1,2,3,4,5,6};state.acceptRtPlus(tags,1400);tags[0]=9;
        state.acceptAfStarted(1500);state.acceptAfReceived(95000,1600);
        RdsState.Snapshot snap=state.snapshot();
        check(snap.psAt==1000 && snap.rtAt==-1,"separate PS RT age");
        check(snap.pi==0x3123 && snap.ecc==0xe3 && snap.piEccAt==1200,"PI/ECC raw values and age");
        check(snap.rtPlus[0]==1 && snap.rtPlusAt==1400,"RT+ independent defensive copy");
        snap.rtPlus[1]=99;check(state.snapshot().rtPlus[1]==2,"snapshot cannot mutate source");
        check(snap.afStartedAt==1500 && snap.afReceivedAt==1600 && snap.afFrequency==95000,"AF event data and ages");
        check(snap.anyAt==1600 && snap.contentAt==1000,"last any distinct from legacy PS/RT content");
        state.accept(99600,"OTHER",null,1700);check(state.snapshot().anyAt==1600,"wrong channel cannot refresh age");
        state.accept(103000,null,"",1750);check(state.snapshot().anyAt==1750 && state.snapshot().contentAt==1000,"empty callback still observed, not content");
        state.observeFrequency(95000);snap=state.snapshot();check(snap.ps==null && snap.pi==null && snap.rtPlus==null,"frequency change invalidates station data");
        check(snap.afFrequency==95000 && snap.anyAt==1600,"AF result retained across observed automatic frequency change");
        state.beginTune(103000);check(state.snapshot().afFrequency==null && state.snapshot().anyAt==-1,"explicit tune resets AF and last-any");
        RdsControl.apply(hw,state,false);state.acceptPiEcc(1,2,2000);state.acceptAfStarted(2001);state.acceptRtPlus(tags,2002);
        check(state.snapshot().pi==null && state.snapshot().anyAt==-1 && !state.snapshot().receiving,"disabled gate rejects extras");
        hw.failOn=true;try{RdsControl.apply(hw,state,true);throw new AssertionError("missing enable failure");}catch(IllegalStateException e){check(!state.snapshot().receiving,"failed enable gate closed");}
        hw.failOn=false;hw.flag=true;hw.failOff=true;try{RdsControl.apply(hw,state,true);throw new AssertionError("missing disable failure");}catch(IllegalStateException e){check(!state.snapshot().receiving,"failed disable gate closed");}
        System.out.println("RDS extended production JVM regression PASS: "+checks+" checks");
    }
}
