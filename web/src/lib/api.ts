// Typed client for the Psychology Agent backend.
// Everything goes through the backend (auth + DB + in-process multi-agent brain).

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
const WS_BASE = API_BASE.replace(/^http/, 'ws');
const TOKEN_KEY = 'pa_token';
const USER_KEY = 'pa_user';

// ---------------------------------------------------------------- types
export type Role = 'user' | 'professional' | 'admin';

export interface User {
  id: string;
  username: string;
  display_name?: string | null;
  email?: string | null;
  is_anonymous: boolean;
  is_professional: boolean;
  role: Role;
  is_verified: boolean;
  created_at?: string;
}

export interface TraceStep {
  agent: string;
  model: string;
  key_index: number;
  latency_ms: number;
  ok: boolean;
  note?: string;
}
export interface Trace {
  total_ms: number;
  llm_calls: number;
  agents: string[];
  models: string[];
  steps: TraceStep[];
  events: { agent: string; detail: string }[];
  // How each stage resolved (critic: approved | revised | skipped | timeout ...).
  stages?: Record<string, string>;
}

// Live per-agent status pushed over the chat socket while a turn runs.
export type LiveStages = Record<string, string>;

export interface SuggestedSkill { id: string; module_id: string; title: string }

export interface ChatReply {
  session_id: string;
  response: string | null;
  mood?: string;
  crisis_level?: string;
  intent?: string;
  triage_action?: string;
  triage_rationale?: string;
  triage_confidence?: number;
  guard_category?: string;
  requires_human?: boolean;
  should_escalate?: boolean;
  is_sarcastic?: boolean;
  clinical_categories?: string[];
  suggested_skill?: SuggestedSkill | null;
  message_id?: string;
  orchestration?: Trace;
  human_controlled?: boolean;
  notice?: string;
}

export interface MoodPoint { mood: string; valence: number; at: string }
export interface Profile {
  id?: string;
  user_id: string;
  rolling_summary: string;
  current_risk: string;
  mood_trend: MoodPoint[];
  issue_categories: string[];
  sensitive_categories?: string[];
  key_facts: string[];
  turn_count: number;
  region?: string | null;
  updated_at?: string;
  screener_history?: ScreenerResult[];
  safety_plan?: SafetyPlan | null;
}

export interface Consent {
  id: string;
  owner_user_id: string;
  professional_id: string;
  professional_name?: string | null;
  scope: string[];
  source: string;
  expires_at?: string | null;
}

export interface Escalation {
  id: string;
  session_id: string;
  user_id: string;
  reason: string;
  status: 'open' | 'claimed' | 'closed' | 'expired' | 'dismissed';
  // low: first mention of suicidal thoughts · medium: second · high: escalated
  priority?: 'low' | 'medium' | 'high';
  mention_count?: number;
  brief?: string;  // clinician-facing referral summary (markdown)
  claimed_by?: string | null;
  created_at: string;
  claimed_at?: string | null;
  closed_at?: string | null;
  // Acknowledgement ladder (guaranteed handoff)
  acked_at?: string | null;
  acked_by?: string | null;
  ladder_step?: number;
  ladder_started_at?: string | null;
  fallback_shown_at?: string | null;
  sla_breached?: boolean;
}
/** A risk sign with the member's own words; sent only to the clinician who claimed the chat. */
export interface RiskSign { sign: string; quote: string; when: string; at: string }
/** 'auto' = never set: on call only while the dashboard is open. */
export type Availability = 'available' | 'busy' | 'away' | 'auto';

export interface Client {
  user_id: string;
  display_name?: string;
  username?: string;
  is_anonymous?: boolean;
  escalated: boolean;
  claimed_by_me: boolean;
  profile_access: boolean;
  transcript_access: boolean;
}

// ---------------------------------------------------------------- token/user storage
// localStorage can throw (Safari private mode, blocked site data): never let that crash a page.
function store(): Storage | null {
  if (typeof window === 'undefined') return null;
  try { return window.localStorage; } catch { return null; }
}
export function getToken(): string | null {
  try { return store()?.getItem(TOKEN_KEY) ?? null; } catch { return null; }
}
export function setToken(t: string) { try { store()?.setItem(TOKEN_KEY, t); } catch { /* this visit only */ } }
export function clearToken() {
  try { store()?.removeItem(TOKEN_KEY); store()?.removeItem(USER_KEY); } catch { /* nothing stored */ }
}
export function getStoredUser(): User | null {
  try {
    const raw = store()?.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as User) : null;
  } catch { return null; }
}
export function setStoredUser(u: User) { try { store()?.setItem(USER_KEY, JSON.stringify(u)); } catch { /* this visit only */ } }

// ---------------------------------------------------------------- core request
// The API runs on Render's free tier: after ~15 min idle it cold-starts (30-60 s), and right
// after a deploy its gateway answers 502/503 for a bit. Then WAKING_EVENT (detail: true/false)
// fires so the app can say so calmly instead of looking frozen. A slow reply from a server
// that answered recently is just a slow reply (LLM work), not a cold start.
export const WAKING_EVENT = 'pa:waking';
const SLOW_MS = 4000;
const IDLE_MS = 10 * 60_000;
const RETRY_FOR_MS = 70_000;
const GATEWAY = new Set([502, 503, 504]);
export const OFFLINE_MESSAGE = 'We couldn’t reach Aria’s server. Check your connection and try again.';
export const SERVER_MESSAGE = 'Aria’s server is having a moment. Please try again shortly.';

let slowCount = 0;
// Once one request has waited out the whole retry window, the server is down rather than
// waking: later requests fail fast (one try) instead of stacking another minute each.
let gaveUpAt = 0;
let lastOkAt = 0;
function markSlow(delta: 1 | -1) {
  const was = slowCount > 0;
  slowCount = Math.max(0, slowCount + delta);
  if (typeof window !== 'undefined' && was !== slowCount > 0) {
    window.dispatchEvent(new CustomEvent(WAKING_EVENT, { detail: slowCount > 0 }));
  }
}
const sleep = (ms: number) => new Promise(r => setTimeout(r, ms));

interface Opts {
  method?: string; body?: unknown; auth?: boolean; headers?: Record<string, string>;
  /** Safe to repeat if the server was unreachable (GETs always are). Never set on writes that create data. */
  retry?: boolean;
}

async function request<T>(path: string, opts: Opts = {}): Promise<T> {
  const { method = 'GET', body, auth = true, headers = {} } = opts;
  const h: Record<string, string> = { 'Content-Type': 'application/json', ...headers };
  if (auth) {
    const token = getToken();
    if (token) h.Authorization = `Bearer ${token}`;
  }
  // Only repeat requests that can't duplicate data: a chat send, booking or save that
  // reached the server must never be sent twice.
  const repeatable = (method === 'GET' || !!opts.retry) && Date.now() - gaveUpAt > 30_000;
  const deadline = Date.now() + RETRY_FOR_MS;
  let slow = false;
  const slowOn = () => { if (!slow) { slow = true; markSlow(1); } };
  const timer = Date.now() - lastOkAt > IDLE_MS ? setTimeout(slowOn, SLOW_MS) : undefined;
  try {
    for (let attempt = 1; ; attempt++) {
      let res: Response;
      try {
        res = await fetch(`${API_BASE}${path}`, {
          method, headers: h, body: body !== undefined ? JSON.stringify(body) : undefined,
        });
      } catch {
        // Offline, DNS, CORS-on-error or a dropped connection: no response at all.
        if (typeof navigator !== 'undefined' && navigator.onLine === false) throw new ApiError(OFFLINE_MESSAGE, 0);
        if (repeatable && Date.now() < deadline) { slowOn(); await sleep(Math.min(1500 * attempt, 5000)); continue; }
        if (repeatable) gaveUpAt = Date.now();
        throw new ApiError(OFFLINE_MESSAGE, 0);
      }
      gaveUpAt = 0;
      // A JSON 5xx came from the app itself (awake, e.g. LLM keys busy): don't wait it out.
      const fromGateway = GATEWAY.has(res.status) && !(res.headers.get('content-type') || '').includes('application/json');
      if (!fromGateway) lastOkAt = Date.now();
      if (fromGateway && repeatable && Date.now() < deadline) {
        slowOn(); await sleep(Math.min(1500 * attempt, 5000)); continue;
      }
      if (!res.ok) {
        if (res.status === 401 && auth && h.Authorization) {
          logout();
          if (typeof window !== 'undefined') window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
        }
        let detail = '';
        try {
          const j = await res.json();
          // FastAPI 422s send detail as [{msg, ...}] — never show "[object Object]".
          detail = Array.isArray(j.detail) ? j.detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join('; ') : (typeof j.detail === 'string' ? j.detail : '');
        } catch { /* Render's gateway pages are HTML */ }
        if (!detail) detail = res.status >= 500 ? SERVER_MESSAGE : res.status === 401 ? 'Your session has ended. Please sign in again.' : `Request failed (${res.status})`;
        throw new ApiError(detail, res.status);
      }
      if (res.status === 204) return undefined as T;
      return (await res.json()) as T;
    }
  } finally {
    clearTimeout(timer);
    if (slow) markSlow(-1);
  }
}

export const UNAUTHORIZED_EVENT = 'pa:unauthorized';

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) { super(message); this.status = status; }
}

// ---------------------------------------------------------------- auth
interface TokenResponse { access_token: string; user: User }

export async function register(p: { username: string; password: string; email?: string; role: 'user' | 'professional' }): Promise<User> {
  const data = await request<TokenResponse>('/api/v1/auth/register', { method: 'POST', auth: false, body: p });
  setToken(data.access_token); setStoredUser(data.user); return data.user;
}
export async function login(p: { username: string; password: string }): Promise<User> {
  // Logging in twice is harmless, so it rides out a cold start like a GET.
  const data = await request<TokenResponse>('/api/v1/auth/login', { method: 'POST', auth: false, body: p, retry: true });
  setToken(data.access_token); setStoredUser(data.user); return data.user;
}
export async function loginAnonymous(displayName = 'Guest'): Promise<User> {
  // A repeat only risks a spare empty guest, and this is a first visitor's very first call.
  const data = await request<TokenResponse>('/api/v1/auth/anonymous', { method: 'POST', auth: false, body: { display_name: displayName }, retry: true });
  setToken(data.access_token); setStoredUser(data.user); return data.user;
}
export async function fetchMe(): Promise<User> {
  const u = await request<User>('/api/v1/users/me');
  setStoredUser(u); return u;
}
export function deleteMyAccount(): Promise<{ deleted: boolean; counts: Record<string, number> }> {
  return request('/api/v1/users/me', { method: 'DELETE' });
}
export function logout() { clearToken(); }

// ---------------------------------------------------------------- chat
export async function createSession(): Promise<{ session_id: string }> {
  return request('/api/v1/chat/sessions', { method: 'POST', body: {} });
}
export async function getGreeting(): Promise<{ greeting: string; returning: boolean }> {
  return request('/api/v1/chat/greeting');
}
export async function sendChatMessage(content: string, sessionId: string | null): Promise<ChatReply> {
  return request('/api/v1/chat/message', { method: 'POST', body: { content, session_id: sessionId } });
}
export interface ChatSummary {
  session_id: string;
  human_controlled?: boolean;
  crisis_detected?: boolean;
  escalated_to_professional?: boolean;
  message_count: number;
  title?: string | null;
  last_preview?: string | null;
  created_at: string;
  updated_at: string;
}
/** Newest chats first. nonEmpty: only chats with messages, by latest activity ("Your chats"). */
export async function listSessions(limit = 1, nonEmpty = false): Promise<ChatSummary[]> {
  return request(`/api/v1/chat/sessions?limit=${limit}${nonEmpty ? '&non_empty=true' : ''}`);
}
/** Rename one of your chats (a manual title is never auto-replaced). */
export async function renameChat(sessionId: string, title: string): Promise<{ session_id: string; title: string }> {
  return request(`/api/v1/chat/sessions/${encodeURIComponent(sessionId)}`, { method: 'PATCH', body: { title } });
}
/** Delete one of your chats and its messages (refused while a counsellor is involved). */
export async function deleteChat(sessionId: string): Promise<{ deleted: boolean }> {
  return request(`/api/v1/chat/sessions/${encodeURIComponent(sessionId)}`, { method: 'DELETE' });
}
export async function getHistory(sessionId: string): Promise<{ session: Partial<ChatSummary> | null; messages: ChatMessage[] }> {
  return request(`/api/v1/chat/sessions/${sessionId}/history`);
}
export interface ChatMessage {
  id: string;
  session_id: string;
  sender_type: 'user' | 'agent' | 'professional';
  content: string;
  metadata?: Record<string, unknown> | null;
  created_at: string;
}
// WebSockets can't send headers: trade the JWT (in a header) for a 60s single-use
// ticket, so the token itself never appears in a URL / server log.
async function wsTicket(): Promise<string> {
  return (await request<{ ticket: string }>('/api/v1/auth/ws-ticket', { method: 'POST' })).ticket;
}
export async function chatWsUrl(sessionId: string): Promise<string> {
  return `${WS_BASE}/api/v1/chat/ws/${sessionId}?ticket=${encodeURIComponent(await wsTicket())}`;
}

// ---------------------------------------------------------------- profile + consent
export interface MoodLog { id: string; mood: string; valence: number; note: string; at: string }
export type HandoffState = 'alerted' | 'acknowledged' | 'joined' | 'fallback';
export interface HandoffStatus {
  escalation_id: string; session_id?: string; state: HandoffState; counsellor_name?: string | null;
  region: string; emergency: string; resources: { name: string; contact: string }[];
}
/** The member's live crisis handoff (or null): powers the warm-wait strip and helpline fallback. */
export function getHandoffStatus(): Promise<HandoffStatus | null> { return request('/api/v1/chat/handoff-status'); }

export function getMyProfile(): Promise<Profile> { return request('/api/v1/profile/me'); }
export function logMood(mood: string, note = ''): Promise<MoodLog> { return request('/api/v1/profile/mood', { method: 'POST', body: { mood, note } }); }
export function getMoodJournal(): Promise<MoodLog[]> { return request('/api/v1/profile/mood'); }
export function getRegions(): Promise<{ regions: string[]; default: string }> { return request('/api/v1/profile/regions'); }
export function setRegion(region: string): Promise<Profile> { return request('/api/v1/profile/me/region', { method: 'PUT', body: { region } }); }
export function listMyConsents(): Promise<Consent[]> { return request('/api/v1/consent/mine'); }
export function grantConsent(p: { professional_id: string; scope?: string[]; ttl_hours?: number }): Promise<Consent> {
  return request('/api/v1/consent/grant', { method: 'POST', body: p });
}
export function revokeConsent(id: string): Promise<unknown> { return request(`/api/v1/consent/${id}/revoke`, { method: 'POST', body: {} }); }
export function createShareToken(p: { scope?: string[]; ttl_hours?: number }): Promise<{ token: string; scope: string[]; expires_at: string }> {
  return request('/api/v1/consent/share-token', { method: 'POST', body: p });
}
export function getAccessLogs(): Promise<Array<{ accessor_role: string; accessor_name?: string | null; resource: string; at: string }>> {
  return request('/api/v1/consent/access-logs');
}
export function redeemShareToken(token: string): Promise<Consent> {
  return request('/api/v1/consent/redeem', { method: 'POST', body: { token } });
}

// ---------------------------------------------------------------- professionals
/** The live queue, or with 'closed' the sessions you handed back (latest first). */
export function getEscalations(status?: 'closed'): Promise<Escalation[]> {
  return request(`/api/v1/professionals/escalations${status ? `?status_filter=${status}` : ''}`);
}
export function claimEscalation(id: string): Promise<Escalation> { return request(`/api/v1/professionals/escalations/${id}/claim`, { method: 'POST', body: {} }); }
export function ackEscalation(id: string): Promise<Escalation> { return request(`/api/v1/professionals/escalations/${id}/ack`, { method: 'POST', body: {} }); }
export function getMyAvailability(): Promise<{ availability: Availability }> { return request('/api/v1/professionals/me/availability'); }
export function setMyAvailability(availability: Availability): Promise<{ availability: Availability }> {
  return request('/api/v1/professionals/me/availability', { method: 'PUT', body: { availability } });
}
export function getVapidKey(): Promise<{ key: string | null }> { return request('/api/v1/push/vapid-public-key'); }
export function savePushSubscription(sub: PushSubscriptionJSON): Promise<unknown> {
  return request('/api/v1/push/subscriptions', { method: 'POST', body: sub });
}
/** `token`: the session being signed out (it is cleared locally before this request is sent). */
export function deletePushSubscription(endpoint: string, token: string): Promise<unknown> {
  return request('/api/v1/push/subscriptions', { method: 'DELETE', body: { endpoint }, auth: false, headers: { Authorization: `Bearer ${token}` } });
}
export function closeEscalation(id: string): Promise<Escalation> { return request(`/api/v1/professionals/escalations/${id}/close`, { method: 'POST', body: {} }); }
export function getClients(): Promise<Client[]> { return request('/api/v1/professionals/clients'); }
export function getClientProfile(userId: string): Promise<Profile> { return request(`/api/v1/professionals/clients/${userId}/profile`); }
export function getClientSessions(userId: string): Promise<{ session_id: string; created_at: string; message_count: number }[]> {
  return request(`/api/v1/professionals/clients/${userId}/sessions`);
}
export function getTranscript(sessionId: string): Promise<{ session_id: string; user_id: string; messages: ChatMessage[]; evidence?: RiskSign[] }> {
  return request(`/api/v1/professionals/sessions/${sessionId}/transcript`);
}
export function proSendMessage(sessionId: string, content: string): Promise<unknown> {
  return request(`/api/v1/professionals/sessions/${sessionId}/message`, { method: 'POST', body: { content } });
}
export async function proWsUrl(): Promise<string> {
  return `${WS_BASE}/api/v1/professionals/ws?ticket=${encodeURIComponent(await wsTicket())}`;
}

// ---------------------------------------------------------------- voice calls
export type CallSignalKind = 'ring' | 'accept' | 'decline' | 'offer' | 'answer' | 'ice' | 'hangup';
/** Arrives on the member chat socket / the professional feed as {type: 'call_signal', ...}. */
export interface CallSignal { session_id: string; kind: CallSignalKind; data: unknown; from: 'member' | 'counsellor'; from_name?: string }
export function sendCallSignal(sessionId: string, kind: CallSignalKind, data?: unknown): Promise<{ delivered: boolean }> {
  return request(`/api/v1/calls/${sessionId}/signal`, { method: 'POST', body: { kind, data: data ?? null } });
}
/** A private note for Aria from the counsellor who took this chat. */
export function saveCareNote(sessionId: string, text: string): Promise<{ saved: boolean }> {
  return request(`/api/v1/calls/${sessionId}/notes`, { method: 'POST', body: { text } });
}
export interface CareNote { text: string; at: string; by_name?: string }
/** Notes left on a chat you took (newest first). */
export function getCareNotes(sessionId: string): Promise<CareNote[]> { return request(`/api/v1/calls/${sessionId}/notes`); }
/** Speech to text (Groq Whisper) for a recorded clip. */
export async function transcribeAudio(blob: Blob): Promise<string> {
  const fd = new FormData();
  fd.append('file', blob, blob.type.includes('ogg') ? 'audio.ogg' : 'audio.webm');
  const res = await fetch(`${API_BASE}/api/v1/chat/transcribe`, {
    method: 'POST', headers: { Authorization: `Bearer ${getToken() || ''}` }, body: fd,
  });
  if (!res.ok) throw new ApiError(res.status === 429 ? 'Too many recordings — try again in a moment.' : 'Could not transcribe that note.', res.status);
  return ((await res.json()) as { text?: string }).text?.trim() || '';
}

// ---------------------------------------------------------------- appointments
export interface Clinician { id: string; display_name: string; username: string }
export interface Appointment {
  id: string; user_id: string; professional_id: string; preferred_date: string;
  note: string; status: 'requested' | 'confirmed' | 'declined' | 'cancelled';
  member_name?: string; clinician_name?: string;
  brief?: string;  // clinician-facing referral summary (markdown), written shortly after booking
}
export function listClinicians(): Promise<Clinician[]> { return request('/api/v1/appointments/clinicians'); }
export function bookAppointment(p: { professional_id: string; preferred_date: string; note?: string; session_id?: string }): Promise<Appointment> {
  return request('/api/v1/appointments/', { method: 'POST', body: p });
}
export function myAppointments(): Promise<Appointment[]> { return request('/api/v1/appointments/'); }
export function incomingAppointments(): Promise<Appointment[]> { return request('/api/v1/appointments/incoming'); }
export function decideAppointment(id: string, decision: 'confirm' | 'decline'): Promise<Appointment> {
  return request(`/api/v1/appointments/${id}/${decision}`, { method: 'POST', body: {} });
}
export function cancelAppointment(id: string): Promise<Appointment> { return request(`/api/v1/appointments/${id}/cancel`, { method: 'POST' }); }
export async function downloadAppointmentIcs(id: string): Promise<void> {
  // fetch with the Authorization header — a ?token= URL leaks the JWT into server logs/history.
  let res: Response;
  try { res = await fetch(`${API_BASE}/api/v1/appointments/${id}/ics`, { headers: { Authorization: `Bearer ${getToken() || ''}` } }); }
  catch { throw new ApiError(OFFLINE_MESSAGE, 0); }
  if (!res.ok) throw new ApiError(res.status >= 500 ? SERVER_MESSAGE : 'Could not download the calendar file.', res.status);
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement('a');
  a.href = url; a.download = `appointment_${id}.ics`; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// ---------------------------------------------------------------- screeners
export interface ScreenerDef {
  id: string; title: string; subtitle: string; intro: string;
  options: { label: string; value: number }[];
  questions: string[];
  max_score: number;
}
export interface ScreenerResult {
  screener: string; title: string; answers: number[]; score: number;
  max_score: number; severity: string; interpretation: string;
  flagged: boolean;
  crisis_resources?: string;
  escalated?: boolean;
  // History fields
  id?: string; user_id?: string; created_at?: string;
}
export function getScreeners(): Promise<{ screeners: ScreenerDef[] }> { return request('/api/v1/screeners'); }
export function submitScreener(screenerId: string, answers: number[]): Promise<ScreenerResult> {
  return request(`/api/v1/screeners/${screenerId}/submit`, { method: 'POST', body: { answers } });
}
export function getScreenerResults(screenerId?: string): Promise<{ results: ScreenerResult[] }> {
  const q = screenerId ? `?screener=${screenerId}` : '';
  return request(`/api/v1/screeners/results${q}`);
}

// ---------------------------------------------------------------- safety plan
export interface SafetyPlanStepTemplate {
  step_number: number; title: string; description: string;
  prompt: string; examples: string[];
}
export interface SafetyPlanStep {
  step_number: number; title: string; items: string[];
}
export interface SafetyPlan {
  id?: string; user_id?: string; steps: SafetyPlanStep[];
  is_active: boolean; version: number;
  created_at?: string; updated_at?: string;
}
export function getSafetyPlanTemplate(): Promise<{ steps: SafetyPlanStepTemplate[] }> {
  return request('/api/v1/safety-plan/template');
}
export function getActiveSafetyPlan(): Promise<{ plan: SafetyPlan | null }> {
  return request('/api/v1/safety-plan');
}
export function saveSafetyPlan(steps: SafetyPlanStep[]): Promise<{ plan: SafetyPlan }> {
  return request('/api/v1/safety-plan', { method: 'POST', body: { steps } });
}
export function getSafetyPlanHistory(): Promise<{ plans: SafetyPlan[] }> {
  return request('/api/v1/safety-plan/history');
}
export function deleteSafetyPlan(): Promise<{ deleted: boolean }> {
  return request('/api/v1/safety-plan', { method: 'DELETE' });
}

// ---------------------------------------------------------------- DBT skills
export interface DbtSkill {
  id: string; title: string; when_to_use: string; duration_minutes: number; steps: string[];
}
export interface DbtModule {
  id: string; title: string; description: string; skills: DbtSkill[];
}
export interface SkillPractice {
  id?: string; user_id?: string; module_id: string; skill_id: string;
  rating?: number | null; message_id?: string | null; completed_at?: string;
}
export function getSkillModules(): Promise<{ modules: DbtModule[] }> {
  return request('/api/v1/skills/modules');
}
export function logSkillPractice(moduleId: string, skillId: string, rating?: number, messageId?: string): Promise<SkillPractice> {
  return request('/api/v1/skills/practice', { method: 'POST', body: { module_id: moduleId, skill_id: skillId, rating, message_id: messageId } });
}
export function getSkillHistory(): Promise<{ practices: SkillPractice[] }> {
  return request('/api/v1/skills/history');
}

// ---------------------------------------------------------------- admin
export interface SystemMetrics {
  users: Record<string, number>;
  sessions: Record<string, number>;
  messages: number;
  escalations: Record<string, number>;
  appointments: Record<string, number>;
  llm_key_pool: { total_keys?: number; available?: number; cooling?: number };
}
export interface HandoffPriorityMetrics {
  count: number; ack_p50_s: number | null; ack_p90_s: number | null; claim_p50_s: number | null; claim_p90_s: number | null;
  within_sla_pct: number | null; fallback_count: number; missed_count: number; dismissed_count: number;
}
export function adminHandoffMetrics(days = 30): Promise<Partial<Record<'high' | 'medium' | 'low', HandoffPriorityMetrics>>> {
  return request(`/api/v1/admin/handoff-metrics?days=${days}`);
}
export function adminOpenEscalations(): Promise<Escalation[]> { return request('/api/v1/admin/escalations/open'); }
export function adminDismissEscalation(id: string, reason: string): Promise<Escalation> {
  return request(`/api/v1/admin/escalations/${id}/dismiss`, { method: 'POST', body: { reason } });
}
export function adminMetrics(): Promise<SystemMetrics> { return request('/api/v1/admin/metrics'); }
export function adminListProfessionals(verified?: boolean): Promise<AdminPro[]> {
  const q = verified === undefined ? '' : `?verified=${verified}`;
  return request(`/api/v1/admin/professionals${q}`);
}
/** A professional as the admin sees it: account + application + submitted proof. */
export interface AdminPro extends User {
  verification_status?: 'pending' | 'approved' | 'rejected' | null;
  rejection_reason?: string | null;
  applied_at?: string | null;
  credential?: CredentialMeta | null;
}
export function adminVerify(userId: string, verify: boolean): Promise<User> {
  return request(`/api/v1/admin/professionals/${userId}/${verify ? 'verify' : 'unverify'}`, { method: 'POST', body: {} });
}
export function adminBootstrap(username: string, secret: string): Promise<User> {
  return request('/api/v1/admin/bootstrap', { method: 'POST', auth: false, body: { username }, headers: { 'X-Bootstrap-Secret': secret } });
}

// ---------------------------------------------------------------- Clinician applications
export interface CredentialMeta {
  filename: string; content_type: string; size: number;
  qualification: string; license_number: string; uploaded_at: string;
}
export interface MyApplication {
  status: 'pending' | 'approved' | 'rejected';
  rejection_reason?: string | null;
  credential: CredentialMeta | null;
}

/** Raw authenticated fetch for multipart uploads and file downloads (request() is JSON-only). */
async function rawFetch(path: string, init: RequestInit): Promise<Response> {
  const token = getToken();
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, { ...init, headers: { ...(init.headers || {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) } });
  } catch {
    throw new ApiError("Couldn't reach the server. Check your connection and try again.", 0);
  }
  if (!res.ok) {
    let detail = '';
    try { const j = await res.json(); detail = typeof j.detail === 'string' ? j.detail : ''; } catch { /* not JSON */ }
    throw new ApiError(detail || (res.status === 413 ? 'That file is too large (5 MB at most).' : `Request failed (${res.status})`), res.status);
  }
  return res;
}

/** Submit (or replace) the certificate an admin reviews before verifying a clinician. */
export async function uploadCredential(file: File, qualification: string, licenseNumber: string): Promise<MyApplication> {
  const form = new FormData();
  form.append('file', file);
  form.append('qualification', qualification);
  form.append('license_number', licenseNumber);
  return (await rawFetch('/api/v1/professionals/me/credential', { method: 'POST', body: form })).json();
}
export function getMyApplication(): Promise<MyApplication> {
  return request('/api/v1/professionals/me/credential');
}
/** Admin: the applicant's certificate as a Blob (shown in a new tab via an object URL). */
export async function getCredentialFile(userId: string): Promise<Blob> {
  return (await rawFetch(`/api/v1/admin/professionals/${encodeURIComponent(userId)}/credential`, { method: 'GET' })).blob();
}
export function rejectProfessional(userId: string, reason: string) {
  return request(`/api/v1/admin/professionals/${encodeURIComponent(userId)}/reject`, { method: 'POST', body: { reason } });
}
/** Changing the password signs out every other device; this one keeps the fresh token. */
export async function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  const res = await rawFetch('/api/v1/auth/change-password', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  });
  setToken((await res.json()).access_token);
}
