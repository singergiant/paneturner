package io.github.singergiant.paneturner;

import android.content.*;

public class BootReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        if (Intent.ACTION_BOOT_COMPLETED.equals(i.getAction())) c.startService(new Intent(c, EyeService.class));
    }
}
