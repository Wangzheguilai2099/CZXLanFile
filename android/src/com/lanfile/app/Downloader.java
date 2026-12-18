package com.lanfile.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ContentValues;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.MediaStore;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.io.OutputStream;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * 应用内下载：进度 + 实时速度 + 可取消。
 * Android 10+ 写入公共 Download/成长虾局域网文件管家（MediaStore，无需权限）；
 * 旧系统写入应用专属外部 Download 目录（免存储权限）。
 *
 * 两种展示方式：
 * - 传 watch=null：弹窗显示（预览页用）；
 * - 传 watch：由调用方在自己的界面里画进度条（浏览页顶部常驻进度条，不怕被弹窗遮住或误关）。
 */
public class Downloader {

    /** 下载进度回调，全部在主线程调用。 */
    public interface Watch {
        void onProgress(int pct, String text);

        void onEnd(boolean ok, String savedTo, String err);
    }

    public static void download(final Activity act, final String path,
                                final String displayName, final long sizeHint) {
        download(act, path, displayName, sizeHint, null, new AtomicBoolean(false));
    }

    public static void download(final Activity act, final String path,
                                final String displayName, final long sizeHint,
                                final Watch watch, final AtomicBoolean cancel) {
        final String safe = displayName == null ? "download"
                : displayName.replaceAll("[\\\\/:*?\"<>|]", "_");
        final long[] lastTick = {0L};
        final long[] lastDone = {0L};
        final Uri[] uriHolder = {null};
        final File[] fileHolder = {null};
        final String[] where = {""};
        OutputStream out;
        try {
            if (Build.VERSION.SDK_INT >= 29) {
                ContentValues cv = new ContentValues();
                cv.put(MediaStore.Downloads.DISPLAY_NAME, safe);
                cv.put(MediaStore.Downloads.MIME_TYPE, guessMime(safe));
                cv.put(MediaStore.Downloads.RELATIVE_PATH,
                        Environment.DIRECTORY_DOWNLOADS + "/成长虾局域网文件管家");
                Uri uri = act.getContentResolver().insert(
                        MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv);
                if (uri == null) throw new Exception("无法创建下载文件");
                uriHolder[0] = uri;
                out = act.getContentResolver().openOutputStream(uri);
                if (out == null) throw new Exception("无法写入下载文件");
                where[0] = "Download/成长虾局域网文件管家/" + safe;
            } else {
                File dir = App.appDownloadDir(act);
                File f = new File(dir, safe);
                int n = 1;
                while (f.exists()) {
                    int dot = safe.lastIndexOf('.');
                    String b = dot > 0 ? safe.substring(0, dot) : safe;
                    String e = dot > 0 ? safe.substring(dot) : "";
                    f = new File(dir, b + "(" + n + ")" + e);
                    n++;
                }
                fileHolder[0] = f;
                out = new java.io.FileOutputStream(f);
                where[0] = f.getAbsolutePath();
            }
        } catch (Exception e) {
            String m = "无法创建下载文件：" + (e.getMessage() == null ? "未知错误" : e.getMessage());
            Toast.makeText(act, m, Toast.LENGTH_LONG).show();
            if (watch != null) watch.onEnd(false, "", m);
            return;
        }

        final ProgressBar bar;
        final TextView msg;
        final AlertDialog dlg;
        if (watch == null) {
            bar = new ProgressBar(act, null, android.R.attr.progressBarStyleHorizontal);
            bar.setMax(100);
            bar.setProgress(0);
            msg = Ui.text(act, "准备下载…", 12f, Ui.SUB);
            LinearLayout box = new LinearLayout(act);
            box.setOrientation(LinearLayout.VERTICAL);
            int pad = Ui.dp(act, 20);
            box.setPadding(pad, Ui.dp(act, 14), pad, Ui.dp(act, 6));
            box.addView(bar, new LinearLayout.LayoutParams(-1, Ui.dp(act, 16)));
            msg.setPadding(0, Ui.dp(act, 8), 0, 0);
            box.addView(msg);
            dlg = new AlertDialog.Builder(act)
                    .setTitle(safe)
                    .setView(box)
                    .setCancelable(false)
                    .setNegativeButton("取消", (d, w) -> cancel.set(true))
                    .create();
            dlg.show();
        } else {
            bar = null;
            msg = null;
            dlg = null;
            watch.onProgress(0, "准备下载 " + safe + " …");
        }

        final OutputStream fout = out;
        TransferService.start(act);
        new Thread(() -> {
            boolean ok = false;
            String err = null;
            try {
                Api.downloadToStream(Api.rawUrl(path, true), fout, (done, total) -> {
                    long now = System.currentTimeMillis();
                    if (now - lastTick[0] < 400 && done < total) return;
                    long dt = now - lastTick[0];
                    long dd = done - lastDone[0];
                    lastTick[0] = now;
                    lastDone[0] = done;
                    final long speed = dt > 0 ? dd * 1000L / dt : 0L;
                    final int pct = total > 0 ? (int) (done * 100 / total) : 0;
                    final String text = Ui.size(done) + (total > 0 ? " / " + Ui.size(total) : "")
                            + (speed > 0 ? "    " + Ui.size(speed) + "/s" : "");
                    act.runOnUiThread(() -> {
                        if (bar != null) {
                            bar.setProgress(pct);
                            msg.setText(text);
                        } else {
                            watch.onProgress(pct, safe + "  " + text);
                        }
                    });
                }, cancel);
                ok = true;
            } catch (Exception e) {
                err = e.getMessage() == null ? "下载失败" : e.getMessage();
            } finally {
                TransferService.stop(act);
            }
            final boolean fok = ok;
            final String ferr = err;
            act.runOnUiThread(() -> {
                if (dlg != null && dlg.isShowing()) dlg.dismiss();
                if (fok) {
                    Toast.makeText(act, "已保存到 " + where[0], Toast.LENGTH_LONG).show();
                    if (watch != null) watch.onEnd(true, where[0], null);
                } else if (cancel.get()) {
                    if (uriHolder[0] != null) act.getContentResolver().delete(uriHolder[0], null, null);
                    if (fileHolder[0] != null) fileHolder[0].delete();
                    Toast.makeText(act, "已取消下载", Toast.LENGTH_SHORT).show();
                    if (watch != null) watch.onEnd(false, "", "已取消");
                } else {
                    if (uriHolder[0] != null) act.getContentResolver().delete(uriHolder[0], null, null);
                    if (fileHolder[0] != null) fileHolder[0].delete();
                    Toast.makeText(act, "下载失败：" + ferr, Toast.LENGTH_LONG).show();
                    if (watch != null) watch.onEnd(false, "", ferr);
                }
            });
        }).start();
    }

    static String guessMime(String name) {
        try {
            String ext = "";
            int dot = name.lastIndexOf('.');
            if (dot >= 0) ext = name.substring(dot + 1);
            String m = android.webkit.MimeTypeMap.getSingleton()
                    .getMimeTypeFromExtension(ext.toLowerCase());
            return m != null ? m : "application/octet-stream";
        } catch (Exception e) {
            return "application/octet-stream";
        }
    }
}
