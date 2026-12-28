# Features & Settings

This page is the map of **what UBETRA can do** and **where you configure it**. Screenshots use the WikiDom / WikiSub demo.

![Settings — Dom](images/20-settings.png)

![Settings (scrolled)](images/21-settings-lower.png)

---

## Three hubs (bottom nav)

| Hub | Purpose | Typical use |
|-----|---------|-------------|
| **Tracking** | Day-to-day logs and status | History, chastity, orgasm/play log, feelings, sleep, cycle, punishment, journal, vault; Setup / Dynamic at the bottom |
| **Playtime** | Games, AI scenes, tasks | Scene builder, spin the wheel, Instructor, tasks & acts, monthly manga (opt-in), optional [Marbles](Marbles). Keyholder **Assistant Domme** bubble is on every dynamic page when AI is on — [Assistant Domme](Assistant-Domme) |
| **Chat** | Conversation + activity feed | Messages, photos, system logs (lockups, tracking, settings approvals) |

Each hub’s **☰** opens the same **feature index** as onboarding (filtered to that hub). Settings → **This dynamic** has the full index.

---

## Application features (optional modules)

**Always on (core):** Ground rules · Dynamic interview · Kink list · Core knowledge · History

| Feature | Default | How partners use it |
|---------|---------|---------------------|
| Sex & orgasm tracking | On | Log orgasms / no-orgasm play with tags; Dom configures fields/metrics; CSV prior-history import with preview |
| Chastity tracking | On | Lock/unlock, hygiene & sleep breaks, Eventual Release, historical CSV |
| Feelings | On | Wheel check-ins before/after play or end of day |
| Punishment | On | Sub confesses; Dom assigns / resolves |
| Tasks & acts | On | Dom creates tasks; Sub requests tasks; make-up flow; acts after interview |
| Image vault | On | Private copies of chat photos; anyone can delete (logged); images-off chat still links here |
| Journal | On | Private writing; **Use for AI** + **Visible to partner** per entry |
| Playtime / scene workshop | On | AI scenes and spin game (scene builder needs LLM key + interview; tasks and Instructor work without AI) |
| SPTI profile | On | Paste personality results for AI context |
| Context library | On | Files/links tagged for AI |
| Gear | On | Toys / outfits inventory |
| Sleep tracking | **Off** | Collapsible night log; Health Connect on Android (sleep permission only); Garmin / Apple optional |
| Cycle tracking | **Off** | Period flow/symptoms; partner can view; Health Connect menstruation import |
| Monthly manga | **Off** | One comic/month; either partner can enable |
| Marbles | **Off** | Optional 90-day bag game. Settings → This dynamic → **Marbles** → **Game on**. Not part of the feature index. See [Marbles](Marbles) |

Dom-controlled for most toggles; sleep / cycle / manga are partner-enableable. Before a partner joins, either role can change the index.

---

## Settings sections (how to utilize)

Six groups. Old deep links (`?focus=appearance`, `playtime`, `feelings`, `chastity`) still open the right group.

### You
Change username, email, password; appearance (theme + PWA icon); backup; log out. Dom may rename the Sub’s username for the dynamic.

### This dynamic
Pick the active dynamic, then the **feature index** (same as [Onboarding](Onboarding)). Cards for chastity policy, feelings, orgasm-log fields, auto punish, and task push only show when that module is on.

### AI & assistant
Open **LLM API Configuration** (collapsed) for keys and named connections.
- Add **named AI connections** (Gemini, OpenAI, OpenRouter, LM Studio, OpenAI-compatible).
- **Batch test** probes text / NSFW text / image / NSFW image.
- **Advanced AI routing** assigns a connection per tool; red labels mean “needs a service.” Unpaired members can save routing even if they signed up as submissive.
- Dom sets assistant **tone** and extra instructions (Sub requests changes unless the keyholder allowed the submissive to manage settings).
- Uncheck **AI enabled** to hide assist buttons and use the interview as a fill-in table. The keyholder **Assistant Domme** bubble and Chat with Assistant hide when AI is off; they stay if AI is on even without a key.

Use this when Playtime scenes, journal assist, Domme review, Assistant Domme chat, or acts need a model that allows adult content.

### Chat & privacy
| Setting | Default idea | Utilize when… |
|---------|--------------|----------------|
| Encrypted chat (shared key) | Off until you turn on | You want ciphertext at rest; every signed-in device syncs the key |
| Keep forever / server cache hours | Timed cache (~30d) | Multi-device sync vs auto-delete |
| Show activity log in chat | On | You want lockups, tracking, tasks mirrored into Chat |
| Only keyholder can clear chat | **Off** (anyone can clear) | Raise the bar so only Dom clears history |
| Chat bubble color | Per person | Your bubbles in the thread (live + saved) |
| Blur shared images | Device preference | Quick privacy on shared screens |
| Push for this dynamic / this device | On when configured | Partner messages while the app is closed |

Chat **⋯** mirrors many of these for quick changes. **Clear chat…** deletes messages and posts a log line.

### This device
Permissions, Android extras. Google Tasks UI is hidden until ready.

### Help
**Wiki** lives here — in-app markdown for this install. Open Settings → Help → Wiki. Backup/export is under **You**.

---

## Dom-controlled vs request flow

Until a partner joins, the person setting up the dynamic can save these fields and can switch Dominant / Submissive.

After pairing, restricted access is the default. When a Sub changes a Dom-controlled setting, Chat shows a **settings request** for the Dom to approve or deny. Examples: retain history, system events, clear-chat policy, feature toggles, feelings prompt mode, assistant tone. The keyholder can turn on **Allow the submissive to manage settings**.

![Settings — Sub](images/34-sub-settings.png)

![Keyholder settings access](images/43-settings-keyholder-access.png)

---

## Suggested setup order

1. Create/join dynamic ([Onboarding](Onboarding)).
2. Enable the modules you actually use (onboarding Features, or Settings → This dynamic).
3. Both partners: Core knowledge + interview ([Dynamics](Dynamics)).
4. Dom: ground rules; chastity settings; task list.
5. Chat privacy (encryption / logs / clear policy) and push on each phone.
6. Add an AI connection if you want Playtime / journal assist.

See also [Roles & Permissions](Roles-and-Permissions), [Workflows](Workflows), [Feature map](Feature-map), [AI context](AI-context), [Context maps](Context-maps), and [Self-Hosting](Self-Hosting).
