# Smart censor

Smart censor blurs adult images on the submissive partner’s display. Detection stays on the device. Either partner can change `video.ml_censor_mode`. New dynamics default to on-device (`client`).

## Modes

| Mode | Behavior |
|------|----------|
| `off` | No scanning |
| `auto` | Run when this device can draw frames |
| `client` | On-device detection (default) |
| `cuda` | Same on-device path today; there is no server GPU worker |

In a video call the overlay sits on the incoming remote video. Instructor playback on the sub’s screen is scanned the same way. The keyholder’s view is not blurred.

## Phone-wide Android censor

The sideloaded APK can watch the rest of the phone, not only UBETRA.

Capture path: **MediaProjection** is the live capture. Accessibility `takeScreenshot()` is a fallback on Android 11+ when screen-share consent is missing. MediaProjection is used because it can deliver a few frames per second; `takeScreenshot()` is rate-limited and too slow for live cover.

Overlay: **TYPE_ACCESSIBILITY_OVERLAY** when the Smart censor accessibility service is on. That does not need “display over other apps”. The overlay window is marked `FLAG_SECURE` so MediaProjection does not capture the covers (that would blur the blur). If accessibility is off, the app can fall back to `SYSTEM_ALERT_WINDOW`.

The scanner tiles each frame, classifies tiles with the bundled MIT MobileNet TFLite model, and draws a blur box on hot tiles. A static screen is hashed and skipped to save battery. Target is about 3 frames per second while the picture is changing.

A persistent notification stays up while the service runs. Pause is on that notification.

### Permissions, in order

1. Notifications — persistent status and Pause
2. Accessibility — turn on **UBETRA Smart censor**
3. Screen capture — Android’s MediaProjection consent
4. Display over other apps — only if the accessibility overlay is unavailable

### Limits

- Apps that set `FLAG_SECURE` (many banking apps, some video players, the recents screen on some phones) capture as black. Those frames are skipped.
- Android’s own screenshot UI and some OEM privacy screens can also block capture.
- The classifier can miss small or partial content and can cover some safe images.
- Phone-wide censor needs the Android APK. The browser PWA can only censor UBETRA video and Instructor.
- This APK is sideloaded. Play’s accessibility declaration is not part of this install path.
