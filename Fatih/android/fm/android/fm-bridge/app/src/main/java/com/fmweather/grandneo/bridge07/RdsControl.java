package com.fmweather.grandneo.bridge07;

/** Enable always cycles OFF -> ON; never arm the tuner while powered off. */
final class RdsControl {
    interface Hardware { boolean on() throws Exception; void listen() throws Exception; void set(boolean enabled) throws Exception; boolean enabled() throws Exception; }
    static void apply(Hardware hw,RdsState state,boolean enabled) throws Exception {
        state.invalidate();
        if(!hw.on())return; // desired state is stored by the service, not a false live claim
        if(enabled)hw.listen();
        hw.set(false);
        if(hw.enabled())throw new IllegalStateException("RDS_FLAG_MISMATCH");
        if(!enabled)return;
        // Admit callbacks arriving synchronously during enable, but invalidate on failure.
        state.setReceiving(true);
        try {hw.set(true);if(!hw.enabled())throw new IllegalStateException("RDS_FLAG_MISMATCH");}
        catch(Exception e){state.invalidate();throw e;}
    }
}
