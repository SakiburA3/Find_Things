# GitHub বিল্ডের সময় চলে: অ্যালার্মের native কোড Android প্রজেক্টে যোগ করে
import glob, re

main = glob.glob('android/app/src/main/java/**/MainActivity.java', recursive=True)[0]
folder = main.rsplit('/', 1)[0]
src = open(main).read()
pkg = re.search(r'package\s+([\w.]+);', src).group(1)

files = {}
files['MainActivity'] = '''import android.os.Bundle;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
  @Override public void onCreate(Bundle b) {
    registerPlugin(AlarmPlugin.class);
    super.onCreate(b);
  }
}
'''

files['Alarms'] = '''import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import org.json.JSONArray;
import org.json.JSONObject;

class Alarms {
  static SharedPreferences prefs(Context c) { return c.getSharedPreferences("alarms", Context.MODE_PRIVATE); }
  static AlarmManager manager(Context c) { return (AlarmManager) c.getSystemService(Context.ALARM_SERVICE); }
  static boolean allowed(Context c) { return Build.VERSION.SDK_INT < 31 || manager(c).canScheduleExactAlarms(); }

  static PendingIntent pending(Context c, int id, String title, String body) {
    Intent i = new Intent(c, AlarmReceiver.class).setAction("ring" + id)
      .putExtra("title", title).putExtra("body", body).putExtra("id", id);
    return PendingIntent.getBroadcast(c, id, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
  }

  static void one(Context c, int id, long at, String title, String body) {
    Intent open = c.getPackageManager().getLaunchIntentForPackage(c.getPackageName());
    PendingIntent show = PendingIntent.getActivity(c, 0, open, PendingIntent.FLAG_IMMUTABLE);
    manager(c).setAlarmClock(new AlarmManager.AlarmClockInfo(at, show), pending(c, id, title, body));
  }

  static void replace(Context c, JSONArray list) throws Exception {
    JSONArray old = new JSONArray(prefs(c).getString("list", "[]"));
    long now = System.currentTimeMillis();
    for (int i = 0; i < old.length(); i++) {
      JSONObject a = old.getJSONObject(i);
      if (a.getLong("at") > now) manager(c).cancel(pending(c, a.getInt("id"), "", ""));
    }
    prefs(c).edit().putString("list", list.toString()).apply();
    restore(c);
  }

  static void restore(Context c) {
    if (!allowed(c)) return;
    try {
      JSONArray list = new JSONArray(prefs(c).getString("list", "[]"));
      for (int i = 0; i < list.length(); i++) {
        JSONObject a = list.getJSONObject(i);
        if (a.getLong("at") > System.currentTimeMillis())
          one(c, a.getInt("id"), a.getLong("at"), a.getString("title"), a.optString("body"));
      }
    } catch (Exception e) { android.util.Log.w("Alarms", e); }
  }
}
'''

files['AlarmPlugin'] = '''import android.app.Activity;
import android.content.Intent;
import android.media.RingtoneManager;
import android.net.Uri;
import android.provider.Settings;
import androidx.activity.result.ActivityResult;
import com.getcapacitor.annotation.ActivityCallback;
import com.getcapacitor.*;
import com.getcapacitor.annotation.CapacitorPlugin;

@CapacitorPlugin(name = "Alarm")
public class AlarmPlugin extends Plugin {
  @PluginMethod public void set(PluginCall call) {
    try {
      if (!Alarms.allowed(getContext())) { call.reject("permission"); return; }
      Alarms.replace(getContext(), call.getArray("alarms", new JSArray()));
      call.resolve();
    } catch (Exception e) { call.reject(e.getMessage()); }
  }

  @PluginMethod public void snooze(PluginCall call) {
    Alarms.prefs(getContext()).edit().putInt("snooze", call.getInt("minutes", 5)).apply();
    call.resolve();
  }

  @PluginMethod public void pickTone(PluginCall call) {
    String saved = Alarms.prefs(getContext()).getString("tone", null);
    Intent i = new Intent(RingtoneManager.ACTION_RINGTONE_PICKER)
      .putExtra(RingtoneManager.EXTRA_RINGTONE_TYPE, RingtoneManager.TYPE_ALARM)
      .putExtra(RingtoneManager.EXTRA_RINGTONE_SHOW_SILENT, false)
      .putExtra(RingtoneManager.EXTRA_RINGTONE_SHOW_DEFAULT, true)
      .putExtra(RingtoneManager.EXTRA_RINGTONE_EXISTING_URI,
        saved == null ? RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM) : Uri.parse(saved));
    startActivityForResult(call, i, "tonePicked");
  }

  @ActivityCallback private void tonePicked(PluginCall call, ActivityResult result) {
    if (call == null) return;
    if (result.getResultCode() != Activity.RESULT_OK || result.getData() == null) { call.reject("cancel"); return; }
    Uri u = result.getData().getParcelableExtra(RingtoneManager.EXTRA_RINGTONE_PICKED_URI);
    if (u == null) { call.reject("cancel"); return; }
    Alarms.prefs(getContext()).edit().putString("tone", u.toString()).apply();
    JSObject r = new JSObject();
    android.media.Ringtone t = RingtoneManager.getRingtone(getContext(), u);
    r.put("name", t == null ? "" : t.getTitle(getContext()));
    call.resolve(r);
  }

  @PluginMethod public void allow(PluginCall call) {
    JSObject r = new JSObject();
    boolean ok = Alarms.allowed(getContext());
    r.put("ok", ok);
    if (!ok) getActivity().startActivity(new Intent(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM,
      Uri.parse("package:" + getContext().getPackageName())));
    call.resolve(r);
  }
}
'''

files['AlarmReceiver'] = '''import android.content.*;
import android.os.Build;

public class AlarmReceiver extends BroadcastReceiver {
  @Override public void onReceive(Context c, Intent i) {
    Intent s = new Intent(c, AlarmService.class).putExtras(i);
    if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(s); else c.startService(s);
  }
}
'''

files['BootReceiver'] = '''import android.content.*;

public class BootReceiver extends BroadcastReceiver {
  @Override public void onReceive(Context c, Intent i) { Alarms.restore(c); }
}
'''

files['AlarmService'] = '''import android.app.*;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.media.*;
import android.net.Uri;
import android.os.*;

public class AlarmService extends Service {
  private MediaPlayer player;
  private Vibrator vibrator;
  private String title = "", body = "";
  private int id = 1;
  private final Handler handler = new Handler(Looper.getMainLooper());

  @Override public IBinder onBind(Intent i) { return null; }

  @Override public int onStartCommand(Intent i, int flags, int startId) {
    if (i == null || "stop".equals(i.getAction())) { stopSelf(); return START_NOT_STICKY; }
    if ("snooze".equals(i.getAction())) {
      if (Alarms.allowed(this)) Alarms.one(this, -id, System.currentTimeMillis() + minutes() * 60000L, title, body);
      stopSelf();
      return START_NOT_STICKY;
    }
    String t = i.getStringExtra("title");
    title = player == null || title.isEmpty() ? t : title + ", " + t;
    body = i.getStringExtra("body");
    id = Math.abs(i.getIntExtra("id", 1));

    NotificationManager nm = getSystemService(NotificationManager.class);
    Notification.Builder b;
    if (Build.VERSION.SDK_INT >= 26) {
      NotificationChannel ch = new NotificationChannel("alarm", "Alarm", NotificationManager.IMPORTANCE_HIGH);
      ch.setSound(null, null);
      nm.createNotificationChannel(ch);
      b = new Notification.Builder(this, "alarm");
    } else b = new Notification.Builder(this).setPriority(Notification.PRIORITY_MAX);
    Notification n = b.setSmallIcon(getApplicationInfo().icon).setContentTitle(title).setContentText(body)
      .setCategory(Notification.CATEGORY_ALARM).setOngoing(true)
      .addAction(new Notification.Action.Builder(null, "Stop", action("stop")).build())
      .addAction(new Notification.Action.Builder(null, "Snooze " + minutes() + " min", action("snooze")).build())
      .build();
    if (Build.VERSION.SDK_INT >= 34) startForeground(77, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SYSTEM_EXEMPTED);
    else startForeground(77, n);

    if (player == null) ring();
    handler.removeCallbacksAndMessages(null);
    handler.postDelayed(this::stopSelf, 300000);
    return START_NOT_STICKY;
  }

  private PendingIntent action(String a) {
    return PendingIntent.getService(this, 0, new Intent(this, AlarmService.class).setAction(a),
      PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
  }

  private int minutes() { return Alarms.prefs(this).getInt("snooze", 5); }

  private void ring() {
    try {
      Uri sound = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM);
      if (sound == null) sound = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE);
      String saved = Alarms.prefs(this).getString("tone", null);
      // বেছে নেওয়া টোন না বাজলে ফোনের ডিফল্ট টোন
      if (saved == null || !play(Uri.parse(saved))) play(sound);
    } catch (Exception e) { android.util.Log.w("Alarms", e); }
    vibrator = (Vibrator) getSystemService(VIBRATOR_SERVICE);
    if (vibrator != null) vibrator.vibrate(new long[]{0, 800, 600}, 0);
  }

  private boolean play(Uri sound) {
    try {
      player = new MediaPlayer();
      player.setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM).build());
      player.setDataSource(this, sound);
      player.setLooping(true);
      player.setWakeMode(this, PowerManager.PARTIAL_WAKE_LOCK);
      player.prepare();
      player.start();
      return true;
    } catch (Exception e) {
      android.util.Log.w("Alarms", e);
      if (player != null) player.release();
      player = null;
      return false;
    }
  }

  @Override public void onDestroy() {
    handler.removeCallbacksAndMessages(null);
    if (player != null) { player.release(); player = null; }
    if (vibrator != null) vibrator.cancel();
    super.onDestroy();
  }
}
'''

for name, code in files.items():
    open(f'{folder}/{name}.java', 'w').write(f'package {pkg};\n\n{code}')

path = 'android/app/src/main/AndroidManifest.xml'
m = open(path).read()
perms = ['SCHEDULE_EXACT_ALARM', 'FOREGROUND_SERVICE', 'FOREGROUND_SERVICE_SYSTEM_EXEMPTED',
         'RECEIVE_BOOT_COMPLETED', 'VIBRATE', 'WAKE_LOCK', 'POST_NOTIFICATIONS']
add = ''.join(f'    <uses-permission android:name="android.permission.{p}" />\n'
              for p in perms if f'android.permission.{p}"' not in m)
parts = f'''    <service android:name="{pkg}.AlarmService" android:exported="false" android:foregroundServiceType="systemExempted" />
        <receiver android:name="{pkg}.AlarmReceiver" android:exported="false" />
        <receiver android:name="{pkg}.BootReceiver" android:exported="false">
            <intent-filter>
                <action android:name="android.intent.action.BOOT_COMPLETED" />
                <action android:name="android.intent.action.MY_PACKAGE_REPLACED" />
            </intent-filter>
        </receiver>
    </application>'''
m = m.replace('</application>', parts).replace('</manifest>', add + '</manifest>')
open(path, 'w').write(m)
print('alarm added to', pkg)
