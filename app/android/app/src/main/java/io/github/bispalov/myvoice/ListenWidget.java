package io.github.bispalov.myvoice;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.os.Bundle;
import android.widget.RemoteViews;

/**
 * Віджет головного екрана: одна кнопка «Слухати», натискання відкриває вікно ListenActivity.
 * Три розміри у списку віджетів (цей клас — середній, Small, Wide); розкладка залежить від справжнього розміру, тож віджет можна розтягувати.
 * Вигляд (темний, синій, світлий) вибирають у налаштуваннях застосунку: QuickConf.look.
 */
public class ListenWidget extends AppWidgetProvider {

    public static class Small extends ListenWidget {}
    public static class Wide extends ListenWidget {}
    private static final Class<?>[] ALL = { ListenWidget.class, Small.class, Wide.class };

    static Class<?> ofSize(String s) { return "small".equals(s) ? Small.class : "wide".equals(s) ? Wide.class : ListenWidget.class; }

    @Override
    public void onUpdate(Context c, AppWidgetManager m, int[] ids) { for (int id : ids) draw(c, m, id, getClass()); }

    /** Віджет розтягнули або стиснули. */
    @Override
    public void onAppWidgetOptionsChanged(Context c, AppWidgetManager m, int id, Bundle o) { draw(c, m, id, getClass()); }

    /** Змінились мова меню чи вигляд — оновити всі віджети. */
    static void refresh(Context c) {
        AppWidgetManager m = AppWidgetManager.getInstance(c);
        if (m == null) return;   // пристрій без віджетів
        for (Class<?> k : ALL) for (int id : m.getAppWidgetIds(new ComponentName(c, k))) draw(c, m, id, k);
    }

    private static int layout(Bundle o, Class<?> k) {
        int w = o == null ? 0 : o.getInt(AppWidgetManager.OPTION_APPWIDGET_MIN_WIDTH), h = o == null ? 0 : o.getInt(AppWidgetManager.OPTION_APPWIDGET_MAX_HEIGHT);
        if (w <= 0 || h <= 0)   // робочий стіл не повідомив розмір
            return k == Small.class ? R.layout.widget_listen_small : k == Wide.class ? R.layout.widget_listen_wide : R.layout.widget_listen;
        if (w < 110 && h < 130) return R.layout.widget_listen_small;
        return h < 130 || w > h * 1.8f ? R.layout.widget_listen_wide : R.layout.widget_listen;
    }

    private static void draw(Context c, AppWidgetManager m, int id, Class<?> k) {
        QuickConf q = QuickConf.load(c);
        int lay = layout(m.getAppWidgetOptions(id), k);
        boolean blue = "blue".equals(q.look), light = "light".equals(q.look);
        int ink = light ? 0xFF0B0F13 : blue ? 0xFFFFFFFF : 0xFFEEF2F5;
        RemoteViews v = new RemoteViews(c.getPackageName(), lay);
        v.setInt(R.id.wl_root, "setBackgroundResource", light ? R.drawable.widget_bg_light : blue ? R.drawable.widget_bg_blue : R.drawable.widget_bg_dark);
        v.setImageViewResource(R.id.wl_icon, blue ? R.drawable.ic_widget_mic : R.drawable.ic_widget_person);
        v.setInt(R.id.wl_icon, "setColorFilter", ink);
        if (lay != R.layout.widget_listen_small) {
            v.setTextViewText(R.id.wl_text, q.t("Слухати", "Слушать", "Listen"));
            v.setTextColor(R.id.wl_text, ink);
        }
        v.setContentDescription(R.id.wl_root, q.t("Слухати й показати текст", "Слушать и показать текст", "Listen and show the text"));
        v.setOnClickPendingIntent(R.id.wl_root, PendingIntent.getActivity(c, 1, ListenActivity.intent(c),
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
        m.updateAppWidget(id, v);
    }
}
