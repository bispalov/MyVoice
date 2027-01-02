package io.github.bispalov.myvoice;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import java.util.Locale;

/**
 * Налаштування для віджета й вікна «Слухати» (ListenWidget, ListenActivity): вони працюють без WebView і сховища сайту не бачать.
 * Копію надсилає index.html (quickSync) через MyVoiceNativePlugin.quickConf; поки застосунок не відкривали — мова телефона й типові значення.
 */
final class QuickConf {
    final String lang, ui, voice, theme, look;
    final float rate, pitch, ts;
    final int size;
    final boolean auto;

    private QuickConf(Context c) {
        SharedPreferences p = prefs(c);
        lang = known(p.getString("lang", null), known(Locale.getDefault().getLanguage(), "uk"));
        ui = known(p.getString("ui", null), lang);
        voice = p.getString("voice", "");
        theme = p.getString("theme", "dark");
        look = p.getString("look", "dark");   // вигляд віджета: dark / blue / light
        rate = p.getFloat("rate", 0.85f);
        pitch = p.getFloat("pitch", 1f);
        ts = p.getFloat("ts", 1f);
        size = Math.max(0, Math.min(3, p.getInt("size", 1)));
        auto = p.getBoolean("auto", false);
    }

    static QuickConf load(Context c) { return new QuickConf(c); }

    static SharedPreferences prefs(Context c) { return c.getSharedPreferences("quick", Context.MODE_PRIVATE); }

    private static String known(String l, String def) { return "uk".equals(l) || "ru".equals(l) || "en".equals(l) ? l : def; }

    static String tag(String l) { return "ru".equals(l) ? "ru-RU" : "en".equals(l) ? "en-US" : "uk-UA"; }

    boolean light(Context c) {
        if ("light".equals(theme)) return true;
        return "auto".equals(theme)
            && (c.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK) != Configuration.UI_MODE_NIGHT_YES;
    }

    /** Рядок мовою меню застосунку (вона може не збігатися з мовою телефона). */
    String t(String uk, String ru, String en) { return "ru".equals(ui) ? ru : "en".equals(ui) ? en : uk; }
}
