const admin = require('firebase-admin');
admin.initializeApp({ credential: admin.credential.cert(JSON.parse(process.env.SA_KEY)) });
const db = admin.firestore();
(async () => {
  const now = Date.now();
  for (const fam of (await db.collection('families').get()).docs) {
    const list = (await fam.ref.collection('tokens').get()).docs
      .filter(d => fam.data().members.includes(d.data().email));
    const tokens = list.map(d => d.id);
    if (!tokens.length) continue;
    for (const doc of (await fam.ref.collection('items').where('remAt', '>', now - 864e5).where('remAt', '<=', now).get()).docs) {
      const x = doc.data(), mark = fam.ref.collection('pushed').doc(doc.id);
      if (x.del || (await mark.get()).data()?.at === x.remAt) continue;
      // alerts off: skip. A device that schedules its own reminders skips only the items saved on it.
      const to = list.filter(d => {
        const t = d.data();
        return !t.off && !(t.local && x.dev && t.dev === x.dev)
          && !(t.alarms || []).includes(doc.id + ':' + x.remAt);
      });
      let sent = 0;
      for (const [native, hide] of [[true, false], [true, true], [false, false], [false, true]]) {
        // phones with a PIN get no item details
        const msg = hide ? { title: '⏰ রিমাইন্ডার', body: 'আপনার একটা রিমাইন্ডার আছে। অ্যাপ খুলে দেখুন।' } : { title: '⏰ ' + x.name, body: x.place };
        const group = to.filter(d => !!d.data().native === native && !!d.data().hide === hide).map(d => d.id);
        if (group.length) sent += (await admin.messaging().sendEachForMulticast(native
          ? { tokens: group, notification: msg, android: { priority: 'high' } }
          : { tokens: group, data: msg })).successCount;
      }
      if (sent) await mark.set({ at: x.remAt });
    }
  }
})().catch(e => { console.error(e.code || 'send failed'); process.exit(1); });
