package com.fmweather.grandneo.gpstime.v10;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

public final class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent != null && Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())) {
            Intent start = new Intent(context, GpsTimeService.class);
            start.putExtra("action", "start");
            start.putExtra("request_id", "boot_auto_start_v10");
            start.putExtra("sequence", 0);
            context.startService(start);
        }
    }
}
