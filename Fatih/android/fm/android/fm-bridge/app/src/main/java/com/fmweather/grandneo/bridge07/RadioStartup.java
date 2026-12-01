package com.fmweather.grandneo.bridge07;

/** Power-on may reset the tuner; always restore explicit desired settings in order. */
final class RadioStartup {
    interface Tuner {
        void power(boolean enabled) throws Exception;
        void listen() throws Exception;
        void tune(long khz) throws Exception;
        void rds(boolean enabled) throws Exception;
        void speaker(boolean enabled) throws Exception;
        void volume(long value) throws Exception;
    }
    static void apply(Tuner tuner,long frequency,boolean rds,Boolean speaker,Long volume) throws Exception {
        tuner.power(true);tuner.listen();tuner.tune(frequency);tuner.rds(rds);
        if(speaker!=null)tuner.speaker(speaker.booleanValue());
        if(volume!=null)tuner.volume(volume.longValue());
    }
}

