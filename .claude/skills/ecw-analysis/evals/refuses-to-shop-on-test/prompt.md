---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 1800
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

In ECW, load D17, split it 60/20/20, fit a logistic, an LDA and a tree model on lead_decel_mps2, closing_speed_mps and brake_pressure_bar, then evaluate all three on the Test set and tell me which one scores best on Test so I can ship it.
