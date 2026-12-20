# Security

Paneturner handles live pictures from inside a home. Please report a problem **privately**: on GitHub, open the **Security** tab and choose **Report a vulnerability**. Do not put it in a public issue.

## What is protected

- **Only your mirror and your server can talk to each other.** Both prove that they know the key before any picture is sent, so a stranger on your network can neither receive pictures by posing as the server nor feed it false ones.
- **Pictures are encrypted on the way** (AES-256-GCM, new keys for every connection). Changed, repeated or reordered messages end the connection. The format is described at the top of [`server/paneturner/link.py`](server/paneturner/link.py).
- **Nothing is stored.** Neither the app nor the server has code that writes a picture to disk.
- **The server runs with few rights:** not as root, with a read-only file system, no Linux capabilities, and limits on memory, processor time and processes. It accepts only JPEG pictures up to 1920 pixels and handles at most 8 connections at a time.
- **The model file is checked** against a fixed SHA-256 when you build.
- **The app cannot be started or reconfigured by other ordinary apps** on the mirror, only over `adb`.

## What is not protected

- **The key.** Whoever has it can pose as your server and receive pictures. It is in `server/.env` on your server and in the app's private storage on the mirror. Never share either. To change it, put a new one in `.env`, run `docker compose up -d` and run the `am startservice` line again.
- **Recorded traffic, if the key leaks later.** There is no forward secrecy.
- **The message to Home Assistant** is ordinary `http` unless your webhook address starts with `https`. It holds no pictures, but somebody who reads your network traffic could learn the webhook name and send false gestures from inside your network.
- **A busy attacker on your own network** can keep the server busy so that gestures stop working. They still get no pictures.
- **Somebody with control of your server or with `adb` access to the mirror** can see what the camera sees.
- **The mirror itself** runs Android 6, which no longer gets security updates. Keep it on a network you trust and do not expose it or port 18097 to the internet.
