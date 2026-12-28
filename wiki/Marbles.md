# Marbles

Optional 90-day marble game. Off until the keyholder turns it on.

Route: `/#/dynamic/{id}/assistant/games/roulette`

Playtime also lists **Marbles** when the game is on. Games hub: `/#/dynamic/{id}/assistant/games`.

![Playtime with Marbles](images/18b-playtime-marbles.png)

![Games hub](images/46-marbles-games-hub.png)

---

## Turn it on

Settings → **This dynamic** → **Marbles** → **Game on**.

The card says **Marbles is on for this dynamic** or **Marbles is off. Pulls and the bag stay quiet.** The switch applies to the whole dynamic.

![Marbles Game on](images/45-marbles-settings.png)

When the game is off, the Marbles screen says **Marbles is off. Turn it on in Settings.**

---

## The bag

A campaign runs **90 days**. The screen shows **Day N of 90** and the days left. Bag updates land on day 30 and day 60.

The starting bag is **4 Ruin**, **2 Denial**, and **1 Orgasm**. Reserve starts at 8 Ruin, 4 Denial, and 2 Orgasm.

| Marble | Color | What a pull means |
|--------|--------|-------------------|
| Ruin | Purple | Stroke, then a ruined finish |
| Denial | Red | Denial ending |
| Orgasm | White | Stroke, then orgasm |

The magnet takes the top row once the marbles settle. **Ruin on top**, **Denial on top**, **Orgasm on top**, and **Shake** change the next pull.

![Marbles bag](images/47-marbles-game.png)

Logged orgasms, ruins, and denials move marbles between the bag and the reserve. An orgasm marble leaves the bag. A denial or ruin marble moves to reserve, then other marbles come back in.

---

## Pulls

The keyholder pulls. **Pull all available** takes the waiting pulls, up to 3 marbles. **Pull Single** takes one. **3 marbles is the max.**

If nothing is banked, the keyholder can still pull after **Has this been earned?**

![Pull buttons](images/47c-marbles-pulls.png)

Held marbles can go back with **Put marbles back**, or be logged with **Log without playing**. Instructor sits on the same screen and uses the pulled marbles as the ending.

The submissive sees the bag and can adjust counts. Pull buttons stay with the keyholder.

![Marbles — submissive](images/49-marbles-sub.png)

---

## Setup on the Marbles screen

**Instructor** and **Bag adjustment** fold open on the Marbles page. `/#/dynamic/{id}/assistant/games/roulette/setup` opens the same page with Instructor expanded.

**Bag adjustment** holds:

- **Add/Remove Tasks that earn Pulls** — each keyholder orgasm, or each completed task (optional tag), can earn a marble pull or add an orgasm marble from reserve
- **Bag** counts
- Reserve counts

Default rules: each keyholder orgasm earns a pull, and each completed task tagged `project` earns a pull.

![Bag adjustment](images/48-marbles-setup.png)

---

## Flow

```mermaid
flowchart TD
  Off[Marbles off by default] --> Toggle[Settings: Game on]
  Toggle --> Bag[90-day bag: 4 ruin, 2 denial, 1 orgasm]
  Bag --> Earn{Pull earned?}
  Earn -->|rule or Has this been earned| Pull[Pull Single or Pull all available]
  Earn -->|not yet| Bag
  Pull --> Hold[Hold up to 3 marbles]
  Hold --> Play[Play Instructor with those endings]
  Hold --> Log[Log without playing]
  Hold --> Back[Put marbles back]
  Play --> Move[Logged orgasm, ruin, or denial moves the bag]
  Log --> Move
  Move --> Bag
```

See also [Playtime](Playtime), [Settings](Settings), and [Workflows](Workflows).
