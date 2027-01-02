package io.github.bispalov.myvoice;

import android.Manifest;
import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.speech.tts.Voice;
import android.text.Layout;
import android.text.Spannable;
import android.text.SpannableString;
import android.text.style.ForegroundColorSpan;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsCompat;
import java.util.ArrayList;
import java.util.Locale;
import java.util.Set;

/**
 * Вікно «Слухати» поверх головного екрана (віджет ListenWidget): одне натискання — одна фраза співрозмовника.
 * Мікрофон вмикається одразу, слова з'являються великим текстом. Уголос — лише кнопкою: людина розуміє мовлення (у Govorim — одразу).
 * Без WebView, щоб відкривалося швидко. Правила слухання — ті самі, що для однієї фрази у native.js:
 * тиша на початку не обриває, проміжний текст не губиться, короткі збої мережі чи служби — мовчки ще раз.
 */
public class ListenActivity extends Activity {

    private static final int PATIENCE = 20000;   // стільки чекаємо першого слова: людині ще треба пояснити, що говорити
    private static final int HANG = 12000;       // служба стільки мовчить — вважаємо, що зависла: людина не має говорити в мертвий мікрофон
    private static final int AWAKE = 5 * 60000;  // стільки екран не гасне після останньої дії
    private static final int IDLE = 0, WAIT = 1, LISTEN = 2, SPEAK = 3;

    private final Handler ui = new Handler(Looper.getMainLooper());
    private final Runnable hang = this::onHang, sleep = () -> getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    private QuickConf q;
    private int ink, bg, card, line, hi, ok, mute;
    private LinearLayout box, buttons;
    private ScrollView scroll;
    private TextView status, out;
    private Button mic, again;

    private SpeechRecognizer sr;
    private int seq = 0, tries = 0, state = IDLE;
    private long t0 = 0;
    private boolean begun = false, stopping = false, offline = false, asking = false, shown = false, big = false;
    private String partial = "", text = "";

    private TextToSpeech tts;
    private int ttsState = 0;          // 0 — вантажиться, 1 — готовий, -1 — немає
    private boolean sayLater = false;
    private int said = 0;              // номер озвучення: події попередніх відкидаються

    static Intent intent(Context c) {
        return new Intent(c, ListenActivity.class).setAction("io.github.bispalov.myvoice.LISTEN").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
    }

    // ---------------------------------------------------------------- вікно

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        q = QuickConf.load(this);
        build();
        tts = new TextToSpeech(getApplicationContext(), s -> ui.post(() -> {
            if (isDestroyed()) return;
            ttsState = s == TextToSpeech.SUCCESS ? 1 : -1;
            if (sayLater) { sayLater = false; say(); }
        }));
        tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            @Override public void onStart(String id) {}
            @Override public void onDone(String id) { ui.post(() -> sayEnd(id, false)); }
            @Override public void onError(String id) { ui.post(() -> sayEnd(id, true)); }
            @Override public void onRangeStart(String id, int a, int z, int f) { ui.post(() -> { if (mine(id)) mark(a, z); }); }
        });
        if (b != null) {   // Android перестворив вікно — показуємо сказане, мікрофон сам не вмикаємо
            text = b.getString("text", "");
            asking = b.getBoolean("asking", false);
            if (text.isEmpty()) note(hint()); else show(text, false);
            set(IDLE, "");
        } else if (!demo(getIntent())) begin();
    }

    @Override
    protected void onSaveInstanceState(Bundle b) { super.onSaveInstanceState(b); b.putString("text", text); b.putBoolean("asking", asking); }

    /** Ще одне натискання на віджет: якщо вже слухаємо — не перериваємо. */
    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        if (asking || state == WAIT || state == LISTEN) return;
        q = QuickConf.load(this);
        build();
        if (!demo(i)) begin();
    }

    /** Готова фраза замість мікрофона — для перевірки на емуляторі, де немає кому говорити (tests/android-e2e.js). */
    private boolean demo(Intent i) {
        String s = i == null ? null : i.getStringExtra("text");
        if (s == null) return false;
        done(s);
        return true;
    }

    @Override
    protected void onStart() { super.onStart(); shown = true; }

    /** Вікно сховали або екран згас: мікрофон і голос вимикаємо, сказане лишається. */
    @Override
    protected void onStop() {
        super.onStop();
        shown = false;
        if (state == WAIT || state == LISTEN) finishWith(partial, hint());
        hush();
    }

    @Override
    protected void onDestroy() {
        ui.removeCallbacksAndMessages(null);
        drop();
        if (tts != null) { tts.stop(); tts.shutdown(); }
        super.onDestroy();
    }

    @Override
    public void onConfigurationChanged(Configuration c) { super.onConfigurationChanged(c); place(); fit(); }

    private int dp(float v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    private void build() {
        boolean l = q.light(this);   // кольори — DESIGN.md
        ink = l ? 0xFF0B0F13 : 0xFFEEF2F5; bg = l ? 0xFFD1CBBD : 0xFF12181F; card = l ? 0xFFE5E0D4 : 0xFF1E293B;
        line = l ? 0xFF746D5E : 0xFF334155; hi = l ? 0xFF7E5300 : 0xFFF2B705; ok = l ? 0xFF06401F : 0xFF9BE7BC; mute = l ? 0xFF2E3439 : 0xFFA8B3BF;

        LinearLayout root = new LinearLayout(this);
        box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(12), dp(12), dp(12), dp(12));
        box.setBackground(shape(bg, l ? 0xFF746D5E : 0xFF52647D, 2, 20));
        root.addView(box, new LinearLayout.LayoutParams(-1, -1));

        LinearLayout head = new LinearLayout(this);
        head.setGravity(Gravity.CENTER_VERTICAL);
        status = label(20, ink);
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        head.addView(status, new LinearLayout.LayoutParams(0, -2, 1));
        Button close = button("✕ " + q.t("Закрити", "Закрыть", "Close"), 18, ink, line, v -> finish());
        LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(-2, -2);
        cp.leftMargin = dp(8);
        head.addView(close, cp);
        box.addView(head, new LinearLayout.LayoutParams(-1, -2));

        out = label(28, ink);
        out.setPadding(dp(4), dp(10), dp(4), dp(10));
        out.setBreakStrategy(Layout.BREAK_STRATEGY_SIMPLE);
        out.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        scroll = new ScrollView(this);
        scroll.setScrollbarFadingEnabled(false);
        scroll.addView(out, new ScrollView.LayoutParams(-1, -2));
        box.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));

        buttons = new LinearLayout(this);
        again = button("🔊 " + q.t("Озвучити", "Озвучить", "Say aloud"), 22, ink, line, v -> { if (!text.isEmpty() && state != WAIT && state != LISTEN) say(); });
        mic = button("", 24, ok, ok, v -> { if (state == WAIT || state == LISTEN) stopByHand(); else begin(); });
        box.addView(buttons, new LinearLayout.LayoutParams(-1, -2));
        place();

        final int m = dp(10);
        ViewCompat.setOnApplyWindowInsetsListener(root, (v, w) -> {
            Insets i = w.getInsets(WindowInsetsCompat.Type.systemBars() | WindowInsetsCompat.Type.displayCutout());
            v.setPadding(i.left + m, i.top + m, i.right + m, i.bottom + m);
            return WindowInsetsCompat.CONSUMED;
        });
        WindowCompat.setDecorFitsSystemWindows(getWindow(), false);
        setContentView(root);
        ViewCompat.requestApplyInsets(root);
    }

    /** Кнопки одна під одною, а коли телефон лежить боком — поруч: інакше тексту не лишається місця. */
    private void place() {
        boolean wide = getResources().getConfiguration().screenWidthDp >= 480 && getResources().getConfiguration().screenHeightDp < 480;
        buttons.removeAllViews();
        buttons.setOrientation(wide ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
        for (Button b : new Button[] { again, mic }) {
            LinearLayout.LayoutParams p = wide ? new LinearLayout.LayoutParams(0, -1, 1) : new LinearLayout.LayoutParams(-1, -2);
            p.topMargin = dp(8);
            if (wide && b == mic) p.leftMargin = dp(8);
            b.setMinimumHeight(dp(wide ? 56 : b == mic ? 84 : 64));
            buttons.addView(b, p);
        }
    }

    private TextView label(int sp, int color) {
        TextView t = new TextView(this);
        t.setTextColor(color);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp * q.ts);
        t.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        return t;
    }

    private Button button(String s, int sp, int color, int frame, View.OnClickListener on) {
        Button b = new Button(this);
        b.setText(s);
        b.setAllCaps(false);
        b.setStateListAnimator(null);
        b.setTextColor(color);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp * q.ts);
        b.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        b.setMinHeight(dp(52));
        b.setMinimumHeight(dp(52));
        b.setMinWidth(0);
        b.setMinimumWidth(0);
        b.setPadding(dp(12), dp(6), dp(12), dp(6));
        b.setBackground(new RippleDrawable(ColorStateList.valueOf(0x55888888), shape(card, frame, 2, 14), null));
        b.setOnClickListener(on);
        return b;
    }

    private GradientDrawable shape(int fill, int frame, int w, int r) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fill);
        d.setStroke(dp(w), frame);
        d.setCornerRadius(dp(r));
        return d;
    }

    private void set(int s, String msg) {
        state = s;
        boolean on = s == WAIT || s == LISTEN;
        status.setText(msg);
        status.setTextColor(s == LISTEN ? ok : ink);
        mic.setText(on ? "⏹ " + q.t("Зупинити", "Остановить", "Stop") : text.isEmpty() ? "🎤 " + q.t("Говорити", "Говорить", "Speak") : "🎤 " + q.t("Ще раз", "Ещё раз", "Again"));
        // Місце кнопки не зникає, щоб «Ще раз» не стрибала під пальцем
        again.setVisibility(on || text.isEmpty() ? View.INVISIBLE : View.VISIBLE);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        ui.removeCallbacks(sleep);
        ui.postDelayed(sleep, AWAKE);
    }

    /** Великий текст; проміжний — приглушеним кольором. */
    private void show(String s, boolean interim) {
        big = true;
        out.setTextColor(interim ? mute : ink);
        out.setText(s);
        fit();
        scroll.post(() -> scroll.scrollTo(0, interim ? out.getHeight() : 0));
    }

    /** Пояснення або помилка — звичайним розміром. */
    private void note(String s) {
        big = false;
        out.setTextColor(ink);
        out.setText(s);
        fit();
        scroll.scrollTo(0, 0);
    }

    /** Розмір — як на вкладці «Говорить співрозмовник» (A− / A+); найдовше слово має вміститися в рядок. */
    private void fit() {
        float w = dp(getResources().getConfiguration().screenWidthDp), room = w - dp(20 + 24 + 8 + 4);
        int[] px = { 28, 40, 56, 72 }, vw = { 8, 11, 15, 19 };
        float size = sp(big ? px[q.size] : 22 * q.ts);
        if (big) size = Math.min(size, Math.max(dp(24), w * vw[q.size] / 100f));
        out.setTextSize(TypedValue.COMPLEX_UNIT_PX, size);
        float longest = 0;
        for (String x : out.getText().toString().split("\\s+")) longest = Math.max(longest, out.getPaint().measureText(x));
        if (longest > room) out.setTextSize(TypedValue.COMPLEX_UNIT_PX, Math.max(dp(16), size * room / longest * 0.98f));
    }

    private float sp(float v) { return TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, v, getResources().getDisplayMetrics()); }

    private String hint() {
        return q.t("Натисніть «Говорити» і скажіть фразу: вона з’явиться тут великим текстом.",
            "Нажмите «Говорить» и скажите фразу: она появится здесь крупным текстом.",
            "Tap “Speak” and say a phrase: it appears here in large text.");
    }

    // ---------------------------------------------------------------- слухання

    private void begin() {
        hush();
        drop();
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            if (asking) return;
            asking = true;
            text = "";
            note(micNote());
            set(IDLE, "");
            requestPermissions(new String[] { Manifest.permission.RECORD_AUDIO }, 1);
            return;
        }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            finishWith("", q.t("У телефоні немає розпізнавання мовлення. Встановіть або увімкніть застосунок «Google» чи «Speech Services by Google».",
                "В телефоне нет распознавания речи. Установите или включите приложение «Google» или «Speech Services by Google».",
                "This phone has no speech recognition. Install or turn on the “Google” app or “Speech Services by Google”."));
            return;
        }
        text = ""; partial = ""; tries = 0; begun = false; stopping = false; offline = false;
        t0 = SystemClock.elapsedRealtime();
        show("", false);
        set(WAIT, "⏳ " + q.t("Зачекайте…", "Подождите…", "Wait…"));
        open();
    }

    private String micNote() {
        return q.t("Дозвольте застосунку мікрофон: без нього телефон не почує співрозмовника.",
            "Разрешите приложению микрофон: без него телефон не услышит собеседника.",
            "Allow the app to use the microphone: without it the phone cannot hear the other person.");
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] p, int[] r) {
        super.onRequestPermissionsResult(code, p, r);
        asking = false;
        if (r.length == 0) return;   // запит перервано
        if (r[0] == PackageManager.PERMISSION_GRANTED) { begin(); return; }
        finishWith("", micNote());
        // Android більше не питає сам — дозвіл можна дати лише в налаштуваннях телефона
        if (!shouldShowRequestPermissionRationale(Manifest.permission.RECORD_AUDIO)) try {
            startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", getPackageName(), null)));
        } catch (Exception ignored) {}
    }

    private void open() {
        drop();
        final int id = ++seq;
        Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        i.putExtra(RecognizerIntent.EXTRA_LANGUAGE, QuickConf.tag(q.lang));
        i.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
        i.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
        i.putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, getPackageName());
        i.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 2500L);
        i.putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 2500L);
        if (offline) i.putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true);
        try {
            sr = SpeechRecognizer.createSpeechRecognizer(this);
            sr.setRecognitionListener(new Listener(id));
            sr.startListening(i);
            watch(10000);
        } catch (Exception e) { onFail(id, SpeechRecognizer.ERROR_CLIENT); }
    }

    private void drop() {
        ui.removeCallbacks(hang);
        seq++;   // пізні події старого сеансу відкидаються
        SpeechRecognizer r = sr;
        sr = null;
        if (r == null) return;
        try { r.cancel(); } catch (Exception ignored) {}
        try { r.destroy(); } catch (Exception ignored) {}
    }

    private void later(long ms) {
        drop();
        final int id = seq;
        ui.postDelayed(() -> { if (id == seq && shown && (state == WAIT || state == LISTEN)) open(); }, ms);
    }

    private void watch(long ms) { ui.removeCallbacks(hang); ui.postDelayed(hang, ms); }

    /** Служба мовчить: віддаємо почуте або пробуємо ще раз. */
    private void onHang() {
        if (stopping || !partial.isEmpty()) { done(""); return; }
        if (SystemClock.elapsedRealtime() - t0 < PATIENCE) { later(60); return; }   // зависла — тихо запускаємо знову
        if (state == LISTEN) { done(""); return; }
        tries = 3;   // мікрофон так і не ввімкнувся — пояснюємо
        onFail(seq, SpeechRecognizer.ERROR_CLIENT);
    }

    /** «Зупинити»: Android віддасть те, що встиг розпізнати. */
    private void stopByHand() {
        if (stopping) return;
        stopping = true;
        if (sr == null || state == WAIT) { done(""); return; }
        try { sr.stopListening(); } catch (Exception ignored) {}
        watch(2500);
    }

    private void done(String s) {
        s = s == null ? "" : s.trim();
        if (s.isEmpty()) s = partial.trim();
        finishWith(s, stopping ? hint() : q.t("Не вдалося розібрати. Спробуйте ще раз.", "Не удалось разобрать. Попробуйте ещё раз.", "Could not make it out. Please try again."));
        if (!text.isEmpty() && q.auto) say();
    }

    private void finishWith(String s, String why) {
        drop();
        text = s;
        partial = "";
        if (s.isEmpty()) note(why); else show(s, false);
        set(IDLE, "");
    }

    private void onFail(int id, int code) {
        if (id != seq) return;
        if (code == SpeechRecognizer.ERROR_NO_MATCH || code == SpeechRecognizer.ERROR_SPEECH_TIMEOUT) {
            if (partial.isEmpty() && !stopping && !begun && SystemClock.elapsedRealtime() - t0 < PATIENCE) { tries = 0; later(60); return; }   // ще мовчить — чекаємо
            done("");
            return;
        }
        if (stopping || !partial.isEmpty()) { done(""); return; }   // зв'язок обірвався посеред фрази — сказане не губиться
        if (code == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) { finishWith("", micNote()); return; }
        boolean net = code == SpeechRecognizer.ERROR_NETWORK || code == SpeechRecognizer.ERROR_NETWORK_TIMEOUT || code == SpeechRecognizer.ERROR_SERVER || code == 11;   // 11 — ERROR_SERVER_DISCONNECTED
        boolean noLang = code == 12 || code == 13;   // ERROR_LANGUAGE_NOT_SUPPORTED, ERROR_LANGUAGE_UNAVAILABLE
        if (!noLang && code != SpeechRecognizer.ERROR_AUDIO && tries++ < 3) { offline = net && tries > 1; later(300L * tries); return; }
        finishWith("", net || noLang
            ? q.t("Немає зв’язку зі службою розпізнавання. Перевірте інтернет і спробуйте ще раз.", "Нет связи со службой распознавания. Проверьте интернет и попробуйте ещё раз.", "No connection to the recognition service. Check the internet and try again.")
            : q.t("Мікрофон не запрацював. Спробуйте ще раз.", "Микрофон не заработал. Попробуйте ещё раз.", "The microphone did not start. Please try again."));
    }

    private class Listener implements RecognitionListener {
        private final int id;
        Listener(int id) { this.id = id; }
        @Override public void onReadyForSpeech(Bundle p) { if (id == seq) { set(LISTEN, q.t("Слухаю. Говоріть", "Слушаю. Говорите", "Listening. Speak")); watch(HANG); } }
        @Override public void onBeginningOfSpeech() { if (id == seq) { begun = true; watch(HANG); } }
        @Override public void onRmsChanged(float v) {}
        @Override public void onBufferReceived(byte[] b) {}
        @Override public void onEndOfSpeech() { if (id == seq) watch(8000); }
        @Override public void onPartialResults(Bundle b) {
            if (id != seq) return;
            String s = first(b);
            ArrayList<String> tail = b == null ? null : b.getStringArrayList("android.speech.extra.UNSTABLE_TEXT");
            if (tail != null && !tail.isEmpty() && tail.get(0) != null) s += tail.get(0);
            if (s.trim().isEmpty()) return;
            begun = true;
            tries = 0;
            partial = s.trim();
            show(partial, true);
            watch(stopping ? 2500 : HANG);
        }
        @Override public void onResults(Bundle b) {
            if (id != seq) return;
            if (first(b).trim().isEmpty() && partial.isEmpty()) onFail(id, SpeechRecognizer.ERROR_NO_MATCH); else done(first(b));
        }
        @Override public void onError(int code) { onFail(id, code); }
        @Override public void onEvent(int t, Bundle p) {}
        private String first(Bundle b) {
            ArrayList<String> l = b == null ? null : b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            return l == null || l.isEmpty() || l.get(0) == null ? "" : l.get(0);
        }
    }

    // ---------------------------------------------------------------- голос

    private void say() {
        if (ttsState == 0) { sayLater = true; return; }   // перші секунди синтезатор ще вантажиться
        if (!shown || text.isEmpty()) return;
        mark(0, 0);
        boolean ready = ttsState == 1;
        if (ready) try {
            int r = tts.setLanguage(Locale.forLanguageTag(QuickConf.tag(q.lang)));
            ready = r != TextToSpeech.LANG_MISSING_DATA && r != TextToSpeech.LANG_NOT_SUPPORTED;
            Set<Voice> all = q.voice.isEmpty() ? null : tts.getVoices();
            if (all != null) for (Voice v : all) if (q.voice.equals(v.getName())) { ready = tts.setVoice(v) == TextToSpeech.SUCCESS || ready; break; }
            tts.setSpeechRate(q.rate);
            tts.setPitch(q.pitch);
            if (ready) ready = tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, "q" + ++said) == TextToSpeech.SUCCESS;
        } catch (Exception e) { ready = false; }
        set(ready ? SPEAK : IDLE, ready ? "" : noVoice());
    }

    private String noVoice() { return q.t("Голос не працює", "Голос не работает", "No voice"); }

    private boolean mine(String id) { return state == SPEAK && ("q" + said).equals(id); }

    private void sayEnd(String id, boolean bad) { if (mine(id)) { mark(0, 0); set(IDLE, bad ? noVoice() : ""); } }

    private void hush() {
        sayLater = false;
        said++;
        if (tts != null) tts.stop();
        if (state == SPEAK) { mark(0, 0); set(IDLE, ""); }
    }

    /** Підсвітити слово, яке зараз звучить (якщо голос це підтримує), і тримати його на екрані. */
    private void mark(int a, int z) {
        if (text.isEmpty()) return;
        SpannableString s = new SpannableString(text);
        if (a >= 0 && z > a && z <= text.length()) s.setSpan(new ForegroundColorSpan(hi), a, z, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE);
        out.setText(s);
        Layout l = out.getLayout();
        if (l == null || z <= a || z > text.length()) return;
        int n = l.getLineForOffset(a), top = l.getLineTop(n), bottom = l.getLineBottom(n) + out.getPaddingTop() + out.getPaddingBottom();
        if (bottom > scroll.getScrollY() + scroll.getHeight() || top < scroll.getScrollY()) scroll.scrollTo(0, top);
    }
}
