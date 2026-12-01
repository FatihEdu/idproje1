package com.fmweather.grandneo.gpstime.v10;

/** Pure Java clock selection: no wall time, no inferred synchronization accuracy. */
public final class ClockPolicy {
    public static final long FIX_RECENT_MS = 60000L;
    public static final long NMEA_RECENT_MS = 10000L;
    public static final long HOLDOVER_LIMIT_MS = 3600000L;
    public static final class Anchor {
        public final long raw, utc, mono;
        public final String origin;
        public Anchor(long raw, long utc, long mono, String origin) {
            this.raw=raw; this.utc=utc; this.mono=mono; this.origin=origin;
        }
        public long age(long now) { return now >= mono && mono >= 0 ? now-mono : Long.MAX_VALUE; }
        public boolean usable(long now) {
            Long corrected=GpsEpoch.correct(raw);
            return corrected!=null && corrected.longValue()==utc && age(now)<=HOLDOVER_LIMIT_MS && GpsEpoch.valid(utc+age(now));
        }
    }
    private Anchor pending, nmea, fix;
    private boolean fixLive, nmeaLive;
    private long lastFixMono = -1;
    public Anchor fix() { return fix; }
    public Anchor nmea() { return nmea; }
    public boolean fixLive() { return fixLive; }
    public boolean nmeaLive() { return nmeaLive; }
    public boolean acceptFix(long raw, long mono, long now) {
        Long utc=GpsEpoch.correct(raw);
        if (utc==null || mono>now || mono<=lastFixMono || !"ACCEPT".equals(GpsFixValidator.validate(utc,mono,now))) return false;
        fix=new Anchor(raw,utc,mono,"GPS_FIX"); fixLive=true; lastFixMono=mono; return true;
    }
    /** Two advancing, cadence-consistent observations; duplicates never refresh anchor. */
    public boolean acceptNmea(String sentence,long mono) {
        if (mono<0 || !NmeaTimeParser.checksumOk(sentence)) return false;
        String s=sentence.trim(); String[] p=s.substring(0,s.indexOf('*')).split(",",-1);
        if (!p[0].matches("\\$[A-Z]{2}(RMC|ZDA)")) return false;
        Long raw=null; String origin="";
        if (p[0].endsWith("RMC") && p.length>9 && ("A".equals(p[2])||"V".equals(p[2]))) {
            raw=NmeaTimeParser.parseRawRmc(p[1],p[9]); origin="RMC_"+p[2];
        } else if (p[0].endsWith("ZDA") && p.length>4) {
            raw=NmeaTimeParser.parseRawZda(p[1],p[2],p[3],p[4]); origin="ZDA";
        }
        if (raw==null) return false;
        Long utc=GpsEpoch.correct(raw);
        if (utc==null) return false;
        Anchor a=new Anchor(raw,utc,mono,origin);
        if (pending!=null && (mono<=pending.mono || a.utc==pending.utc)) return false;
        if (nmea!=null && (mono<=nmea.mono || a.utc==nmea.utc)) return false;
        Anchor prev=pending; pending=a;
        if (prev==null) return false;
        long du=a.utc-prev.utc, dm=mono-prev.mono;
        if (du<=0 || du>10000 || dm>10000 || Math.abs(du-dm)>2000) return false;
        nmea=a; nmeaLive=true; return true;
    }
    /** Restored anchors never count as fresh receiver observations. Caller verifies boot UUID. */
    public void restore(Anchor f,Anchor n,long now) {
        fix=f!=null && "GPS_FIX".equals(f.origin) && f.usable(now)?f:null;
        nmea=n!=null && ("RMC_A".equals(n.origin)||"RMC_V".equals(n.origin)||"ZDA".equals(n.origin)) && n.usable(now)?n:null;
        lastFixMono=fix==null?-1:fix.mono;
        fixLive=false; nmeaLive=false; pending=null;
    }
    public Anchor choose(long now) {
        if (fixLive && fix!=null && fix.usable(now) && fix.age(now)<=FIX_RECENT_MS) return fix;
        if (nmeaLive && nmea!=null && nmea.usable(now) && nmea.age(now)<=NMEA_RECENT_MS) return nmea;
        Anchor f=fix!=null && fix.usable(now)?fix:null;
        Anchor n=nmea!=null && nmea.usable(now)?nmea:null;
        if (f==null) return n;
        if (n==null) return f;
        return f.mono>=n.mono?f:n;
    }
    public String quality(Anchor a,long now) {
        if(a==null)return "UNAVAILABLE";
        if(a==fix && fixLive && a.age(now)<=FIX_RECENT_MS)return "GNSS_FIX_TIME";
        if(a==nmea && nmeaLive && a.age(now)<=NMEA_RECENT_MS)return "NMEA_TIME_UNVERIFIED";
        return "HOLDOVER";
    }
}
