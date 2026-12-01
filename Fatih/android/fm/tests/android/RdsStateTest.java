package com.fmweather.grandneo.bridge07;

/** Execute the production callback model on a JVM, without Android test doubles. */
public final class RdsStateTest {
    private static int checks;
    private static void check(boolean value,String message){checks++;if(!value)throw new AssertionError(message);}
    public static void main(String[] args){
        RdsState state=new RdsState();state.observeFrequency(103000);state.setReceiving(true);
        RdsState.Snapshot before=state.snapshot();
        state.accept(103000,"meteorol",null,770111915L);
        check(state.snapshot().received,"PS callback must update state after a prior status snapshot");
        check(!before.received,"old immutable snapshot must not be mutated");
        check("meteorol".equals(state.snapshot().ps),"preserve actual PS");
        check(state.snapshot().contentAt==770111915L,"retain monotonic content time");
        check(state.snapshot().rt==null,"do not invent RadioText");
        state.observeFrequency(103000);check(state.snapshot().received,"same-frequency poll must not clear RDS");
        state.accept(99600,"OTHER",null,770111999L);check("meteorol".equals(state.snapshot().ps),"ignore late content from another station");
        state.accept(0,"       m","weather",770112000L);check("       m".equals(state.snapshot().ps),"preserve PS spaces");
        state.accept(103000,"      me",null,770113000L);check("weather".equals(state.snapshot().rt),"null RT must not erase already received RT");
        state.beginTune(99600);check(!state.snapshot().received && state.snapshot().ps==null && state.snapshot().rt==null,"retuning must clear previous station content");
        state.accept(99600,"        ",null,100);check(!state.snapshot().received,"blank PS is not content");
        state.accept(99600,null,"new station",200);check(state.snapshot().received,"RadioText alone is content");
        state.observeFrequency(87500);check(!state.snapshot().received,"external frequency change must clear old content");
        System.out.println("RdsState production JVM regression PASS: "+checks+" checks");
    }
}
