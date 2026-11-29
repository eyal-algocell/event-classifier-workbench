# ECW release checklist

The requirements that no automated test can decide (spec §14.8, §13, §15). Each section
gives the procedure, the pass criterion and a sign-off line. A release ships only when
every section is signed off; `scripts/check_traceability.py` checks that every `manual`
row of the traceability matrix points at an anchor here.

Release: ______________  Build (wheel SHA-256): ______________  Date: __________

Before starting: the automated gates are green on the release commit (`nox -s lint types
fast frontend report e2e security clean_install` on Windows and Linux, and the last
nightly), and `uv run python scripts/check_traceability.py --release` reports 0 problems.

---

<a id="usability-sessions"></a>
## 1. Moderated usability sessions (REQ-14.1-10, REQ-14.8-01, REQ-14.8-02)

**Participants.** Five engineers who have not used ECW, working in the target role
(classifier or ADAS event analysis). None of them took part in an earlier round.

**Procedure.**
1. Install the release wheel on a clean machine (see the clean-install job) and start
   `ecw serve`. Use a fresh `ECW_HOME`, so the first-launch offer appears.
2. Read the participant the one-line brief: "This tool helps you choose a threshold for
   an event classifier. Please take the walkthrough it offers." Then stay silent except
   to answer questions about the task itself (not about the tool).
3. The participant completes T1–T5. Record the start and end time of each tutorial, and
   every intervention (any help beyond the brief).
4. Then the D17 task: "Load D17 (Home → Try a synthetic dataset), choose a threshold
   that keeps false alarms at or below 1%, and export an HTML report." Record the time
   from loading to the exported report, and whether the report's operating point uses the
   target-FPR criterion with α = 0.01.

**Pass criteria.**
- REQ-14.8-01: all five complete T1–T5 with no intervention.
- REQ-14.8-02: at least four of five produce the D17 report with a target-FPR threshold
  in under 30 minutes.

| # | T1–T5 done unaided (Y/N) | Interventions | D17 report time | Target-FPR criterion (Y/N) |
| --- | --- | --- | --- | --- |
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |
| 4 | | | | |
| 5 | | | | |

Moderator: ______________  Sign-off: ______________

---

<a id="core-path-time"></a>
## 2. Core-path time (REQ-13-01)

From the session records in section 1, the time each participant took for T1–T5 together.

**Pass criterion.** The median is about 45 minutes: between 35 and 60 minutes. A
median outside that range is a finding to fix (tutorial length or difficulty) before
release.

Times (min): ___ ___ ___ ___ ___  Median: ____  Sign-off: ______________

---

<a id="sus"></a>
## 3. System Usability Scale (REQ-14.8-03)

**Procedure.** Right after the D17 task, each participant fills in the ten standard SUS
statements (Brooke, 1996), each on a scale of 1 (strongly disagree) to 5 (strongly agree):

1. I think that I would like to use this system frequently.
2. I found the system unnecessarily complex.
3. I thought the system was easy to use.
4. I think that I would need the support of a technical person to be able to use this system.
5. I found the various functions in this system were well integrated.
6. I thought there was too much inconsistency in this system.
7. I would imagine that most people would learn to use this system very quickly.
8. I found the system very cumbersome to use.
9. I felt very confident using the system.
10. I needed to learn a lot of things before I could get going with this system.

**Scoring.** For odd items, score − 1; for even items, 5 − score. Sum the ten and
multiply by 2.5 (0–100).

**Pass criterion.** The mean SUS score of the five participants is at least 75.

Scores: ___ ___ ___ ___ ___  Mean: ____  Sign-off: ______________

---

<a id="comprehension-rubric"></a>
## 4. Comprehension after T1–T3 (REQ-14.8-04)

**Procedure.** After T3 (before T4), ask each participant, without the app in view:
1. "What does TPR mean?"
2. "What does FPR mean?"
3. "What does precision mean, and why can it be low even when TPR is high?"

**Rubric.** Each answer is correct when it contains the element below, in any words.

| Concept | Correct answer contains |
| --- | --- |
| TPR | The share of *true* events that the rule catches (calls true). |
| FPR | The share of *false* events that the rule wrongly flags as true. |
| Precision | The share of the rule's *alarms* (events called true) that are real; it is low when false events greatly outnumber true ones, because even a small FPR then produces many false alarms. |

**Pass criterion.** At least four of five participants answer all three correctly.

| # | TPR | FPR | Precision | All three |
| --- | --- | --- | --- | --- |
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |
| 4 | | | | |
| 5 | | | | |

Scorer: ______________  Sign-off: ______________

---

<a id="browsers"></a>
## 5. Browser smoke test (REQ-15-09)

**Procedure.** On Windows, with the release wheel installed, open `http://127.0.0.1:8765`
in each browser below and do: load D17, map, open the profile, move the threshold, confirm
a split, fit a logistic regression, evaluate on Test, export HTML and PDF, start and pause
the walkthrough, and switch to the dark theme and back.

**Pass criterion.** Every step works and looks right, with no console errors.

| Browser | Version | Result | Tester |
| --- | --- | --- | --- |
| Chrome (latest) | | | |
| Chrome (latest − 1) | | | |
| Edge (latest) | | | |
| Edge (latest − 1) | | | |

Sign-off: ______________

---

<a id="macos"></a>
## 6. macOS, best effort (REQ-15-09)

**Procedure.** The section 5 smoke test on macOS with Chrome. Failures are recorded as
known issues in the release notes; they do not block a release.

Result: ______________  Tester: ______________

---

<a id="screenshot-review"></a>
## 7. Screenshot review (spec §10, §14.6)

**Procedure.** Review every screenshot the release's e2e run wrote under
`tests/e2e/screenshots/`: every screen in its empty, loading, error and filled states,
light and dark, guided and expert, the walkthrough overlay and the report preview.
Compare with the previous release's set for unintended changes.

**Pass criterion.** No clipped or overlapping text, no missing values, no state that
contradicts the data, and every difference from the previous release is intended.

Reviewer: ______________  Sign-off: ______________
