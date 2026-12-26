package io.github.bispalov.myvoice;

import android.content.Context;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.os.ParcelFileDescriptor;
import android.os.SystemClock;
import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import java.util.ArrayDeque;

/**
 * Безперервне слухання — «👂 Слухати без зупинки» (Android 13+): мікрофон безперервно записує сам застосунок, а службі розпізнавання звук іде через канал.
 * Поки служба перезапускається, звук накопичується в черзі й дістається наступному сеансу — слова між сеансами не губляться.
 * Служба «не почула» гучний звук (сеанс скінчився без тексту) — останні секунди передаються новому сеансу ще раз.
 * Усе робить один потік; запис у канал не блокує (O_NONBLOCK), тож служба, що зависла, його не зупинить.
 */
class MicFeed {
    static final int RATE = 16000, CHUNK = RATE / 10;                   // шматок — 0,1 с
    private static final long STUCK = 6000, ROLL_SOFT = 50000, ROLL_HARD = 65000;

    interface Events {
        void level(int v);      // рівень звуку 0–100, двічі на секунду
        void stuck();           // служба не читає наш звук
        void rolled();          // мова без пауз: сеанс завершено навмисно, чекаємо остаточного тексту
        void failed();          // мікрофон перестав записувати
    }

    private final Events ev;
    private final AudioRecord rec;
    private final Backlog queue = new Backlog();
    private ParcelFileDescriptor out;
    private boolean ready;
    private long progressAt, pendingSince;                               // pendingSince — відколи є проміжний текст без остаточного
    private volatile boolean run = true;

    MicFeed(Context c, Events ev) {
        this.ev = ev;
        AudioManager am = (AudioManager) c.getSystemService(Context.AUDIO_SERVICE);
        boolean raw = "true".equals(am.getProperty(AudioManager.PROPERTY_SUPPORT_AUDIO_SOURCE_UNPROCESSED));
        AudioRecord r = raw ? open(MediaRecorder.AudioSource.UNPROCESSED) : null;   // без придушення фону: телевізор для телефона — «фон»
        if (r == null) r = open(MediaRecorder.AudioSource.VOICE_RECOGNITION);
        if (r == null) throw new IllegalStateException("microphone unavailable");
        rec = r;
        new Thread(this::loop, "MyVoice-tv").start();
    }

    private static AudioRecord open(int source) {
        AudioRecord r = null;
        try {
            int min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
            r = new AudioRecord(source, RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, Math.max(min, RATE * 2));
            if (r.getState() == AudioRecord.STATE_INITIALIZED) {
                r.startRecording();
                if (r.getRecordingState() == AudioRecord.RECORDSTATE_RECORDING) return r;
            }
        } catch (Exception ignored) {}   // SecurityException, непідтримуваний режим — пробуємо інший
        if (r != null) r.release();
        return null;
    }

    /** Новий сеанс розпізнавання: далі звук (разом із накопиченим) іде в цей канал. */
    synchronized void attach(ParcelFileDescriptor w) throws ErrnoException {
        detach();
        Os.fcntlInt(w.getFileDescriptor(), OsConstants.F_SETFL, OsConstants.O_NONBLOCK);
        out = w;
        queue.session();
        ready = false;
        progressAt = SystemClock.elapsedRealtime();
    }

    /** Закрити канал: служба дочитає передане й віддасть остаточний текст. Запис триває. */
    synchronized void detach() {
        pendingSince = 0;
        if (out != null) try { out.close(); } catch (Exception ignored) {}
        out = null;
    }

    synchronized void ready() { if (!ready) { ready = true; progressAt = SystemClock.elapsedRealtime(); } }
    synchronized void partial() { queue.heard(); if (pendingSince == 0) pendingSince = SystemClock.elapsedRealtime(); }
    synchronized void segment(boolean text) { pendingSince = 0; if (text) queue.heard(); }

    void stop() { run = false; detach(); }

    private void loop() {
        android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_URGENT_AUDIO);
        short[] s = new short[CHUNK];
        Gain gain = new Gain();
        float peak = 0;
        int n = 0;
        try {
            while (run) {
                int got = rec.read(s, 0, CHUNK);
                if (!run) break;
                if (got <= 0) { ev.failed(); break; }
                byte[] b = gain.process(s, got);
                peak = Math.max(peak, gain.rms);
                if (++n % 5 == 0) { ev.level(Gain.percent(peak)); peak = 0; }
                boolean stuck = false, rolled = false;
                synchronized (this) {
                    int p = Gain.percent(gain.rms);
                    queue.add(b, gain.rms < gain.level * 0.25f || p < 15, p > 30);
                    flush();
                    long now = SystemClock.elapsedRealtime();
                    if (out != null && ready && !queue.isEmpty() && now - progressAt > STUCK) { stuck = true; detach(); }
                    else if (out != null && rollNow(pendingSince == 0 ? 0 : now - pendingSince, gain.rms, gain.level)) { rolled = true; queue.heard(); detach(); }
                }
                if (stuck) ev.stuck();
                if (rolled) ev.rolled();
            }
        } catch (RuntimeException e) {
            if (run) ev.failed();
        } finally {
            try { rec.stop(); } catch (Exception ignored) {}
            rec.release();
        }
    }

    /** Довга мова без пауз: завершуємо сеанс у найтихішу мить, а якщо її немає — будь-коли. */
    static boolean rollNow(long age, float rms, float level) { return age > ROLL_HARD || (age > ROLL_SOFT && rms < level * 0.35f); }

    private void flush() {
        while (out != null && !queue.isEmpty()) {
            byte[] b = queue.head();
            try {
                int w = Os.write(out.getFileDescriptor(), b, queue.off, b.length - queue.off);
                if (w <= 0) return;
                progressAt = SystemClock.elapsedRealtime();
                queue.sent(w);
            } catch (ErrnoException e) {
                if (e.errno != OsConstants.EAGAIN && e.errno != OsConstants.EINTR) detach();   // служба закрила канал — чекаємо нового сеансу
                return;
            } catch (java.io.InterruptedIOException e) {
                return;
            }
        }
    }

    /** Черга звуку для служби й пам'ять про останнє передане, на що ще не було тексту. */
    static class Backlog {
        static final int MAX = 80, REPLAY = 50, LAG = 10;                 // 8 с, 5 с, 1 с
        private static class Chunk {
            final byte[] b; final boolean loud;
            Chunk(byte[] b, boolean loud) { this.b = b; this.loud = loud; }
        }
        private final ArrayDeque<Chunk> wait = new ArrayDeque<>(), done = new ArrayDeque<>();
        int off = 0;                                                      // скільки байтів першого шматка вже передано
        private int quietRun = 0;
        private boolean replayed = false;

        void add(byte[] b, boolean quiet, boolean loud) {
            quietRun = quiet ? quietRun + 1 : 0;
            if (quietRun > 3 && wait.size() > LAG) return;                // відстали — наздоганяємо за рахунок пауз
            wait.add(new Chunk(b, loud));
            trim();
        }
        private void trim() { while (wait.size() > MAX) { wait.poll(); off = 0; } }
        boolean isEmpty() { return wait.isEmpty(); }
        int size() { return wait.size(); }
        byte[] head() { return wait.peek().b; }
        void sent(int n) {
            off += n;
            if (off < wait.peek().b.length) return;
            off = 0;
            done.add(wait.poll());
            if (done.size() > REPLAY) done.poll();
        }
        /** Прийшов текст — передане почуто. */
        void heard() { done.clear(); replayed = false; }
        /** Новий сеанс: гучне, але не почуте попереднім, віддаємо ще раз — не більше одного разу поспіль. */
        void session() {
            int loud = 0;
            for (Chunk c : done) if (c.loud) loud++;
            if (!replayed && loud >= 5) {
                while (!done.isEmpty()) wait.addFirst(done.pollLast());
                off = 0;
                replayed = true;
                trim();
            }
            done.clear();
            off &= ~1;                                                    // не розрізати відлік навпіл
        }
    }

    /** Плавне автопідсилення: тихе піднімаємо (до 16 разів), гучне не спотворюємо. */
    static class Gain {
        static final float TARGET = 2600f, FLOOR = 60f, MAX = 16f;
        float rms, level = TARGET / 4, gain = 1f;                         // rms — рівень шматка до підсилення, level — згладжений рівень мовлення
        private float x1, y1;

        byte[] process(short[] s, int n) {
            float[] y = new float[n];
            double sum = 0;
            float peak = 1;
            for (int i = 0; i < n; i++) {                                 // прибрати постійну складову й гул нижче ~80 Гц
                y1 = s[i] - x1 + 0.97f * y1;
                x1 = s[i];
                y[i] = y1;
                sum += y1 * y1;
                peak = Math.max(peak, Math.abs(y1));
            }
            rms = (float) Math.sqrt(sum / n);
            if (rms > level) level += 0.5f * (rms - level);
            else level = Math.max(FLOOR, level * (rms < level * 0.25f ? 0.995f : 0.985f));   // у паузах підсилення майже не росте
            float want = Math.max(1f, Math.min(MAX, TARGET / level)), limit = 30000f / peak;
            float g = Math.min(limit, want < gain ? Math.max(want, gain * 0.7f) : Math.min(want, Math.max(gain, 0.05f) * 1.02f));
            float from = Math.min(gain, limit);
            byte[] b = new byte[n * 2];
            for (int i = 0; i < n; i++) {
                int v = Math.round(y[i] * (from + (g - from) * i / n));
                v = Math.max(-32768, Math.min(32767, v));
                b[i * 2] = (byte) v;
                b[i * 2 + 1] = (byte) (v >> 8);
            }
            gain = g;
            return b;
        }

        /** −65…−20 дБ → 0…100. */
        static int percent(float rms) { return (int) Math.max(0, Math.min(100, (20 * Math.log10(Math.max(rms, 1f) / 32768) + 65) / 45 * 100)); }
    }
}
