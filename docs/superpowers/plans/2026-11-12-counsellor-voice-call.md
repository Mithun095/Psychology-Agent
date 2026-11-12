# Counsellor Voice Call Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Once a counsellor has claimed a flagged chat, either side can start a voice call in the browser; afterwards the counsellor leaves a typed or spoken note that Aria reads on later turns.

**Architecture:** Browser-to-browser WebRTC audio. Signaling is one REST endpoint that relays to the other party over the WebSockets both pages already hold (member: `/chat/ws/{session}`, counsellor: `/professionals/ws`). Notes live in a private `care_notes` collection and reach the composer as their own context block.

**Tech Stack:** FastAPI + Motor (existing), Next.js/React (existing), browser `RTCPeerConnection` / `getUserMedia` / `MediaRecorder`, Groq Whisper via the existing `/api/v1/chat/transcribe`. No new dependencies.

**Spec:** the user's request (2026-11-12 conversation): "when it flags something… after the psychologist accepts the chat, there will be an option to call… first integrate normal call… at the end the psychologist can put a voice note or a summary so our chatbot also understands what happened in the call."

## Global Constraints

- Audio only this round; video is a later `video: true` + `<video>` change.
- Only the member of the session and the counsellor currently holding it (`sessions.human_controlled` and `taken_over_by`) may signal.
- STUN `stun:stun.l.google.com:19302` only; no TURN (marked `ponytail:`). A failed connection must say so on screen.
- Voice notes are kept as transcribed text only, never audio.
- Care notes are never shown to the member and never quoted by Aria.
- Commits: one per task on `dev/voice-call`, no AI co-author trailer, `--no-ff` merge to `main`.

## Review Focus

- The claim ends mid-call (hand back, sweeper release, verification revoked): both sides hang up. Test: the member page ends the call on `control: human_controlled=false`, and the server rejects later signals with 409.
- The member calls while the counsellor is looking at the queue: the counsellor still gets the ring for any session they hold, and the alert opens that session.
- ICE candidates arrive before the remote description: they are queued, not dropped.
- Nobody answers: the caller gives up after 45 s with "No answer".
- The member has the chat open in two tabs: the second tab ignores signals once a call is live (ponytail ceiling).

---

### Task 1: Signal relay + care notes (server)

**Files:**
- Create: `server/app/services/calls.py`, `server/app/api/v1/calls.py`
- Modify: `server/app/main.py` (include router at `/api/v1/calls`)
- Test: `server/tests/test_calls.py`

**Interfaces:**
- Produces: `SIGNAL_KINDS = ("ring","accept","decline","offer","answer","ice","hangup")`
- `async relay_signal(user: dict, session_id: str, kind: str, data: dict | None) -> dict` → `{"delivered": bool}`. Pushes `{"type":"call_signal","session_id","kind","data","from": "member"|"counsellor","from_name"}` to the other party. 404 for an unknown session, 409 when no counsellor holds it, 403 for anyone else. On `accept`, writes `consent.log_access(pro_id, "professional", member_id, "voice_call", session_id)`.
- `async save_care_note(pro: dict, session_id: str, text: str) -> dict`: allowed if an escalation for the session has `claimed_by == pro.id` (claimed or closed), otherwise 403. Inserts `{user_id, session_id, by, by_name, text, at}`.
- `async care_notes_context(user_id: str) -> str`: the last 2 notes from 30 days, newest first; "" if there are none.
- HTTP: `POST /api/v1/calls/{session_id}/signal` with body `{kind: Literal[...], data: dict|None}`. The serialized data is capped at 20 000 chars (422 above that). `POST /api/v1/calls/{session_id}/notes` with body `{text: 1..4000}` (verified professional only).

- [ ] Tests: member→pro relayed with `from == "member"`; pro→member relayed; stranger gets 403; unclaimed session gets 409; `accept` writes an access log; a note from the claiming pro is saved and appears in `care_notes_context`; a note from another pro gets 403.
- [ ] Implement, run `pytest tests/test_calls.py`, commit.

### Task 2: Aria reads care notes

**Files:** `server/app/services/brain.py` (`process_message(..., care_notes: str = "")` → `state["care_notes"]`), `server/brain/core/agent.py` (AgentState `care_notes: str`; pass to `compose`), `server/brain/core/responder.py` (`compose(..., care_notes: str = "")` adds a `## Care team notes` block), `server/app/api/v1/chat.py` (both `process_message` call sites pass `await care_notes_context(user_id)`).
- [ ] Test (in `test_calls.py`): `compose(..., care_notes="Counsellor call: agreed to text sister Riya tonight")` puts "Care team notes" and "Riya" into the system prompt, with the instruction not to quote or reveal it.
- [ ] Implement, run the full suite, commit.

### Task 3: Call UI (both pages)

**Files:**
- Create: `web/src/components/Call.tsx` exporting `useCall(sessionId, polite)` and `<CallBar call peer>`
- Modify: `web/src/lib/api.ts` (`sendCallSignal`, `saveCareNote`), `web/src/pages/chat.tsx`, `web/src/pages/pro/index.tsx`

**Interfaces:** `useCall(sessionId: string | null, polite: boolean)` returns `{state: 'idle'|'calling'|'ringing'|'connecting'|'live'|'ended', seconds, muted, error, start(), accept(), decline(), hangup(), toggleMute(), onSignal(kind, data), audioRef}`. The member is `polite` (it yields when both sides ring at once).

- [ ] The member page shows a Call button in the "clinician has joined" banner. `call_signal` events go to `onSignal`, and `control` with `human_controlled=false` hangs up.
- [ ] The counsellor page shows a Call button next to "Hand back to Aria". A `ring` for any session the counsellor holds raises an alert and opens that session. When a call ends, a "Note for Aria" panel opens (textarea, a voice-note record button that uses `/chat/transcribe`, Save).
- [ ] Verify with Playwright (two contexts, fake media): `connectionState === 'connected'` on both sides and a remote audio track; hang up, save a note, hand back; the note is in Mongo; the next Aria turn's composer receives it. Commit, merge, then `docker compose -p psychologyagent up -d --build`.
