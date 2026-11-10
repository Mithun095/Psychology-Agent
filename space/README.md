---
title: Aria — Mental-Health Support Agent
emoji: 🌿
colorFrom: green
colorTo: blue
sdk: gradio
sdk_version: 6.31.0
app_file: app.py
pinned: false
short_description: Multi-agent mental-health support assistant (research demo)
---

Research demo of **Aria**, a multi-agent (LangGraph + Groq) mental-health support assistant with
a deterministic safety floor and graduated suicidal-ideation escalation.

This Space runs the same brain as the full app, without the database, login or clinician
dashboard. **It is not a care service and no clinician monitors it.** In India call Tele-MANAS
14416 or 112.

Set the `GROQ_API_KEYS` secret (comma-separated) in the Space settings.
