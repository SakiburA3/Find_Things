const MODEL = 'gemini-3.5-flash-lite';
const ORIGINS = ['https://sakibura3.github.io', 'https://localhost', 'http://localhost', 'capacitor://localhost'];
const PROJECT = 'find-1341e';
const USER_DAILY = 30; // per account per day
const ALL_DAILY = 500; // everyone together per day
const JWKS = 'https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com';

const decode = (s) => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));
const json = (s) => JSON.parse(new TextDecoder().decode(decode(s)));

// Returns the user id for a genuine, unexpired Firebase login with a verified email, otherwise null
async function verify(token) {
  try {
    const [h, p, sig] = token.split('.');
    const head = json(h), claims = json(p), now = Date.now() / 1000;
    if (head.alg !== 'RS256' || claims.aud !== PROJECT || claims.iss !== `https://securetoken.google.com/${PROJECT}`) return null;
    if (!(claims.exp > now) || !(claims.iat <= now + 60) || !claims.sub || claims.email_verified !== true) return null;
    const { keys } = await (await fetch(JWKS, { cf: { cacheTtl: 3600, cacheEverything: true } })).json();
    const jwk = keys.find((k) => k.kid === head.kid);
    if (!jwk) return null;
    const key = await crypto.subtle.importKey('jwk', jwk, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['verify']);
    const ok = await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, decode(sig), new TextEncoder().encode(`${h}.${p}`));
    return ok ? claims.sub : null;
  } catch (e) {
    return null;
  }
}

// Daily counters in KV (binding name: LIMITS)
async function overLimit(env, uid) {
  const day = new Date().toISOString().slice(0, 10);
  const mine = `${day}:${uid}`, all = `${day}:all`;
  const [a, b] = await Promise.all([env.LIMITS.get(mine), env.LIMITS.get(all)]);
  if (+a >= USER_DAILY || +b >= ALL_DAILY) return true;
  const options = { expirationTtl: 172800 };
  await Promise.all([env.LIMITS.put(mine, String((+a || 0) + 1), options), env.LIMITS.put(all, String((+b || 0) + 1), options)]);
  return false;
}

export default {
  async fetch(req, env) {
    const origin = req.headers.get('Origin') || '';
    const headers = {
      'Access-Control-Allow-Origin': ORIGINS.includes(origin) ? origin : ORIGINS[0],
      'Access-Control-Allow-Methods': 'POST, OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type, Authorization',
      'Content-Type': 'application/json',
    };
    const fail = (status, message) => new Response(JSON.stringify({ error: { message } }), { status, headers });
    if (req.method === 'OPTIONS') return new Response(null, { headers });
    if (req.method !== 'POST' || !ORIGINS.includes(origin)) return fail(403, 'Not allowed');
    const uid = await verify((req.headers.get('Authorization') || '').replace(/^Bearer /, ''));
    if (!uid) return fail(401, 'AI ব্যবহার করতে পরিবার সিঙ্কে লগইন করুন।');
    const body = await req.text();
    if (body.length > 1000000) return fail(413, 'Too large');
    let parts;
    try { parts = JSON.parse(body).parts; } catch (e) {}
    if (!Array.isArray(parts) || !parts.length || parts.length > 2) return fail(400, 'Bad request');
    if (!env.LIMITS) return fail(500, 'LIMITS KV binding is missing');
    if (await overLimit(env, uid)) return fail(429, 'আজকের AI সীমা শেষ, পরে চেষ্টা করুন।');
    const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${MODEL}:generateContent`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-goog-api-key': env.GEMINI_API_KEY },
      body: JSON.stringify({ contents: [{ parts }], generationConfig: { responseMimeType: 'application/json' } }),
    });
    if (r.status === 429) return fail(429, 'আজকের AI সীমা শেষ, পরে চেষ্টা করুন।');
    return new Response(r.body, { status: r.status, headers });
  },
};
