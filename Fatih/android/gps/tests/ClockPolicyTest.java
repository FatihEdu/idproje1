package com.fmweather.grandneo.gpstime.v10;
import java.io.BufferedReader;
import java.io.FileReader;
import java.text.SimpleDateFormat;
import java.util.TimeZone;

public final class ClockPolicyTest {
    private static int count;
    private static void check(boolean b,String label){if(!b)throw new AssertionError(label);count++;}
    private static String msg(String payload){int x=0;for(int i=0;i<payload.length();i++)x^=payload.charAt(i);return "$"+payload+"*"+String.format(java.util.Locale.US,"%02X",x);}
    private static String rmc(String time,String date,String status){return msg("GPRMC,"+time+","+status+",,,,,,,"+date+",,,N");}
    private static long parse(String t)throws Exception{SimpleDateFormat f=new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSS'Z'");f.setTimeZone(TimeZone.getTimeZone("UTC"));return f.parse(t).getTime();}
    public static void main(String[] args)throws Exception{
        long actual=parse("2026-11-28T11:32:40.830Z");
        long raw=NmeaTimeParser.parseRawRmc("113240.830","140407");
        check(raw+GpsEpoch.PERIOD_MS==actual,"exact observed rollover");
        check(GpsEpoch.correct(raw)==actual,"rollover");
        check(GpsEpoch.correct(actual)==actual,"no double correction");
        check(GpsEpoch.correct(GpsEpoch.MIN_MS-1)==null,"era gap");
        check(GpsEpoch.correct(GpsEpoch.MIN_MS)==GpsEpoch.MIN_MS,"era start");
        check(GpsEpoch.correct(GpsEpoch.MAX_MS)==null,"era end");
        check(GpsEpoch.correct(Long.MAX_VALUE)==null && GpsEpoch.correct(Long.MIN_VALUE)==null,"overflow inputs");
        check(NmeaTimeParser.parseRmcTimeDate("113240.830","140407")==actual,"corrected RMC");
        check(NmeaTimeParser.parseZda("113240.830","14","04","2007")==actual,"corrected ZDA");
        check(NmeaTimeParser.parseRawRmc("123000.","140407")==null,"bare decimal");
        check(NmeaTimeParser.parseRawRmc("123060","140407")==null,"unsupported leap second not fabricated");
        check(NmeaTimeParser.parseRawRmc("123000","310207")==null,"calendar strict");
        ClockPolicy p=new ClockPolicy();
        check(p.choose(1000)==null,"initial unavailable");
        check(!p.acceptNmea(rmc("113240.830","140407","V"),1000),"one message insufficient");
        check(p.acceptNmea(rmc("113241.830","140407","V"),2000),"void RMC accepted");
        ClockPolicy.Anchor a=p.choose(2100);
        check(a!=null && a.utc==actual+1000 && a.raw==raw+1000,"anchor actual");
        check("NMEA_TIME_UNVERIFIED".equals(p.quality(a,2100)),"unverified label");
        check(!p.acceptNmea(rmc("113241.830","140407","V"),3000),"duplicate not refresh");
        check(p.nmea().mono==2000,"duplicate retained age");
        check(!p.acceptNmea(rmc("113242.830","140407","V")+"X",3000),"bad checksum");
        check(!p.acceptNmea(rmc("113242.830","140407","X"),3000),"bad status");
        check(!p.acceptNmea(rmc("113242.830","140407","V"),1999),"out-of-order callback");
        check(p.acceptNmea(rmc("113242.830","140407","V"),3000),"normal progress");
        check(!p.acceptNmea(rmc("123242.830","140407","V"),4000),"jump requires new confirmation");
        check(p.nmea().mono==3000,"jump not accepted immediately");
        check(p.acceptNmea(rmc("123243.830","140407","V"),5000),"reacquisition still unverified");
        check(p.acceptFix(raw+5000,6000,6100),"rollover fix");
        check(!p.acceptFix(raw+6000,6200,6100),"future fix");
        check(!p.acceptFix(raw+6000,6000,6200),"repeated fix");
        check("GNSS_FIX_TIME".equals(p.quality(p.choose(6100),6100)),"fix preference");
        check("HOLDOVER".equals(p.quality(p.choose(70000),70000)),"holdover");
        check(p.choose(3607000)==null,"expiration");
        ClockPolicy restored=new ClockPolicy(); restored.restore(p.fix(),p.nmea(),6200);
        check("HOLDOVER".equals(restored.quality(restored.choose(6200),6200)),"restored not fresh");
        check(restored.choose(1)==null,"regressed monotonic unavailable");
        restored.restore(new ClockPolicy.Anchor(raw,actual+1,6000,"GPS_FIX"),null,6200);
        check(restored.choose(6200)==null,"corrupt persistence rejected");
        ClockPolicy z=new ClockPolicy();
        check(!z.acceptNmea(msg("GPZDA,235959.000,14,04,2007,00,00"),1000),"ZDA pending");
        check(z.acceptNmea(msg("GPZDA,000000.000,15,04,2007,00,00"),2000),"ZDA midnight");
        check(z.nmea().utc==parse("2026-11-29T00:00:00.000Z"),"midnight date");
        System.out.println("ClockPolicy: "+count+"/"+count+" PASS");
        if(args.length>0){
            ClockPolicy replay=new ClockPolicy(); int rows=0,accepted=0;long max=0;
            BufferedReader br=new BufferedReader(new FileReader(args[0]));String l;
            while((l=br.readLine())!=null){if(l.startsWith("#"))continue;String[] r=l.split("\\t");rows++;
                long mono=Long.parseLong(r[0]),host=Long.parseLong(r[4]);
                if(replay.acceptNmea(rmc(r[1],r[2],r[3]),mono))accepted++;
                ClockPolicy.Anchor b=replay.choose(mono);
                if(b!=null){long diff=Math.abs(b.utc+b.age(mono)-host);max=Math.max(max,diff);if(diff>5000)throw new AssertionError("Replay mismatch "+diff);}
            }br.close();if(rows<150||accepted<150)throw new AssertionError("Insufficient replay acceptance "+accepted+"/"+rows);
            System.out.println("Physical v08 snapshot replay: "+accepted+"/"+rows+" accepted (first sample deliberately pending), max host difference "+max+" ms");
        }
    }
}
