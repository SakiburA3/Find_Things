const MODEL = 'gemini-3.5-flash-lite';
const ORIGINS = ['https://sakibura3.github.io', 'https://localhost', 'http://localhost', 'capacitor://localhost'];

export default {
  async fetch(req, env) {
    const origin = req.headers.get('Origin') || '';
    const headers = {
      'Access-Control-Allow-Origin': ORIGINS.includes(origin) ? origin : ORIGINS[0],
      'Access-Control-Allow-Methods': 'POST, OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type',
      'Content-Type': 'application/json',
    };
    const fail = (status, message) => new Response(JSON.stringify({ error: { message } }), { status, headers });
    if (req.method === 'OPTIONS') return new Response(null, { headers });
    if (req.method !== 'POST' || !ORIGINS.includes(origin)) return fail(403, 'Not allowed');
    const body = await req.text();
    if (body.length > 1000000) return fail(413, 'Too large');
    let parts;
    try { parts = JSON.parse(body).parts; } catch (e) {}
    if (!Array.isArray(parts) || !parts.length || parts.length > 2) return fail(400, 'Bad request');
    const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${MODEL}:generateContent`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-goog-api-key': env.GEMINI_API_KEY },
      body: JSON.stringify({ contents: [{ parts }], generationConfig: { responseMimeType: 'application/json' } }),
    });
    if (r.status === 429) return fail(429, 'আজকের AI সীমা শেষ, পরে চেষ্টা করুন।');
    return new Response(r.body, { status: r.status, headers });
  },
};
