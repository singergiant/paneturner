# Security

Paneturner processes live camera frames inside a home. Please report vulnerabilities **privately** via GitHub's **Security → Report a vulnerability** tab rather than a public issue.

## What is protected

- **Mutual authentication:** both mirror and server prove they hold the shared key (HMAC-SHA256) before any frame is sent, preventing rogue servers or spoofed frames on the LAN.
- **Encrypted transport:** frames use AES-256-GCM with fresh per-connection keys and message counters (tampered, replayed, or reordered messages terminate the connection). Protocol details are at the top of [`server/paneturner/link.py`](server/paneturner/link.py).
- **No stored images:** neither the app nor the server writes pictures to disk. Optional `SIGUSR1` debug dumps contain only numeric joint coordinates and are written atomically (`0600`) to a capped `/tmp` tmpfs.
- **Least-privilege container:** runs non-root with a read-only root filesystem, `noexec`/`nosuid` 16 MB `/tmp`, all Linux capabilities dropped, memory/CPU/PID limits, JPEG-only validation (≤ 1920 px), and at most 8 concurrent connections.
- **Verified model:** the Docker build verifies the MoveNet TFLite file against a pinned SHA-256.
- **Locked-down Android service:** `EyeService` requires `android.permission.DUMP` (only `adb` and the app itself can reconfigure or start it), and `android:allowBackup="false"`.

## What is not protected

- **Shared key compromise:** anyone with `PANETURNER_KEY` (stored in `server/.env` and the app's private `SharedPreferences`) can impersonate your server and receive frames. Rotate it by updating `.env`, running `docker compose up -d`, and pushing the new key via `am startservice ... --es key <new-key>`.
- **Forward secrecy:** captured ciphertext can be decrypted if the shared key leaks later.
- **Home Assistant webhook transport:** uses plain HTTP unless `PANETURNER_WEBHOOK` uses `https://`. Webhooks contain no images, but a LAN eavesdropper could learn the webhook ID and trigger fake gestures.
- **LAN denial of service:** an attacker on your local network can saturate the server's connection slots (without obtaining any frames).
- **Host or `adb` compromise:** anyone with control of your server or `adb` access to the mirror can access the camera feed.
- **Mirror OS age:** the Gen 1 Mirror runs Android 6 (no longer receiving security patches). Keep it on a trusted VLAN/LAN and never expose it or port `18097` to the internet.
