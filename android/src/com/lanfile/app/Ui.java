package com.lanfile.app;

import android.app.Activity;
import android.content.Context;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.util.TypedValue;
import android.view.View;
import android.view.Window;
import android.widget.TextView;
import android.widget.Toast;

/** 统一的视觉规范与小工具。 */
public class Ui {

    public static final int BG = Color.parseColor("#F3F5F9");
    public static final int WHITE = Color.WHITE;
    public static final int PRIMARY = Color.parseColor("#2F6BFF");
    public static final int TEXT = Color.parseColor("#12161F");
    public static final int SUB = Color.parseColor("#6B7488");
    public static final int LINE = Color.parseColor("#E4E9F2");
    public static final int DANGER = Color.parseColor("#E5484D");
    public static final int OK = Color.parseColor("#12A150");

    public static int dp(Context c, float v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v,
                c.getResources().getDisplayMetrics());
    }

    public static GradientDrawable round(int color, int radiusPx) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(radiusPx);
        return d;
    }

    public static GradientDrawable roundStroke(int color, int radiusPx, int strokeColor, int widthPx) {
        GradientDrawable d = round(color, radiusPx);
        d.setStroke(widthPx, strokeColor);
        return d;
    }

    public static GradientDrawable circle(int color) {
        GradientDrawable d = new GradientDrawable();
        d.setShape(GradientDrawable.OVAL);
        d.setColor(color);
        return d;
    }

    public static TextView text(Context c, String s, float sp, int color) {
        TextView t = new TextView(c);
        t.setText(s);
        t.setTextSize(sp);
        t.setTextColor(color);
        t.setIncludeFontPadding(false);
        return t;
    }

    public static void statusBar(Activity a, int color, boolean lightIcons) {
        Window w = a.getWindow();
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
            w.setStatusBarColor(color);
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            View dv = w.getDecorView();
            int flags = dv.getSystemUiVisibility();
            if (lightIcons) flags &= ~View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            else flags |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
            dv.setSystemUiVisibility(flags);
        }
    }

    public static void toast(Context c, String msg) {
        Toast.makeText(c, msg, Toast.LENGTH_SHORT).show();
    }

    /** 文件类型徽标：彩色圆角方块 + 类型缩写。 */
    public static View badge(Context c, String kind, int sizeDp) {
        String label;
        int color;
        switch (kind == null ? "file" : kind) {
            case "dir":
                label = "夹"; color = Color.parseColor("#FFB020"); break;
            case "image":
                label = "图"; color = Color.parseColor("#7C5CFF"); break;
            case "video":
                label = "视"; color = Color.parseColor("#E5484D"); break;
            case "audio":
                label = "音"; color = Color.parseColor("#F76B15"); break;
            case "pdf":
                label = "PDF"; color = Color.parseColor("#D93B3B"); break;
            case "doc":
                label = "文"; color = Color.parseColor("#3E7BFA"); break;
            case "archive":
                label = "压"; color = Color.parseColor("#8F6A3D"); break;
            case "apk":
                label = "APK"; color = Color.parseColor("#00A86B"); break;
            case "text":
                label = "TXT"; color = Color.parseColor("#0E9F6E"); break;
            case "exe":
                label = "EXE"; color = Color.parseColor("#5B6B85"); break;
            default:
                label = "文"; color = Color.parseColor("#8492A6"); break;
        }
        TextView t = new TextView(c);
        t.setText(label);
        t.setTextColor(Color.WHITE);
        t.setTextSize(label.length() > 2 ? 9f : 12f);
        t.setGravity(android.view.Gravity.CENTER);
        t.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        t.setIncludeFontPadding(false);
        int s = dp(c, sizeDp);
        t.setLayoutParams(new android.view.ViewGroup.LayoutParams(s, s));
        t.setBackground(round(color, dp(c, 9)));
        return t;
    }

    public static String size(long bytes) {
        if (bytes < 1024) return bytes + " B";
        double k = bytes / 1024.0;
        if (k < 1024) return String.format("%.0f KB", k);
        double m = k / 1024.0;
        if (m < 1024) return String.format("%.1f MB", m);
        return String.format("%.2f GB", m / 1024.0);
    }

    public static String time(long ts) {
        java.text.SimpleDateFormat f = new java.text.SimpleDateFormat("yyyy-MM-dd HH:mm");
        return f.format(new java.util.Date(ts * 1000L));
    }

    public static String relTime(long ts) {
        long now = System.currentTimeMillis() / 1000L;
        long d = now - ts;
        if (d < 60) return "刚刚";
        if (d < 3600) return (d / 60) + " 分钟前";
        if (d < 86400) return (d / 3600) + " 小时前";
        if (d < 86400 * 7) return (d / 86400) + " 天前";
        return new java.text.SimpleDateFormat("yyyy-MM-dd").format(new java.util.Date(ts * 1000L));
    }
}
