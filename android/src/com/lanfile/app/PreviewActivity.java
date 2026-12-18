package com.lanfile.app;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Matrix;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.app.DownloadManager;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.MediaController;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.VideoView;

import org.json.JSONObject;

import java.util.HashMap;
import java.util.Map;

/** 预览：图片（可缩放）、文本、视频、音频。 */
public class PreviewActivity extends Activity {

    private String path;
    private String kind;
    private String name;
    private long size;
    private LinearLayout stage;
    private ProgressBar loading;
    private TextView titleView;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        App.load(this);
        path = getIntent().getStringExtra("path");
        kind = getIntent().getStringExtra("kind");
        name = getIntent().getStringExtra("name");
        size = getIntent().getLongExtra("size", 0);
        Ui.statusBar(this, Ui.BG, true);
        setContentView(buildUi());
        dispatch();
    }

    private View buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Ui.BG);

        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setBackgroundColor(Ui.WHITE);
        header.setPadding(Ui.dp(this, 12), Ui.dp(this, 12), Ui.dp(this, 12), Ui.dp(this, 12));

        TextView back = Ui.text(this, "‹", 26f, Ui.TEXT);
        back.setGravity(Gravity.CENTER);
        back.setLayoutParams(new LinearLayout.LayoutParams(Ui.dp(this, 34), Ui.dp(this, 34)));
        back.setOnClickListener(v -> finish());
        header.addView(back);

        LinearLayout titles = new LinearLayout(this);
        titles.setOrientation(LinearLayout.VERTICAL);
        titles.setPadding(Ui.dp(this, 4), 0, 0, 0);
        titleView = Ui.text(this, name == null ? "" : name, 15f, Ui.TEXT);
        titleView.setTypeface(Typeface.DEFAULT_BOLD);
        titleView.setSingleLine(true);
        titleView.setEllipsize(android.text.TextUtils.TruncateAt.MIDDLE);
        TextView sub = Ui.text(this, App.deviceName + " · " + App.host + ":" + App.port
                + " · " + Ui.size(size), 11f, Ui.SUB);
        titles.addView(titleView);
        titles.addView(sub);
        header.addView(titles, new LinearLayout.LayoutParams(0, -2, 1f));

        if ("video".equals(kind) || "audio".equals(kind)) {
            TextView ext = Ui.text(this, "外部播放", 13f, Ui.PRIMARY);
            ext.setPadding(Ui.dp(this, 12), Ui.dp(this, 6), Ui.dp(this, 12), Ui.dp(this, 6));
            ext.setBackground(Ui.roundStroke(android.graphics.Color.parseColor("#EAF0FF"), Ui.dp(this, 9),
                    android.graphics.Color.parseColor("#D6E2FF"), Ui.dp(this, 1)));
            LinearLayout.LayoutParams elp = new LinearLayout.LayoutParams(-2, -2);
            elp.rightMargin = Ui.dp(this, 6);
            ext.setLayoutParams(elp);
            ext.setOnClickListener(v -> openExternal());
            header.addView(ext);
        }

        TextView dl = Ui.text(this, "下载", 13f, Ui.PRIMARY);
        dl.setPadding(Ui.dp(this, 12), Ui.dp(this, 6), Ui.dp(this, 12), Ui.dp(this, 6));
        dl.setBackground(Ui.roundStroke(android.graphics.Color.parseColor("#EAF0FF"), Ui.dp(this, 9),
                android.graphics.Color.parseColor("#D6E2FF"), Ui.dp(this, 1)));
        dl.setOnClickListener(v -> download());
        header.addView(dl);
        root.addView(header);

        loading = new ProgressBar(this);
        loading.setIndeterminate(true);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, Ui.dp(this, 3));
        loading.setLayoutParams(lp);
        root.addView(loading);

        stage = new LinearLayout(this);
        stage.setOrientation(LinearLayout.VERTICAL);
        stage.setLayoutParams(new LinearLayout.LayoutParams(-1, 0, 1f));
        root.addView(stage);

        return root;
    }

    private void dispatch() {
        if ("image".equals(kind)) loadImage();
        else if ("text".equals(kind)) loadText();
        else if ("video".equals(kind) || "audio".equals(kind)) loadMedia();
        else {
            loading.setVisibility(View.GONE);
            TextView t = Ui.text(this, "这个类型暂不支持预览", 14f, Ui.SUB);
            t.setGravity(Gravity.CENTER);
            stage.addView(t, new LinearLayout.LayoutParams(-1, -1));
        }
    }

    private String rawUrl() {
        return Api.rawUrl(path, false);
    }

    // ---------------- 图片 ----------------
    private void loadImage() {
        final ZoomImage iv = new ZoomImage(this);
        iv.setLayoutParams(new LinearLayout.LayoutParams(-1, -1));
        iv.setBackgroundColor(android.graphics.Color.parseColor("#0B0D12"));
        stage.addView(iv);

        new Thread(() -> {
            try {
                Bitmap bm = Api.bitmap(rawUrl());
                if (bm == null) throw new Exception("图片解码失败");
                runOnUiThread(() -> {
                    loading.setVisibility(View.GONE);
                    iv.setBitmap(bm);
                });
            } catch (Exception e) {
                runOnUiThread(() -> fail(e));
            }
        }).start();
    }

    /** 支持双指缩放与拖动的图片视图。 */
    static class ZoomImage extends ImageView {
        private final Matrix matrix = new Matrix();
        private final ScaleGestureDetector scaleDetector;
        private float lastX, lastY;
        private boolean dragging;
        private int bmpW = 1, bmpH = 1;
        private boolean fitted;

        ZoomImage(Context c) {
            super(c);
            setScaleType(ScaleType.MATRIX);
            scaleDetector = new ScaleGestureDetector(c, new ScaleGestureDetector.SimpleOnScaleGestureListener() {
                @Override
                public boolean onScale(ScaleGestureDetector d) {
                    matrix.postScale(d.getScaleFactor(), d.getScaleFactor(),
                            d.getFocusX(), d.getFocusY());
                    setImageMatrix(matrix);
                    return true;
                }
            });
        }

        void setBitmap(Bitmap bm) {
            bmpW = bm.getWidth();
            bmpH = bm.getHeight();
            setImageBitmap(bm);
            fitted = false;
            fit();
        }

        private void fit() {
            if (bmpW <= 0 || bmpH <= 0 || getWidth() == 0) return;
            float s = Math.min((float) getWidth() / bmpW, (float) getHeight() / bmpH);
            matrix.reset();
            matrix.postScale(s, s);
            matrix.postTranslate((getWidth() - bmpW * s) / 2f, (getHeight() - bmpH * s) / 2f);
            setImageMatrix(matrix);
            fitted = true;
        }

        @Override
        protected void onSizeChanged(int w, int h, int ow, int oh) {
            super.onSizeChanged(w, h, ow, oh);
            if (!fitted) fit();
        }

        @Override
        public boolean onTouchEvent(MotionEvent e) {
            scaleDetector.onTouchEvent(e);
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    lastX = e.getX();
                    lastY = e.getY();
                    dragging = true;
                    break;
                case MotionEvent.ACTION_MOVE:
                    if (dragging && e.getPointerCount() == 1) {
                        float dx = e.getX() - lastX;
                        float dy = e.getY() - lastY;
                        matrix.postTranslate(dx, dy);
                        setImageMatrix(matrix);
                        lastX = e.getX();
                        lastY = e.getY();
                    }
                    break;
                case MotionEvent.ACTION_UP:
                case MotionEvent.ACTION_CANCEL:
                    dragging = false;
                    break;
                default:
                    break;
            }
            return true;
        }
    }

    // ---------------- 文本 ----------------
    private void loadText() {
        final ScrollView sc = new ScrollView(this);
        sc.setLayoutParams(new LinearLayout.LayoutParams(-1, -1));
        sc.setPadding(Ui.dp(this, 16), Ui.dp(this, 14), Ui.dp(this, 16), Ui.dp(this, 14));
        sc.setBackgroundColor(Ui.WHITE);
        stage.addView(sc);

        new Thread(() -> {
            try {
                JSONObject r = Api.get("/api/text?path=" + Api.enc(path));
                String text = r.optString("text", "");
                boolean truncated = r.optBoolean("truncated", false);
                runOnUiThread(() -> {
                    loading.setVisibility(View.GONE);
                    TextView tv = new TextView(this);
                    tv.setText(text + (truncated ? "\n\n…（文件较大，仅显示开头部分）" : ""));
                    tv.setTextSize(13f);
                    tv.setTextColor(Ui.TEXT);
                    tv.setTypeface(Typeface.MONOSPACE);
                    tv.setTextIsSelectable(true);
                    tv.setLineSpacing(Ui.dp(this, 4), 1f);
                    sc.addView(tv);
                });
            } catch (Exception e) {
                runOnUiThread(() -> fail(e));
            }
        }).start();
    }

    // ---------------- 视频 / 音频 ----------------
    /** 自动缓存兜底的上限：超过这个体积只提示下载，不占手机空间。 */
    private static final long LOCAL_LIMIT = 3L * 1024 * 1024 * 1024;
    /** 在线播放多久没准备就绪，判定流播走不通，转本地缓存。 */
    private static final long PREPARE_TIMEOUT_MS = 8000L;

    private boolean triedLocal = false;
    private boolean prepared = false;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private Runnable timeoutTask;

    private void loadMedia() {
        final VideoView vv = new VideoView(this);
        vv.setLayoutParams(new LinearLayout.LayoutParams(-1, -1));
        vv.setBackgroundColor(android.graphics.Color.parseColor("#0B0D12"));
        stage.addView(vv);

        MediaController mc = new MediaController(this);
        mc.setAnchorView(vv);
        vv.setMediaController(mc);

        vv.setOnPreparedListener(mp -> {
            prepared = true;
            cancelTimeout();
            loading.setVisibility(View.GONE);
            vv.start();
        });
        vv.setOnCompletionListener(mp -> Ui.toast(this, "播放完毕"));
        vv.setOnErrorListener((mp, what, extra) -> {
            cancelTimeout();
            onMediaError(what, extra);
            return true;   // 已自行处理，避免系统再弹默认错误框
        });

        try {
            Map<String, String> headers = new HashMap<>();
            headers.put("Authorization", "Bearer " + App.token);
            vv.setVideoURI(Uri.parse(App.baseUrl() + rawUrl()), headers);
            vv.requestFocus();
        } catch (Exception e) {
            fail(e);
            return;
        }
        // 有些机型（尤其华为/EMUI）流播失败时既不报错也不回调，界面就是一直黑屏，
        // 所以这里加一个看门狗：超时未就绪即认为流播不可用。
        cancelTimeout();
        timeoutTask = () -> {
            if (prepared || triedLocal) return;
            triedLocal = true;
            try {
                vv.stopPlayback();
            } catch (Exception ignored) {
            }
            playFromCache("在线播放超时");
        };
        ui.postDelayed(timeoutTask, PREPARE_TIMEOUT_MS);
    }

    private void cancelTimeout() {
        if (timeoutTask != null) {
            ui.removeCallbacks(timeoutTask);
            timeoutTask = null;
        }
    }

    @Override
    protected void onDestroy() {
        cancelTimeout();
        super.onDestroy();
    }

    private static String errText(int what, int extra) {
        switch (extra) {
            case -1004:
                return "网络读取失败（IO）";
            case -1005:
                return "连接被断开";
            case -1006:
                return "连接超时";
            case -1007:
            case -1010:
            case -110:
                return "视频编码不被本机支持";
            case -1002:
                return "视频容器格式不支持";
            case -1015:
                return "不支持的数据格式";
            default:
                return "播放出错（what=" + what + "，extra=" + extra + "）";
        }
    }

    private void onMediaError(int what, int extra) {
        String desc = errText(what, extra);
        if (!triedLocal && size > 0 && size <= LOCAL_LIMIT) {
            triedLocal = true;
            playFromCache(desc);
            return;
        }
        showPlayError(desc);
    }

    /** 兜底：把文件整段下载到应用缓存，用本地文件再播一次（绕过 HTTP 与协议问题）。 */
    private void playFromCache(String reason) {
        Ui.toast(this, "在线播放失败：" + reason + "，正在下载到本机后重试");
        loading.setVisibility(View.VISIBLE);
        titleView.setText("正在缓存…");

        final String safeName = (name == null ? "video" : name).replaceAll("[^a-zA-Z0-9._\\-\\u4e00-\\u9fa5]", "_");

        // 优先放到外部私有缓存（空间大），没有就退回内部缓存
        java.io.File dir = getExternalCacheDir();
        if (dir == null) dir = getCacheDir();
        // 清掉上一次的临时缓存，避免占满
        java.io.File[] olds = dir.listFiles();
        if (olds != null) {
            for (java.io.File o : olds) {
                if (o.getName().startsWith("play_")) o.delete();
            }
        }
        if (size > 0 && dir.getUsableSpace() < size + 32L * 1024 * 1024) {
            showPlayError("手机剩余空间不足，无法缓存这个视频（需 " + Ui.size(size) + "）");
            return;
        }
        final java.io.File cache = new java.io.File(dir, "play_" + Math.abs(path.hashCode()) + "_" + safeName);

        new Thread(() -> {
            try {
                Api.downloadTo(Api.rawUrl(path, false), cache, (done, total) -> runOnUiThread(() -> {
                    if (total > 0) titleView.setText("缓存中 " + (done * 100 / total) + "%");
                    else titleView.setText("缓存中 " + Ui.size(done));
                }));
                runOnUiThread(() -> {
                    loading.setVisibility(View.GONE);
                    titleView.setText(name == null ? "视频" : name);
                    stage.removeAllViews();
                    final VideoView vv = new VideoView(this);
                    vv.setLayoutParams(new LinearLayout.LayoutParams(-1, -1));
                    vv.setBackgroundColor(android.graphics.Color.parseColor("#0B0D12"));
                    MediaController mc = new MediaController(this);
                    mc.setAnchorView(vv);
                    vv.setMediaController(mc);
                    vv.setVideoPath(cache.getAbsolutePath());
                    vv.setOnPreparedListener(mp -> vv.start());
                    vv.setOnErrorListener((mp, w, e) -> {
                        showPlayError("本机解码失败：" + errText(w, e));
                        return true;
                    });
                    stage.addView(vv);
                    vv.requestFocus();
                    Ui.toast(this, "已切换为本地缓存播放");
                });
            } catch (Exception e) {
                cache.delete();
                runOnUiThread(() -> showPlayError("下载失败：" + (e.getMessage() == null ? "未知错误" : e.getMessage())));
            }
        }).start();
    }

    private void showPlayError(String desc) {
        fail(new Exception(desc));
    }

    private void fail(Exception e) {
        loading.setVisibility(View.GONE);
        stage.removeAllViews();
        String msg = e.getMessage() == null ? "加载失败" : e.getMessage();
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setLayoutParams(new LinearLayout.LayoutParams(-1, -1));

        TextView t = Ui.text(this, "无法预览\n" + msg, 14f, Ui.DANGER);
        t.setGravity(Gravity.CENTER);
        box.addView(t);

        TextView retry = Ui.text(this, "重试", 14f, Ui.PRIMARY);
        retry.setGravity(Gravity.CENTER);
        retry.setPadding(Ui.dp(this, 16), Ui.dp(this, 8), Ui.dp(this, 16), Ui.dp(this, 8));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
        lp.topMargin = Ui.dp(this, 12);
        retry.setLayoutParams(lp);
        retry.setBackground(Ui.round(android.graphics.Color.parseColor("#EAF0FF"), Ui.dp(this, 9)));
        retry.setOnClickListener(v -> {
            stage.removeAllViews();
            box.setVisibility(View.GONE);
            loading.setVisibility(View.VISIBLE);
            dispatch();
        });
        box.addView(retry);

        if ("video".equals(kind) || "audio".equals(kind)) {
            TextView extBtn = Ui.text(this, "用其他播放器打开", 14f, Ui.PRIMARY);
            extBtn.setGravity(Gravity.CENTER);
            extBtn.setPadding(Ui.dp(this, 18), Ui.dp(this, 10), Ui.dp(this, 18), Ui.dp(this, 10));
            LinearLayout.LayoutParams lp3 = new LinearLayout.LayoutParams(-2, -2);
            lp3.topMargin = Ui.dp(this, 10);
            extBtn.setLayoutParams(lp3);
            extBtn.setBackground(Ui.round(android.graphics.Color.parseColor("#EAF0FF"), Ui.dp(this, 9)));
            extBtn.setOnClickListener(v -> openExternal());
            box.addView(extBtn);
        }

        TextView dlBtn = Ui.text(this, "下载到手机", 14f, Ui.SUB);
        dlBtn.setGravity(Gravity.CENTER);
        dlBtn.setPadding(Ui.dp(this, 16), Ui.dp(this, 8), Ui.dp(this, 16), Ui.dp(this, 8));
        LinearLayout.LayoutParams lp2 = new LinearLayout.LayoutParams(-2, -2);
        lp2.topMargin = Ui.dp(this, 8);
        dlBtn.setLayoutParams(lp2);
        dlBtn.setOnClickListener(v -> download());
        box.addView(dlBtn);

        stage.addView(box);
    }

    /**
     * 把视频/音频交给手机上的第三方播放器直接打开网络地址。
     * MX Player、VLC 这类播放器能直接吃 http 地址，而且对 moov 在文件尾部的 mp4、
     * HEVC/AV1 的解码、字幕与拖动支持都比系统 MediaPlayer 强得多。
     * 令牌已经放在 URL 的 tk 参数里，播放器不需要额外请求头。
     */
    private void openExternal() {
        if (!("video".equals(kind) || "audio".equals(kind))) return;
        try {
            Uri u = Uri.parse(App.baseUrl() + rawUrl());
            Intent i = new Intent(Intent.ACTION_VIEW);
            i.setDataAndType(u, "video".equals(kind) ? "video/*" : "audio/*");
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(Intent.createChooser(i, "选择播放器"));
        } catch (Exception e) {
            Ui.toast(this, "没有能打开网络视频的播放器，建议安装 MX Player 或 VLC");
        }
    }

    private void download() {
        // 统一走应用内进度弹窗（百分比/速度/取消），不再只依赖系统通知栏
        Downloader.download(this, path, name, size);
    }
}
