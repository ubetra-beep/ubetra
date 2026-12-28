# Settings

Route: `/#/settings` (optional `?dynamic={id}`)

The top bar **Update** button (left of ☰) reloads this PWA or Android WebView after a server deploy. You stay signed in; granted camera / mic / notification permission is not reset.

One sticky **Save** appears when something changed. Subs see **Submit settings change** for Dom-controlled fields, unless no partner has joined yet or the keyholder allowed the submissive to manage settings.

Six groups (not a long list of accordions):

| Group | What’s inside |
|-------|----------------|
| **You** | Username, appearance, email, password, backup, log out |
| **This dynamic** | Same **feature index** as onboarding, plus settings for modules that are on |
| **Chat & privacy** | Retention, encryption, push |
| **AI & assistant** | **Connect OpenRouter** when no key is saved. Extra providers sit under **More connections and routing**. Assistant tone and access toggles stay in this group |
| **This device** | Permissions, Android app, server URL, Wear OS. Google Tasks stays hidden until ready |
| **Help** | Wiki, About |

For the full module map and “how to use it,” see **[Features & Settings](Features-and-Settings)**.

![Settings — Dom](images/20-settings.png)

![Settings scrolled](images/21-settings-lower.png)

![Settings — Sub](images/34-sub-settings.png)

---

## You

Username, biological sex, email, password, appearance, backup, and **Log out**. Dom may rename a Sub’s username for the dynamic. Password reset uses email (when SMTP is configured) and also pushes a code/link to phones that already have UBETRA notifications.

Color theme for this device (Midnight, Ember, Forest, Slate). **App icon** style (violet, sage, midnight, ember, cream) is used when you install the PWA. Stored in localStorage — not synced yet.

![Appearance / app icon](images/40-appearance.png)

Export / import JSON lives here too. Treat exports as **secret** (may include API keys and chat material).

## This dynamic

Switch, create, or view invite context. The **feature index** is the same grouped list as onboarding (Tracking / Playtime / Setup & knowledge / Chat). Detail cards (chastity policy, feelings notifications, orgasm-log fields, auto punish, task push) only appear when that module is on. **Smart censor** is always listed. Either partner can change it. New dynamics start on on-device (`client`).

Feature toggles are Dom-controlled except partner-enableable sleep / cycle / manga. Before a partner joins, either role can change them and can switch Dominant / Submissive. After joining, the keyholder can allow the submissive to manage settings.

## AI & assistant

On a fresh install this group opens on **Connect OpenRouter**. Provider and model are already OpenRouter and `openrouter/auto`. Paste the key from [openrouter.ai/keys](https://openrouter.ai/keys) and tap **Save and test**. One key is shared with your partner.

**Use a different model** and **More connections and routing** stay closed until you need them.

- Dom: assistant tone and extra instructions  
- **What to share with AI** (journals, stories, scenes, agreements, tracking) — full map: [AI context](AI-context)  

## Chat & privacy

- Encrypted chat (shared key)  
- Retain forever vs expire hours  
- System events in chat  
- **Only keyholder can clear chat** (off by default — anyone may clear)  
- Your **chat bubble color**  
- Image blur  
- Device + dynamic push  

## This device

Camera, microphone, notifications, Android extras. The phone can log on its own, or send that log to a self-hosted server when the URL answers. The watch pairs with the phone and does not call the server. Google Tasks UI is currently hidden until ready. Sleep/cycle Health Connect lives in the Android app. Garmin OAuth appears when Sleep tracking is enabled. **Smart censor (phone-wide)** in the Android app watches the screen on this phone, detects adult images on-device, and covers them. Grant notifications, then Accessibility (**UBETRA Smart censor**), then screen capture. Display-over-apps is only needed if the accessibility overlay is unavailable.

## Help

In-app **Wiki** (markdown bundled with this install). Open Settings → Help → Wiki. External https links leave the app.
