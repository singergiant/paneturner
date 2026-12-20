package io.github.singergiant.paneturner;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.hardware.Camera;
import android.net.wifi.WifiManager;
import android.os.*;
import android.util.Log;
import java.io.*;
import java.net.*;
import java.util.List;

/**
 * The mirror's eye: sends small camera pictures to the Paneturner server on the home network, one at a time, as often as
 * the server asks. Nothing is stored. The camera is open only while the server is connected, so stopping the server frees
 * it for other apps.
 *
 * Per picture: we send a JPEG (empty = the camera gave nothing), the server answers with the milliseconds to wait before
 * the next one, or -1 = the picture is broken, open the camera again. See Link for how the line is protected.
 */
@SuppressWarnings("deprecation")
public class EyeService extends Service {
    static final String TAG = "Paneturner";
    private static final int W = 640, H = 480, QUALITY = 60;
    private volatile boolean alive;
    private Thread worker;
    private HandlerThread camThread;
    private Handler camHandler;
    private Camera cam;                         // only touched on camThread
    private SurfaceTexture texture;
    private final Object lock = new Object(), powerLock = new Object();
    private byte[] frame = new byte[W * H * 3 / 2];
    private boolean want, fresh;
    private volatile Socket socket;
    private PowerManager.WakeLock wake;
    private WifiManager.WifiLock wifi;

    private static final class Buffer extends ByteArrayOutputStream {
        Buffer(int size) { super(size); }
        byte[] raw() { return buf; }
    }

    @Override public IBinder onBind(Intent i) { return null; }

    @Override public int onStartCommand(Intent i, int flags, int id) {
        if (i != null && (i.hasExtra("host") || i.hasExtra("port") || i.hasExtra("key"))) {
            SharedPreferences.Editor ed = getSharedPreferences("eye", 0).edit();
            if (i.hasExtra("host")) ed.putString("host", i.getStringExtra("host"));
            if (i.hasExtra("port")) ed.putInt("port", i.getIntExtra("port", 18097));
            if (i.hasExtra("key")) ed.putString("key", i.getStringExtra("key"));
            ed.commit();
            Log.i(TAG, "settings saved");
            close(socket);                      // reconnect with the new settings
            if (worker != null) worker.interrupt();
        }
        if (worker == null) {
            startForeground(1, new Notification.Builder(this).setSmallIcon(android.R.drawable.ic_menu_camera)
                .setContentTitle("Paneturner").setPriority(Notification.PRIORITY_MIN).build());
            wake = ((PowerManager) getSystemService(POWER_SERVICE)).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, TAG);
            wake.setReferenceCounted(false);
            wifi = ((WifiManager) getApplicationContext().getSystemService(WIFI_SERVICE)).createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, TAG);
            wifi.setReferenceCounted(false);
            camThread = new HandlerThread("eye-camera"); camThread.start(); camHandler = new Handler(camThread.getLooper());
            alive = true;
            worker = new Thread(new Runnable() { public void run() { work(); } }, "eye-sender"); worker.start();
        }
        return START_STICKY;
    }

    @Override public void onDestroy() {
        alive = false; close(socket);
        if (worker != null) worker.interrupt();
        if (camHandler != null) closeCamera();
        if (camThread != null) camThread.quitSafely();
        release();
    }

    private void work() {
        int fails = 0; boolean loggedMissing = false;
        while (alive) {
            SharedPreferences p = getSharedPreferences("eye", 0);
            String host = p.getString("host", null), key = p.getString("key", null);
            if (host != null && !host.isEmpty() && key != null && !key.isEmpty()) {
                loggedMissing = false;
                long began = SystemClock.elapsedRealtime();
                try { session(host, p.getInt("port", 18097), key); }
                catch (Exception e) { Log.w(TAG, "connection: " + e.getClass().getSimpleName() + " " + e.getMessage()); }
                close(socket); socket = null;
                fails = SystemClock.elapsedRealtime() - began > 30000 ? 0 : fails + 1;
                if (fails >= 2) { closeCamera(); release(); }      // a short Wi-Fi drop keeps the camera; a stopped server frees it
                nap(fails < 2 ? 500 : 5000);
            } else {
                if (!loggedMissing) { Log.i(TAG, "waiting for host and key"); loggedMissing = true; }
                nap(5000);
            }
        }
        release();
    }

    private void session(String host, int port, String key) throws Exception {
        Socket s = new Socket(); socket = s;
        s.connect(new InetSocketAddress(host, port), 4000); s.setSoTimeout(5000); s.setTcpNoDelay(true);
        Link line = new Link(s.getInputStream(), s.getOutputStream(), key);
        Log.i(TAG, "connected");
        acquire();
        openCamera();
        byte[] mine = new byte[frame.length]; Buffer jpeg = new Buffer(60000);
        Rect all = new Rect(0, 0, W, H); long sent = 0, t0 = SystemClock.elapsedRealtime(); int misses = 0;
        while (alive) {
            if (!take(mine)) {
                // no picture for 4 s: an empty message keeps the line open, and the camera is opened again
                line.send(new byte[0], 0); line.receiveInt();
                Log.w(TAG, "no picture from the camera, reopening"); closeCamera(); nap(Math.min(30000, 1000 << Math.min(5, misses++))); openCamera();
                continue;
            }
            jpeg.reset(); new YuvImage(mine, ImageFormat.NV21, W, H, null).compressToJpeg(all, QUALITY, jpeg);
            line.send(jpeg.raw(), jpeg.size());
            int wait = line.receiveInt(); misses = 0;
            if (wait < 0) { Log.w(TAG, "server says the picture is broken, reopening"); closeCamera(); nap(1500); openCamera(); }
            else if (wait > 0) nap(Math.min(wait, 3000));
            if (++sent % 600 == 0) Log.i(TAG, "sent " + sent + " pictures, " + sent * 1000 / Math.max(1, SystemClock.elapsedRealtime() - t0) + "/s, last " + jpeg.size() / 1024 + " KB");
        }
    }

    /** The next picture the camera makes from now on (never an old one). */
    private boolean take(byte[] into) throws InterruptedException {
        synchronized (lock) {
            fresh = false; want = true;
            long until = SystemClock.elapsedRealtime() + 4000, left;
            while (!fresh && (left = until - SystemClock.elapsedRealtime()) > 0) lock.wait(left);
            want = false;
            if (fresh) System.arraycopy(frame, 0, into, 0, into.length);
            return fresh;
        }
    }

    private void openCamera() { camHandler.post(new Runnable() { public void run() {
        if (cam != null) return;
        Camera c = null;
        try {
            int id = 0; Camera.CameraInfo info = new Camera.CameraInfo();
            for (int i = 0; i < Camera.getNumberOfCameras(); i++) { Camera.getCameraInfo(i, info); if (info.facing == Camera.CameraInfo.CAMERA_FACING_FRONT) { id = i; break; } }
            c = Camera.open(id);
            Camera.Parameters p = c.getParameters(); p.setPreviewSize(W, H); p.setPreviewFormat(ImageFormat.NV21);
            int[] best = null;                  // the steadiest range at the camera's top rate
            for (int[] r : p.getSupportedPreviewFpsRange()) if (best == null || r[1] > best[1] || (r[1] == best[1] && r[0] > best[0])) best = r;
            if (best != null) p.setPreviewFpsRange(best[0], best[1]);
            c.setParameters(p);
            texture = new SurfaceTexture(11); c.setPreviewTexture(texture);
            for (int i = 0; i < 2; i++) c.addCallbackBuffer(new byte[W * H * 3 / 2]);
            c.setPreviewCallbackWithBuffer(new Camera.PreviewCallback() { public void onPreviewFrame(byte[] d, Camera k) {
                synchronized (lock) { if (want && !fresh && d != null && d.length == frame.length) { System.arraycopy(d, 0, frame, 0, d.length); fresh = true; lock.notifyAll(); } }
                if (d != null) k.addCallbackBuffer(d);
            } });
            c.setErrorCallback(new Camera.ErrorCallback() { public void onError(int e, Camera k) { Log.w(TAG, "camera error " + e); dropCamera(); } });
            c.startPreview(); cam = c;
            Log.i(TAG, "camera open " + W + "x" + H + (best == null ? "" : " at " + best[0] / 1000 + "-" + best[1] / 1000));
        } catch (Exception e) {
            Log.w(TAG, "camera: " + e.getMessage());
            if (c != null) try { c.release(); } catch (Exception x) { }
        }
    } }); }

    private void closeCamera() { camHandler.post(new Runnable() { public void run() { dropCamera(); } }); }

    private void dropCamera() {
        if (cam == null) return;
        try { cam.setPreviewCallbackWithBuffer(null); cam.stopPreview(); } catch (Exception e) { }
        try { cam.release(); } catch (Exception e) { }
        cam = null; if (texture != null) { texture.release(); texture = null; }
        Log.i(TAG, "camera closed");
    }

    private void acquire() { synchronized (powerLock) { if (wake != null && !wake.isHeld()) wake.acquire(); if (wifi != null && !wifi.isHeld()) wifi.acquire(); } }
    private void release() { synchronized (powerLock) { if (wake != null && wake.isHeld()) wake.release(); if (wifi != null && wifi.isHeld()) wifi.release(); } }
    private static void close(Socket s) { if (s != null) try { s.close(); } catch (IOException e) { } }
    private static void nap(long ms) { try { Thread.sleep(ms); } catch (InterruptedException e) { } }
}
