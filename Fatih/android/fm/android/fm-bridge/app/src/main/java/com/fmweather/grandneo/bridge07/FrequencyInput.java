package com.fmweather.grandneo.bridge07;

/** Only an explicitly unsent edit may differ from the measured frequency. */
final class FrequencyInput {
    private boolean draft;
    void edited() { draft=true; }
    void applied() { draft=false; }
    void discard() { draft=false; }
    boolean isDraft() { return draft; }
    boolean followsReceiver() { return !draft; }
    static String mhz(long khz) {
        return String.format(java.util.Locale.US,"%.3f",khz/1000.0).replace('.',',');
    }
}

