// Lightweight client for the Psychology Agent backend.
// Chat now goes through the backend (auth + DB + multi-agent brain), not the agent directly.

const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
const TOKEN_KEY = 'pa_token';

export interface ChatReply {
    session_id: string;
    response: string;
    mood?: string;
    crisis_level?: string;
    should_escalate?: boolean;
    requires_human?: boolean;
    triage_action?: string;
    intent?: string;
    is_sarcastic?: boolean;
    clinical_categories?: string[];
}

function getToken(): string | null {
    if (typeof window === 'undefined') return null;
    return window.localStorage.getItem(TOKEN_KEY);
}

function setToken(token: string) {
    window.localStorage.setItem(TOKEN_KEY, token);
}

function clearToken() {
    window.localStorage.removeItem(TOKEN_KEY);
}

/** Ensure we have an anonymous account token (created lazily, reused across reloads). */
export async function ensureAnonymousAuth(): Promise<string> {
    const existing = getToken();
    if (existing) return existing;

    const res = await fetch(`${API_BASE}/api/v1/auth/anonymous`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ display_name: 'Guest' }),
    });
    if (!res.ok) throw new Error('Could not start an anonymous session');
    const data = await res.json();
    setToken(data.access_token);
    return data.access_token;
}

async function postMessage(token: string, content: string, sessionId: string | null) {
    return fetch(`${API_BASE}/api/v1/chat/message`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({ content, session_id: sessionId }),
    });
}

/** Send a chat message; transparently (re)creates the anonymous session if needed. */
export async function sendChatMessage(content: string, sessionId: string | null): Promise<ChatReply> {
    let token = await ensureAnonymousAuth();
    let res = await postMessage(token, content, sessionId);

    // Token expired/invalid -> get a fresh anonymous token and retry once.
    if (res.status === 401) {
        clearToken();
        token = await ensureAnonymousAuth();
        res = await postMessage(token, content, sessionId);
    }

    if (!res.ok) throw new Error('The assistant could not respond right now');
    return res.json();
}
