<p align="center"><img src="docs/images/banner.svg" alt="Paneturner: improved gesture control for your smart mirror" width="100%"></p>

**Paneturner** lets you swipe through the pages of a smart mirror by moving your hand, without touching anything. It was made to improve upon the gestures in [Lemon Glass Panes](https://github.com/git-nimrod/glass-panes), the software that gives the Lululemon Studio Mirror (Gen 1) a new life with Home Assistant.

**Why?** Lemon Glass Panes has swipes built in, and they run entirely on the mirror. They look for movement, though, and on our Mirror many swipes were missed, or the arm on its way back turned the page back. Paneturner looks at where your shoulders and wrists are instead, and leaves that work to a computer with more power. Everything else stays Lemon Glass Panes: Paneturner only replaces the gestures. If the built-in swipes work well for you, you do not need this.

**How?** A small app on the mirror sends camera pictures to a server in your own home. The server finds your shoulders and wrists, recognizes the gesture and turns the page.

> [!IMPORTANT]
> **This is an early version.** The gesture rules have been used on one Mirror by one person. The encrypted connection in this version is newer: it has been tested on a PC and in an Android 6 emulator, [not yet on a real Mirror](#what-has-been-tested). Reports from other homes are very welcome.

## The gestures

<p align="center"><img src="docs/images/gestures.svg" alt="Swipe left for the next page, swipe right for the previous page, or raise a hand for the next page" width="100%"></p>

- **Either hand works in both directions**, at waist height or higher.
- **Let your hand drop between two gestures.** That is how Paneturner knows you are done, so your returning arm does not turn the page back.
- You choose what counts: swipe, raise hand, both or neither; which hand; and which direction means "next".

## Settings in Home Assistant

<p align="center"><img src="docs/images/settings.png" alt="The settings page in Home Assistant: gesture, hand, direction, page order, try-it buttons and a gesture log" width="100%"></p>

The **gesture log** shows everything the camera recognized and, when a gesture did not count, why. Optional labels at the bottom of each page show which page lies on each side, like pages in a book:

<p align="center"><img src="docs/images/pages.svg" alt="Three example pages with the neighbouring page named at the bottom left and right" width="100%"></p>

## How it works

<p align="center"><img src="docs/images/how-it-works.svg" alt="The mirror app sends encrypted pictures to your home server, the server tells Home Assistant about a gesture, and Home Assistant changes the page" width="100%"></p>

More detail, including how to add a gesture of your own: [docs/how-it-works.md](docs/how-it-works.md).

### Privacy

This puts a camera in your home to work, so here is exactly what happens:

- Pictures go from the mirror to **your own server** and nowhere else. There is no cloud service and no account.
- The connection is encrypted, and the mirror sends nothing until the server has proved that it knows your key.
- Neither side stores pictures. Each one is dropped after one look.
- The server keeps about 20 minutes of body numbers (such as "left wrist 40 % above the shoulder") in memory, to help with fault finding.
- Home Assistant only gets messages such as `swipe, right hand, left` and `somebody is there`.

See [SECURITY.md](SECURITY.md) for what is and is not protected.

## What you need

| | |
|---|---|
| **Mirror** | A Gen 1 Lululemon Studio Mirror that already runs Lemon Glass Panes. Other Android 6+ displays with a camera may work, but nobody has tried. |
| **Home Assistant** | 2026.10 or newer, with the Lemon Glass Panes integration. |
| **A server** | Any always-on 64-bit computer with Docker on the same network. It needs about 400 MB of memory. On an Intel N100, one look takes about 25 ms. |
| **A computer with `adb`** | Only to install the app, over USB. The mirror must already trust this computer, as it does after flashing. |

> [!NOTE]
> **Android lets one app use the camera at a time.** While Paneturner runs, the camera features of Lemon Glass Panes (its own swipes and presence detection) must be off. Paneturner gives you its own "somebody is there" switch instead.

## Install

### 1. Home Assistant

1. Copy [`home-assistant/paneturner.yaml`](home-assistant/paneturner.yaml) to `packages/paneturner.yaml` in your Home Assistant configuration folder.
2. Make sure `configuration.yaml` loads packages:
   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```
3. Think of a long random name, for example with `openssl rand -hex 16`, and put it in `secrets.yaml`. Treat it like a password.
   ```yaml
   paneturner_webhook: paneturner-<your random name>
   ```
4. If your display is not called `mirror` in Lemon Glass Panes, replace the name in both `paneturner.yaml` and `dashboard.yaml`. The top of each file says how.
5. Restart Home Assistant.
6. Add the settings page: **Settings > Dashboards > Add dashboard > New dashboard from scratch**. Open it, choose **Edit > ⋮ > Raw configuration editor** and paste [`home-assistant/dashboard.yaml`](home-assistant/dashboard.yaml).

The **Previous** and **Next** buttons on that page should already work. The first time, the page order is filled with the panes you made yourself.

### 2. The server

```bash
git clone https://github.com/singergiant/paneturner.git
cd paneturner/server
cp .env.example .env && chmod 600 .env
openssl rand -hex 32          # your key
nano .env                     # fill in the server's address, the key and the webhook address
docker compose up -d --build
docker logs -f paneturner     # should say: waiting for the mirror
```

The build downloads Google's MoveNet model and checks that it is exactly the file this was tested with. **Do not forward port 18097 to the internet.**

### 3. The mirror app

1. In Home Assistant, switch **off** `Swipe between panes` and `Presence detection` of your Lemon Glass Panes display.
2. Get `paneturner.apk` from the [releases](https://github.com/singergiant/paneturner/releases), or [build it yourself](#build-the-app-yourself).
3. Connect the mirror over USB and run this with your own server address and key:
   ```bash
   adb install -r -g paneturner.apk
   adb shell am startservice -n io.github.singergiant.paneturner/.EyeService --es host <server address> --ei port 18097 --es key <your key>
   ```
   *(Tip: prefix the `am startservice` command with a space in bash/zsh—or clear your shell history afterwards—so the key is not saved in your command history.)*

`docker logs paneturner` now says `mirror connected`. Stand where you can see yourself from the hips up, let your arms hang for a second, and swipe. The app remembers its settings and starts again by itself after a power cut.

### 4. Page labels (optional)

Add two **Entity value** widgets at the bottom of each pane, one on the left with `sensor.paneturner_left_label` and one on the right with `sensor.paneturner_right_label`.

## Use it for something else

Every gesture that counts also fires the event `paneturner_gesture` in Home Assistant, with `gesture`, `hand` and `direction`:

```yaml
triggers:
  - trigger: event
    event_type: paneturner_gesture
    event_data: {gesture: raise}
actions:
  - action: light.toggle
    target: {entity_id: light.bedroom}
```

`input_boolean.paneturner_someone_there` is on while somebody stands in view and goes off about 20 seconds after they leave. Since Lemon Glass Panes' built-in presence detection must be off, you can use it to dim the display when nobody is around:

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
> On a Gen 1 Lululemon Studio Mirror, dim the backlight (`number.glass_panes_mirror_brightness`) rather than switching the screen completely off (`switch.glass_panes_mirror_screen`): cutting the panel on a Gen 1 can wake it with horizontal lines that require a power cycle to clear.

## When something does not work

| What you see | What to try |
|---|---|
| A swipe does nothing | Look at the gesture log. *Hand had not dropped to the side first*: let your arm hang for a moment. *Person not steady in view*: step closer or farther; your shoulders should fill a fifth to half of the picture's width. Nothing in the log at all: raise your hand a little and move it clearly past the middle of your body. |
| `wrong key` in the server log | The key in `.env` and the one given to the app differ. Run the `am startservice` line again. |
| `the camera gave no picture` | Another app is using the camera. Check that presence detection in Lemon Glass Panes is off. |
| The mirror does not connect | `adb logcat -s Paneturner` on the mirror's side says why. |
| It never sees anybody | The picture may be lying on its side. Try another value for `PANETURNER_ROTATE` in `.env`, then `docker compose up -d`. |
| The page changes but the gesture log stays empty | That is not Paneturner. Switch off `Swipe between panes` in Lemon Glass Panes. |

**Remove it:** `adb uninstall io.github.singergiant.paneturner`, `docker compose down` in the `server` folder, delete the package file and restart Home Assistant. Then switch presence detection in Lemon Glass Panes back on.

## Build the app yourself

You need a JDK (17 or newer) and the Android SDK; no Gradle.

```bash
sdkmanager "platforms;android-23" "build-tools;35.0.0"
ANDROID_HOME=/path/to/sdk bash mirror-app/build.sh
```

The script makes a signing key of your own in `mirror-app/build/`. Keep it: Android only accepts updates signed with the same key.

Run the tests with `cd server && pip install -r requirements.txt pytest && python -m pytest`.

## What has been tested

| | |
|---|---|
| Gesture rules | Live trials during one evening, on one Gen 1 Mirror with one person. The swipe cases in `server/tests` run 200 times each with noise and lost looks. |
| Mirror app, camera part | On that same Mirror, with the version before encryption. |
| Encrypted connection | Automatic tests, including the app's own Java code against the server, and the whole app in an Android 6 emulator. **Not yet on a real Mirror.** |
| Home Assistant package | On a fresh Home Assistant 2026.11.3 with a stand-in for the Lemon Glass Panes integration. |
| **Not tested** | Several people in view, children, seated use, very dark rooms, other mirrors. |

## Thanks

- [Lemon Glass Panes](https://github.com/git-nimrod/glass-panes) by git-nimrod and contributors, which makes the Mirror useful again. Paneturner is a separate project and is not part of it. The way pictures are cropped around a person follows its code (MIT).
- [MoveNet](https://www.kaggle.com/models/google/movenet) by Google (Apache License 2.0).

Not connected with or endorsed by lululemon. Paneturner is [MIT licensed](LICENSE).
