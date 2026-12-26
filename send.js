const admin = require('firebase-admin');
admin.initializeApp({ credential: admin.credential.cert(JSON.parse(process.env.SA_KEY)) });
const db = admin.firestore();
(async () => {
  const now = Date.now();
  for (const fam of (await db.collection('families').get()).docs) {
    const tokens = (await fam.ref.collection('tokens').get()).docs
      .filter(d => fam.data().members.includes(d.data().email)).map(d => d.id);
    if (!tokens.length) continue;
    for (const doc of (await fam.ref.collection('items').where('remAt', '>', now - 864e5).where('remAt', '<=', now).get()).docs) {
      const x = doc.data(), mark = fam.ref.collection('pushed').doc(doc.id);
      if (x.del || (await mark.get()).data()?.at === x.remAt) continue;
      const res = await admin.messaging().sendEachForMulticast({ tokens, data: { title: '⏰ ' + x.name, body: x.place } });
      if (res.successCount) await mark.set({ at: x.remAt });
    }
  }
})().catch(e => { console.error(e.code || 'send failed'); process.exit(1); });
