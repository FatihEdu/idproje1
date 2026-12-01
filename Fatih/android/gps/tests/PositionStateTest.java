package com.fmweather.grandneo.gpstime.v10;
public final class PositionStateTest {
    static int n;
    static void check(boolean ok) { if (!ok) throw new AssertionError("case " + (n+1)); n++; }
    public static void main(String[] args) {
        PositionState p = new PositionState();
        check(p.state(200000,true,true).equals("NO_FIX"));
        check(!p.observe(Double.NaN,0,true,10,199000,200000));
        check(!p.observe(91,0,true,10,199000,200000));
        check(!p.observe(0,181,true,10,199000,200000));
        check(!p.observe(0,0,false,10,199000,200000));
        check(!p.observe(0,0,true,0,199000,200000));
        check(!p.observe(0,0,true,Double.POSITIVE_INFINITY,199000,200000));
        check(!p.observe(0,0,true,10,200001,200000));
        check(!p.observe(0,0,true,10,79999,200000));
        check(!p.observe(0,0,true,10,0,200000));
        check(p.observe(0,0,true,10,199000,200000));
        check(p.state(200000,true,true).equals("VALID"));
        check(p.latitude == 0 && p.longitude == 0 && p.accuracy == 10);
        check(!p.observe(41,29,true,10,198999,200000));
        check(!p.observe(41,29,true,10,199000,200000));
        check(p.fixMono==199000 && p.latitude==0);
        check(p.state(319000,true,true).equals("VALID"));
        check(p.state(319001,true,true).equals("STALE"));
        check(p.state(198999,true,true).equals("STALE"));
        check(p.state(200000,false,true).equals("STOPPED"));
        check(p.state(200000,true,false).equals("PROVIDER_DISABLED"));
        check(p.observe(-90,180,true,7,200000,200000));
        check(p.latitude==-90 && p.longitude==180 && p.lastRejection==null);
        p.clear(); check(!p.hasFix() && p.state(200000,true,true).equals("NO_FIX"));
        System.out.println("PositionStateTest: " + n + "/" + n + " PASS");
    }
}
