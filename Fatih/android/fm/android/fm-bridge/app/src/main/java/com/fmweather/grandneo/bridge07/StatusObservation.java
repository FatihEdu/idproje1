package com.fmweather.grandneo.bridge07;

/** Publish a value and its measurement timestamp as one immutable reference. */
final class StatusObservation<T> {
    final T value;
    final long observedAt;
    StatusObservation(T value,long observedAt) { this.value=value;this.observedAt=observedAt; }
    long ageAt(long now) { return value==null || observedAt<0 || now<observedAt ? -1 : now-observedAt; }
}

