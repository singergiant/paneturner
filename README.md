<p align="center"><img src="docs/images/banner.svg" alt="Paneturner: improved gesture control for your smart mirror" width="100%"></p>

**Paneturner** adds touch-free hand gestures to smart mirrors running [Lemon Glass Panes](https://github.com/git-nimrod/glass-panes) and Home Assistant.

- **Why:** Lemon Glass Panes' built-in swipes run on the mirror itself and track raw motion. On our Gen 1 Lululemon Studio Mirror, many swipes were missed or reversed by the returning arm. Paneturner tracks your shoulders and wrists on a home server instead—everything else stays Lemon Glass Panes. If the built-in swipes already work well for you, you don't need this.
- **How:** A tiny Android app sends encrypted camera frames to a Docker server on your LAN. The server runs pose detection (MoveNet) and sends gesture events to Home Assistant to flip pages.

> [!IMPORTANT]
> **Early version.** The gesture rules have been tested on one Gen 1 Mirror by one person. The encrypted transport has passed automated tests and Android 6 emulator runs, [not yet on a real Mirror](#what-has-been-tested). Feedback from other setups is welcome.

## Gestures

<p align="center"><img src="docs/images/gestures.svg" alt="Swipe left for the next page, swipe right for the previous page, or raise a hand for the next page" width="100%"></p>

- **Either hand works in both directions**, at waist height or higher.
- **Drop your hand between gestures** so your returning arm doesn't flip the page back.
- **Configurable in Home Assistant:** choose swipe, raise hand, both, or off; which hand counts; and which direction means "next".

## Home Assistant dashboard

<p align="center"><img src="docs/images/settings.png" alt="The settings page in Home Assistant: gesture, hand, direction, page order, try-it buttons and a gesture log" width="100%"></p>

The **gesture log** shows every recognized gesture and why ignored movements didn't count. Optional bottom labels show the neighboring pages like a book:

<p align="center"><img src="docs/images/pages.svg" alt="Three example pages with the neighbouring page named at the bottom left and right" width="100%"></p>

## How it works

<p align="center"><img src="docs/images/how-it-works.svg" alt="The mirror app sends encrypted pictures to your home server, the server tells Home Assistant about a gesture, and Home Assistant changes the page" width="100%"></p>

See [docs/how-it-works.md](docs/how-it-works.md) for architecture details, rule tuning, and adding custom gestures.

### Privacy

- **Local only:** frames travel from the mirror to your home server—no cloud, no accounts.
- **Mutually authenticated & encrypted:** the mirror sends nothing until the server proves it holds your key; all frames use AES-256-GCM.
- **No images saved:** every frame is discarded right after inference.
- **Minimal telemetry:** the server holds ~20 minutes of numeric joint coordinates in RAM for debugging; Home Assistant only receives events like `swipe, right hand, left` and `presence: true`.

See [SECURITY.md](SECURITY.md) for the full threat model.

## Requirements

| Component | Requirement |
|---|---|
| **Mirror** | Gen 1 Lululemon Studio Mirror running Lemon Glass Panes (other Android 6+ camera displays may work, untested). |
| **Home Assistant** | 2026.10+ with the Lemon Glass Panes integration. |
| **Server** | Always-on 64-bit host running Docker on the same LAN (~400 MB RAM; ~25 ms/frame on an Intel N100). |
| **Computer with `adb`** | Needed once over USB to install and configure the mirror app (mirror must already trust this computer). |

> [!NOTE]
> **One camera user at a time:** Android only allows one app to hold the camera. Disable Lemon Glass Panes' built-in swipes and presence detection while Paneturner runs; use `input_boolean.paneturner_someone_there` for presence instead.

## Install

### 1. Home Assistant

1. Copy [`home-assistant/paneturner.yaml`](home-assistant/paneturner.yaml) to `packages/paneturner.yaml` in your Home Assistant config directory.
2. Enable packages in `configuration.yaml` (if not already):
   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```
3. Generate a secret webhook ID (`openssl rand -hex 16`) and add it to `secrets.yaml`:
   ```yaml
   paneturner_webhook: paneturner-<your-random-hex>
   ```
4. If your Lemon Glass Panes display isn't named `mirror`, update the entity/display IDs in both `paneturner.yaml` and `dashboard.yaml` (see the top of each file).
5. Restart Home Assistant.
6. Create the settings dashboard: **Settings > Dashboards > Add dashboard > New dashboard from scratch**, then **Edit > ⋮ > Raw configuration editor** and paste [`home-assistant/dashboard.yaml`](home-assistant/dashboard.yaml).

The **Previous** and **Next** buttons should work right away, with your custom panes pre-filled in order.

### 2. Server

```bash
git clone https://github.com/singergiant/paneturner.git
cd paneturner/server
cp .env.example .env && chmod 600 .env
openssl rand -hex 32          # generate PANETURNER_KEY
nano .env                     # set PANETURNER_BIND, PANETURNER_KEY, and PANETURNER_WEBHOOK
docker compose up -d --build
docker logs -f paneturner     # expect: "Paneturner ... is waiting for the mirror"
```

Set `PANETURNER_WEBHOOK` to `http://<home-assistant-ip>:8123/api/webhook/<your paneturner_webhook>`. Building downloads Google's MoveNet model and verifies its SHA-256. **Never expose port `18097` to the internet.**

### 3. Mirror app

1. In Home Assistant, turn **off** `Swipe between panes` and `Presence detection` on your Lemon Glass Panes display.
2. Download `paneturner.apk` from [Releases](https://github.com/singergiant/paneturner/releases), or [build it yourself](#build-and-test).
3. Connect the mirror over USB and install/configure it:
   ```bash
   adb install -r -g paneturner.apk
   adb shell am startservice -n io.github.singergiant.paneturner/.EyeService --es host <server-ip> --ei port 18097 --es key <your-key>
   ```
   *(Tip: prefix the `am startservice` line with a space in bash/zsh—or clear shell history—so the key isn't saved in history. You can re-run it later with just `--es host` or `--es key` to update one setting.)*

`docker logs paneturner` should now print `mirror connected`. Stand where you're visible from the hips up, let your arms hang briefly, and swipe. Settings persist and the app auto-starts after reboots.

### 4. Page labels (optional)

Add two **Entity value** widgets at the bottom of each pane: `sensor.paneturner_left_label` on the left and `sensor.paneturner_right_label` on the right.

## Automations and presence

Every counted gesture fires the `paneturner_gesture` event with `gesture`, `hand`, and `direction`:

```yaml
triggers:
  - trigger: event
    event_type: paneturner_gesture
    event_data: {gesture: raise}
actions:
  - action: light.toggle
    target: {entity_id: light.bedroom}
```

`input_boolean.paneturner_someone_there` stays `on` while someone is in view and turns `off` ~20 seconds after they leave (or if the mirror disconnects). Use it to dim the mirror when the room is empty:

```yaml
triggers:
  - trigger: state
    entity_id: input_boolean.paneturner_someone_there
actions:
  - action: number.set_value
    target: {entity_id: number.glass_panes_mirror_brightness}
    data:
      value: "{{ 75 if is_state('input_boolean.paneturner_someone_there', 'on') else 0 }}"
```

> [!TIP]
> On a Gen 1 Lululemon Studio Mirror, dim the backlight (`number.glass_panes_mirror_brightness`) instead of turning off `switch.glass_panes_mirror_screen`—powering off the panel can wake it with horizontal lines that require a hard power cycle.

## Troubleshooting

| Symptom | What to check |
|---|---|
| Swipe does nothing | Check the **Gesture log**. *Hand had not dropped to the side first*: lower your arm briefly between swipes. *Person not steady in view*: stand so your shoulders span ~20–50% of the frame. Nothing logged at all: lift your hand above waist height and sweep clearly past center. |
| Works in daylight, misses in dim light | Two-way mirror glass blocks most light. In very dim rooms, MoveNet still spots shoulders (presence works) but wrists blur below threshold. Turn on a room light. |
| `wrong key` in server log | `.env` key and mirror app key don't match. Re-run `am startservice ... --es key <your-key>`. |
| `Home Assistant: HTTPError 404` or `403` | `404`: webhook ID mismatch or Home Assistant hasn't loaded `packages/paneturner.yaml`. `403`: `local_only: true` rejected a reverse proxy—point `PANETURNER_WEBHOOK` directly to Home Assistant's LAN IP. |
| `the camera gave no picture` | Another app holds the camera. Confirm Lemon Glass Panes `Presence detection` is off. |
| Mirror never connects | Check `adb logcat -s Paneturner` on the mirror. |
| Never detects anyone | Image may be rotated. Try another `PANETURNER_ROTATE` (`0`, `90`, `180`, `270`) in `.env`, then `docker compose up -d`. |
| Pages flip but gesture log is empty | Lemon Glass Panes' built-in swipes are still on—disable `Swipe between panes`. |

**Uninstall:** run `adb uninstall io.github.singergiant.paneturner`, `docker compose down` in `server/`, remove `packages/paneturner.yaml`, restart Home Assistant, and re-enable Lemon Glass Panes' presence detection.

## Build and test

**Mirror app** (JDK 17+ and Android SDK, no Gradle):

```bash
sdkmanager "platforms;android-23" "build-tools;35.0.0"
ANDROID_HOME=/path/to/sdk bash mirror-app/build.sh
```

The first build generates a signing keystore in `mirror-app/build/`. Back it up: Android requires the same signing key for future in-place upgrades.

**Server tests & lint:**

```bash
cd server
pip install -r requirements.txt pytest ruff
ruff check paneturner tests
python -m pytest
```

## What has been tested

| Area | Status |
|---|---|
| Gesture rules | Live trials on one Gen 1 Mirror with one person, plus 200× randomized noisy runs per case in `server/tests/`. |
| Mirror camera capture | On that Gen 1 Mirror (pre-encryption build). |
| Encrypted link | Automated tests (including Java `Link.java` against Python server) and full app on Android 6 emulator. **Not yet on a real Mirror.** |
| Home Assistant package | Fresh Home Assistant 2026.11.3 with a mock `glass_panes` integration. |
| **Untested / limited** | Multiple people in view, children, seated use, other mirrors; very dim rooms (presence works, wrists drop out). |

## Credits

- [Lemon Glass Panes](https://github.com/git-nimrod/glass-panes) by git-nimrod and contributors (MIT)—Paneturner is an independent companion project; `pose.py` cropping/sampling follows its `PoseLogic`.
- [MoveNet](https://www.kaggle.com/models/google/movenet) by Google (Apache 2.0).

Not affiliated with or endorsed by lululemon. Licensed under the [MIT License](LICENSE).
