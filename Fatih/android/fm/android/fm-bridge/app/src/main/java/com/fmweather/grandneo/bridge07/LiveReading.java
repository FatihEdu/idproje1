package com.fmweather.grandneo.bridge07;

/** Freshness policy used by the actual native screen, independent of Android UI. */
final class LiveReading {
    static final long STATUS_MAX_AGE_MS=3000;
    static final long CONTENT_MAX_AGE_MS=15000;
    final boolean fresh,radioOn,rdsOn,showContent,showPs,showRt;
    LiveReading(boolean hasStatus,long age,boolean radioOn,boolean rdsOn,
                long frequency,RdsState.Snapshot content,long now) {
        fresh=hasStatus && age>=0 && age<=STATUS_MAX_AGE_MS;
        this.radioOn=fresh && radioOn;
        this.rdsOn=this.radioOn && rdsOn;
        boolean active=this.rdsOn && content!=null && content.received && content.receiving
            && content.frequency==frequency && content.contentAt>=0
            && now>=content.contentAt && now-content.contentAt<=CONTENT_MAX_AGE_MS;
        showPs=active && content.psAt>=0 && now>=content.psAt && now-content.psAt<=CONTENT_MAX_AGE_MS;
        showRt=active && content.rtAt>=0 && now>=content.rtAt && now-content.rtAt<=CONTENT_MAX_AGE_MS;
        showContent=showPs || showRt;
    }
}

