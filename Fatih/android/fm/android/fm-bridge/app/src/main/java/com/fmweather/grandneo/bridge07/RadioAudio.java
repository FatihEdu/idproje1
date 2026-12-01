package com.fmweather.grandneo.bridge07;

/** Samsung's tuner and Android's FM output are separate control planes. */
final class RadioAudio {
    interface Tuner {
        void speaker(boolean enabled) throws Exception;
        void volume(long value) throws Exception;
        long volume() throws Exception;
        long maximum() throws Exception;
    }
    interface Output {
        void speaker(boolean enabled) throws Exception;
        boolean speaker() throws Exception;
        void volume(int value) throws Exception;
        int volume() throws Exception;
        int maximum() throws Exception;
        void syncMute() throws Exception;
    }
    private final Tuner tuner;
    private final Output output;
    RadioAudio(Tuner tuner,Output output){this.tuner=tuner;this.output=output;}
    void speaker(boolean enabled) throws Exception {
        tuner.speaker(enabled);
        output.speaker(enabled);
        if(output.speaker()!=enabled)throw new IllegalStateException("AUDIO_POLICY_ROUTE_MISMATCH");
        // Output devices have separate saved levels. Keep the destination's
        // actual Android level and synchronize the tuner gain to that level.
        volume(output.volume());
    }
    void volume(long value) throws Exception {
        long maximum=tuner.maximum();int streamMaximum=output.maximum();
        if(maximum<=0 || maximum!=streamMaximum)throw new IllegalStateException("AUDIO_VOLUME_RANGE_MISMATCH");
        if(value<0 || value>maximum)throw new IllegalArgumentException("INVALID_VOLUME");
        tuner.volume(value);
        output.volume((int)value);
        if(output.volume()!=value)throw new IllegalStateException("AUDIO_STREAM_VOLUME_MISMATCH");
        if(tuner.volume()!=value)throw new IllegalStateException("VOLUME_MISMATCH");
        output.syncMute();
    }
}
