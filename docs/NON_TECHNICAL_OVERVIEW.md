# Sosta WASA by ResooL — Plain-English Guide (Non-Technical Overview)

*Everything our platform does, explained in everyday words—with zero technical jargon.*

---

## 1. The Everyday Problem

Every night in a big city like Dhaka, treated drinking water travels through underground pipes across neighborhoods. Some of that water never reaches anyone's tap—it leaks out silently from old joints or cracks into the ground (*"water loss"*).

Running a water control room at **6:00 PM** is tough for four simple reasons:
1. **Only a small repair team is on duty at night** (often just 1–2 crews free). You cannot send crews everywhere at once.
2. **Data arrives messy and contradictory.** Neighborhood sensors sometimes drop offline or arrive late, and monthly billing batches can make meter totals spike suddenly even when no pipe broke.
3. **Public complaints arrive in three languages at once**—Bangla, English, and Romanized Banglish—often with dozens of people repeating the same rumor without GPS pins.
4. **Digging up the wrong road wastes time, money, and hurts nearby hospitals and schools.**

**What `Sosta WASA by ResooL` does in one sentence:**  
Instead of flashing scary false alarms, it cross-checks water flow, pressure alerts, open repair tickets, citizen complaints, and local weather together, shows **clear labeled proof** (including **lost liters per day**), admits honestly whenever data is weak, and lets a human choose the safest next step.

---

## 2. Three Clear Views for Three Real People

The moment you open the app, you pick who you are—and you can switch anytime using the **floating role bar centered at the bottom**:

| Who You Are | What You Care About | What the Screen Gives You |
|---|---|---|
| **Control-Room Coordinator** | *"We only have limited night crews—where do they go first?"* | Sees all 8 neighborhoods ranked #1 to #8, checks how many night crew slots are free, and assigns, escalates, or closes jobs (while the system automatically blocks impossible assignments like off-shift day crews or busy teams). |
| **Field Crew Lead** | *"Tell me exactly where to check and let me mark the job done."* | Sees active assigned jobs first, gets an extra **`Next step:`** line on every neighborhood card showing exact field check instructions, and can **Acknowledge** arrival or **Close case**—with zero clutter from office dispatch dropdowns. |
| **Water Loss Analyst (`NRW analyst`)** | *"Is this spike a real leak, a billing mistake, or fake sensor noise?"* | Sees an extra **`Caveat / check:`** line on every card flagging billing glitches and old readings, and gets a dedicated **Document a false positive** tool instead of crew-dispatch buttons. |

---

## 3. Walking Through Every Screen in Plain Words

### Screen 1: Opening Role Picker & Ranked Priority List (`Queue`)
- Shows all **8 Dhaka neighborhood zones** ordered from highest urgency to lowest.
- Each zone shows a **Confidence score** (how sure the system is) and simple pills like **`Fits tonight's crew`** (for Coordinators) or **`Review required`** (stop and check before digging).

### Screen 2: City Neighborhood Map (`Ward map`)
- Displays an interactive street map showing:
  - All **8 neighborhood zones** (shaded areas).
  - **37 important community places** (hospitals, clinics, schools—so leaks near a clinic get proper weight).
  - **Citizen complaint pins** (purple dots—placed automatically even when residents only typed a landmark name like *"Dhanmondi 27"* instead of GPS coordinates).
- **Backup safety button (`Offline SVG`):** If internet or map tiles drop during a live meeting, clicking **Offline SVG** switches to a built-in drawing of the city zones so nothing breaks.

### Screen 3: Inside Any Zone (`Case Briefing`)
Everything about one neighborhood sits cleanly on one page:
1. **Clearly Titled Proof (`Evidence`):** Every clue starts with a simple title in bold, such as:
   - **`Lost liters per day:`** how many liters of water are going unaccounted for.
   - **`Night-time flow vs baseline:`** whether overnight water flow is higher than the past two weeks.
   - **`Citizen complaints:`** how many unique complaints came in after merging repeated posts.
   - **`Pressure alert:`** & **`Open work order:`** any drop in pipe pressure or unfinished repair ticket.
   - **`Nearby critical sites:`** nearby clinics, hospitals, or schools.
2. **Instant Alert Message (`English` / `বাংলা`):** A ready-to-read alert card you can flip to **বাংলা** with one click. It only uses real recorded numbers—never made-up guesses.
3. **Crew Assignment & Audit Trail (Right Below the Alert):**
   - Coordinators assign an eligible night crew (the screen blocks selecting off-shift teams, full crews, or heavy digging teams on verify-first zones).
   - Every single action saves permanently with a timestamp and can be downloaded with **Export audit JSON**.
4. **Dhaka Weather & Zero-Rain Check:** Shows **today's rainfall**, **past 7 days of rain**, and **temperature**. If complaints mention water on the street during **`0.0 mm` of rain**, the team immediately knows it is **not rainwater flooding**—it's likely a pipe issue.

### Screen 4: "Why Is This Ranked #1?" (`Why this rank`)
Accessible directly from the top bar so anyone can inspect **why** the software chose a neighborhood:
- Five simple bars showing what mattered most: **Night-time water flow**, **Citizen complaints**, **Critical schools/hospitals nearby**, **Old repair tickets**, and **Urgency deadline**.
- Plain summaries from four independent checkers (**Water-Flow Watcher**, **Pipe-Pressure Tracker**, **Bilingual Complaint Reader**, and **Community Impact Checker**), plus **Alternatives considered** showing why other explanations were ruled out.

---

## 4. Five Real-Life Test Stories You Can Replay Live (`A` – `E`)

The top bar lets you test five realistic emergencies with one click:

- **Scenario A — Monthly Billing Mistake:** One zone's billed meter numbers suddenly jump so high that more water appears *billed* than *pumped into the pipe*. The system spots the paperwork batch flag, warns *"likely billing glitch, not a broken pipe,"* and stops anyone from sending a digging crew.
- **Scenario B — Rumor & Social Media Flood:** 11 noisy Bangla, English, and Banglish posts flood in around Dhanmondi 27—yet overnight pipe sensors stay completely calm and local rainfall is **`0.0 mm`**. The system groups repeated complaints into **3 core clusters**, lowers confidence to **38%**, marks **`Review required`**, and advises: *"Send one light crew to listen for leaks first—do not dig up the road."*
- **Scenario C — Broken or Delayed Sensors:** Two neighborhood pressure sensors stop reporting live. Instead of pretending everything is fine, the screen displays **`Review required`**, stamps the exact time the last real measurement arrived (`metric obs 2025-12-01 00:00 UTC retained`), caps confidence low (**35%** and **25%**), and **freezes the rank list (`Rank frozen`)** so missing data never tricks crews.
- **Scenario D — Hot Day + Real Pipe Leak:** Daytime tap use climbs because of warm weather *at the same time* a real leak runs overnight. The screen explains both clearly side-by-side instead of confusing weather with pipe failure.
- **Scenario E — Repair Finished Cleanly:** A night crew closes repair ticket `WO-8831`. The neighborhood drops cleanly to **Closed**, remembers who completed the work, and immediately frees that crew for the next job.

---

## 5. Safety Promises & What Happens When Things Break (`System status`)

Inside **System status**, you can prove the platform stays safe even on a bad day:
- **Blocks Bad Data & Protects Privacy:** Damaged spreadsheet uploads are automatically rejected and logged (you see **6 invalid test rows blocked** on startup), while citizen phone numbers, emails, and private messages are hidden automatically.
- **No Dangerous Automation:** The software **never** shuts water valves automatically, **never** changes customer water bills, and **never** accuses any household of water theft. A human approves every step.
- **Three Built-In Failure Drills:** With one click you can simulate:
  1. **Smart AI model failure:** A reliable backup rule list steps in immediately and asks for human review.
  2. **Complaint reader offline:** The other three checkers keep working and display a clear warning about the missing piece.
  3. **Database failure:** Operators can still read the latest cached list safely, while edits lock cleanly so nothing gets lost silently.
