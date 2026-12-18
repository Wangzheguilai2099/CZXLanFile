package com.lanfile.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.provider.OpenableColumns;
import android.text.InputType;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.AdapterView;
import android.widget.BaseAdapter;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ProgressBar;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

/** 文件浏览主界面：列表、预览、下载、上传、改名、删除。 */
public class BrowseActivity extends Activity {

    private static final int REQ_PICK = 1001;

    static class Item {
        String name = "";
        String path = "";
        String kind = "file";
        boolean isDir;
        long size;
        long mtime;
        int count;

        static Item from(JSONObject o) {
            Item it = new Item();
            it.name = o.optString("name", "");
            it.path = o.optString("path", "");
            it.kind = o.optString("kind", "file");
            it.isDir = o.optBoolean("is_dir", false);
            it.size = o.optLong("size", 0);
            it.mtime = o.optLong("mtime", 0);
            it.count = o.optInt("count", 0);
            return it;
        }
    }

    private String currentPath = "";
    private String parentPath = "";
    private String viewTitle = "";
    private final List<Item> items = new ArrayList<>();
    private FileAdapter adapter;
    private TextView titleView;
    private TextView pathView;
    private TextView emptyView;
    private ProgressBar loading;
    private ListView listView;
    private static class PhoneFile {
        File f;
        JSONObject share;
        String rel;
    }

    private final List<PhoneFile> phoneRows = new ArrayList<>();
    private LinearLayout phoneTab;
    private LinearLayout phoneHeader;
    private TextView phoneStats;
    private int statTotal = -1, statUnsynced = -1, statSynced = -1;
    private boolean statsRunning = false;
    private int lastTapPos = -1;
    private long lastTapTime = 0L;
    private Runnable pendingTap;
    private final android.os.Handler tapHandler = new android.os.Handler(android.os.Looper.getMainLooper());
    private android.widget.FrameLayout contentBox;
    private android.widget.LinearLayout browserPanel;
    private ListView browserList;
    private TextView browserPath;
    private final List<File> browserKids = new ArrayList<>();
    private File browserDir;
    private String browserRemote = "";
    private File browserRoot;
    private int sortMode = 0; // 0 名称 1 时间 2 大小 3 类型
    private boolean showHidden = false;
    private int loadSeq = 0;

    // 三 Tab：0=电脑文件 1=手机共享 2=本地下载
    private LinearLayout tabBar;
    private TextView tabPc, tabPhone, tabLocal;
    private ListView phoneListView;
    private TextView phoneEmptyView;
    private LinearLayout bottomBar;
    private final List<JSONObject> phoneShares = new ArrayList<>();
    private PhoneShareAdapter phoneAdapter;
    private final List<Integer> phoneShareIdx = new ArrayList<>();
    private int tabMode = 0;
    private boolean loadingOn = false;

    // 本地下载 Tab
    static class LocalEntry {
        String name = "";
        long size;
        long mtime;
        Uri uri;
        File file;      // MediaStore 条目为 null
        boolean vault;
        String folder = "";
    }

    private static final String DL_FOLDER = "成长虾局域网文件管家";
    private ListView localListView;
    private TextView localEmptyView;
    private LocalAdapter localAdapter;
    private final List<LocalEntry> localEntries = new ArrayList<>();

    // 下载进度条（顶部常驻，不依赖弹窗）
    private LinearLayout dlBanner;
    private ProgressBar dlBar;
    private TextView dlText;
    private AtomicBoolean dlCancel;

    private final android.os.Handler hbHandler = new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable hbTask = new Runnable() {
        @Override public void run() {
            new Thread(() -> {
                try { Api.get("/api/heartbeat"); } catch (Exception ignored) {}
            }).start();
            hbHandler.postDelayed(this, 15000);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Ui.statusBar(this, Ui.WHITE, true);
        App.load(this);
        App.ensureDefaultShare(this);
        setContentView(buildUi());
        loadRoots();
        hbHandler.postDelayed(hbTask, 6000);
    }

    @Override
    protected void onDestroy() {
        hbHandler.removeCallbacks(hbTask);
        super.onDestroy();
    }

    // ---------------- 界面 ----------------
    private View buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Ui.BG);

        // 顶栏
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setBackgroundColor(Ui.WHITE);
        header.setPadding(Ui.dp(this, 12), Ui.dp(this, 12), Ui.dp(this, 12), Ui.dp(this, 12));

        TextView back = Ui.text(this, "‹", 26f, Ui.TEXT);
        back.setGravity(Gravity.CENTER);
        back.setLayoutParams(new LinearLayout.LayoutParams(Ui.dp(this, 34), Ui.dp(this, 34)));
        back.setOnClickListener(v -> goUp());
        header.addView(back);

        LinearLayout titles = new LinearLayout(this);
        titles.setOrientation(LinearLayout.VERTICAL);
        titles.setPadding(Ui.dp(this, 4), 0, 0, 0);
        titleView = Ui.text(this, App.friendlyPcName(App.deviceName), 16f, Ui.TEXT);
        titleView.setTypeface(Typeface.DEFAULT_BOLD);
        pathView = Ui.text(this, App.host + ":" + App.port, 11f, Ui.SUB);
        pathView.setSingleLine(true);
        pathView.setEllipsize(android.text.TextUtils.TruncateAt.MIDDLE);
        titles.addView(titleView);
        titles.addView(pathView);
        header.addView(titles, new LinearLayout.LayoutParams(0, -2, 1f));

        loading = new ProgressBar(this);
        loading.setIndeterminate(true);
        LinearLayout.LayoutParams lp2 = new LinearLayout.LayoutParams(Ui.dp(this, 22), Ui.dp(this, 22));
        loading.setLayoutParams(lp2);
        loading.setVisibility(View.GONE);
        header.addView(loading);

        TextView more = Ui.text(this, "⋮", 22f, Ui.TEXT);
        more.setGravity(Gravity.CENTER);
        more.setLayoutParams(new LinearLayout.LayoutParams(Ui.dp(this, 36), Ui.dp(this, 36)));
        more.setOnClickListener(v -> showMenu(more));
        header.addView(more);
        root.addView(header);

        tabBar = buildTabBar();
        root.addView(tabBar);

        View line = new View(this);
        line.setBackgroundColor(Ui.LINE);
        root.addView(line, new LinearLayout.LayoutParams(-1, Ui.dp(this, 0.7f)));

        // 下载进度条：常驻在本页，不依赖弹窗，进来就能看到百分比/速度
        dlBanner = new LinearLayout(this);
        dlBanner.setOrientation(LinearLayout.HORIZONTAL);
        dlBanner.setGravity(Gravity.CENTER_VERTICAL);
        dlBanner.setBackgroundColor(Color.parseColor("#EEF4FF"));
        dlBanner.setPadding(Ui.dp(this, 12), Ui.dp(this, 7), Ui.dp(this, 12), Ui.dp(this, 7));
        dlBar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        dlBar.setMax(100);
        dlBar.setProgress(0);
        dlBanner.addView(dlBar, new LinearLayout.LayoutParams(0, Ui.dp(this, 10), 1f));
        dlText = Ui.text(this, "", 11.5f, Ui.PRIMARY);
        dlText.setPadding(Ui.dp(this, 10), 0, Ui.dp(this, 8), 0);
        dlBanner.addView(dlText);
        TextView dlStop = Ui.text(this, "取消", 12f, Ui.DANGER);
        dlStop.setPadding(Ui.dp(this, 8), Ui.dp(this, 4), Ui.dp(this, 4), Ui.dp(this, 4));
        dlStop.setOnClickListener(v -> {
            if (dlCancel != null) dlCancel.set(true);
            dlText.setText("正在取消…");
        });
        dlBanner.addView(dlStop);
        dlBanner.setVisibility(View.GONE);
        root.addView(dlBanner);

        // 列表
        android.widget.FrameLayout content = new android.widget.FrameLayout(this);
        content.setLayoutParams(new LinearLayout.LayoutParams(-1, 0, 1f));
        this.contentBox = content;

        listView = new ListView(this);
        listView.setDivider(null);
        listView.setDividerHeight(0);
        listView.setCacheColorHint(Color.TRANSPARENT);
        listView.setPadding(Ui.dp(this, 12), Ui.dp(this, 8), Ui.dp(this, 12), Ui.dp(this, 8));
        listView.setClipToPadding(false);
        listView.setLayoutParams(new android.widget.FrameLayout.LayoutParams(-1, -1));
        adapter = new FileAdapter();
        listView.setAdapter(adapter);
        listView.setOnItemClickListener((AdapterView<?> p, View v, int pos, long id) -> onItemClick(items.get(pos)));
        listView.setOnItemLongClickListener((AdapterView<?> p, View v, int pos, long id) -> {
            onItemLong(items.get(pos));
            return true;
        });
        content.addView(listView);

        emptyView = Ui.text(this, "这一层没有文件", 13f, Ui.SUB);
        emptyView.setGravity(Gravity.CENTER);
        emptyView.setVisibility(View.GONE);
        emptyView.setLayoutParams(new android.widget.FrameLayout.LayoutParams(
                -2, -2, Gravity.CENTER));
        content.addView(emptyView);

        phoneListView = new ListView(this);
        phoneListView.setDivider(null);
        phoneListView.setDividerHeight(0);
        phoneListView.setCacheColorHint(Color.TRANSPARENT);
        phoneListView.setPadding(Ui.dp(this, 12), Ui.dp(this, 8), Ui.dp(this, 12), Ui.dp(this, 8));
        phoneListView.setClipToPadding(false);
        phoneListView.setLayoutParams(new android.widget.FrameLayout.LayoutParams(-1, -1));
        phoneAdapter = new PhoneShareAdapter();
        phoneListView.setAdapter(phoneAdapter);
        phoneListView.setOnItemClickListener((AdapterView<?> p, View v, int pos, long id) -> onPhoneShareRowTapped(pos));
        phoneListView.setOnItemLongClickListener((AdapterView<?> p, View v, int pos, long id) -> {
            phoneRowMenu(pos);
            return true;
        });
        // 顶部统计条：文件数 / 未同步 / 已同步 + 同步按钮
        phoneHeader = new LinearLayout(this);
        phoneHeader.setOrientation(LinearLayout.HORIZONTAL);
        phoneHeader.setGravity(Gravity.CENTER_VERTICAL);
        phoneHeader.setBackgroundColor(Ui.WHITE);
        phoneHeader.setPadding(Ui.dp(this, 14), Ui.dp(this, 8), Ui.dp(this, 10), Ui.dp(this, 8));
        phoneStats = Ui.text(this, "文件数 — · 未同步 — · 已同步 —", 12f, Ui.SUB);
        phoneHeader.addView(phoneStats, new LinearLayout.LayoutParams(0, -2, 1f));
        TextView btnSync = Ui.text(this, "同步", 12.5f, Ui.PRIMARY);
        btnSync.setTypeface(Typeface.DEFAULT_BOLD);
        btnSync.setPadding(Ui.dp(this, 12), Ui.dp(this, 5), Ui.dp(this, 6), Ui.dp(this, 5));
        btnSync.setOnClickListener(v -> syncAllShares());
        phoneHeader.addView(btnSync);

        phoneTab = new LinearLayout(this);
        phoneTab.setOrientation(LinearLayout.VERTICAL);
        phoneTab.setLayoutParams(new android.widget.FrameLayout.LayoutParams(-1, -1));
        phoneTab.addView(phoneHeader);
        phoneTab.addView(phoneListView, new LinearLayout.LayoutParams(-1, 0, 1f));
        phoneTab.setVisibility(View.GONE);
        content.addView(phoneTab);

        phoneEmptyView = Ui.text(this, "还没有共享文件夹\n点右上角 ⋮ →「共享文件夹到电脑」\n或把文件放进手机 CZX-DOWNLOAD 目录", 13f, Ui.SUB);
        phoneEmptyView.setGravity(Gravity.CENTER);
        phoneEmptyView.setVisibility(View.GONE);
        phoneEmptyView.setLayoutParams(new android.widget.FrameLayout.LayoutParams(-2, -2, Gravity.CENTER));
        content.addView(phoneEmptyView);

        localListView = new ListView(this);
        localListView.setDivider(null);
        localListView.setDividerHeight(0);
        localListView.setCacheColorHint(Color.TRANSPARENT);
        localListView.setPadding(Ui.dp(this, 12), Ui.dp(this, 8), Ui.dp(this, 12), Ui.dp(this, 8));
        localListView.setClipToPadding(false);
        localListView.setLayoutParams(new android.widget.FrameLayout.LayoutParams(-1, -1));
        localAdapter = new LocalAdapter();
        localListView.setAdapter(localAdapter);
        localListView.setOnItemClickListener((AdapterView<?> p, View v, int pos, long id) -> openLocalEntry(localEntries.get(pos)));
        localListView.setOnItemLongClickListener((AdapterView<?> p, View v, int pos, long id) -> {
            localMenu(localEntries.get(pos));
            return true;
        });
        localListView.setVisibility(View.GONE);
        content.addView(localListView);

        localEmptyView = Ui.text(this, "还没有下载文件\n在「电脑文件」里选文件 → 下载，就会出现在这里", 13f, Ui.SUB);
        localEmptyView.setGravity(Gravity.CENTER);
        localEmptyView.setVisibility(View.GONE);
        localEmptyView.setLayoutParams(new android.widget.FrameLayout.LayoutParams(-2, -2, Gravity.CENTER));
        content.addView(localEmptyView);

        root.addView(content);

        // 底部工具条：＋（上传/新建文件夹）、排序、刷新、设置
        bottomBar = new LinearLayout(this);
        bottomBar.setOrientation(LinearLayout.HORIZONTAL);
        bottomBar.setBackgroundColor(Ui.WHITE);
        bottomBar.setPadding(Ui.dp(this, 8), Ui.dp(this, 8), Ui.dp(this, 8), Ui.dp(this, 8));
        bottomBar.addView(tool("＋", this::showPlusMenu));
        bottomBar.addView(tool("排序", this::chooseSort));
        bottomBar.addView(tool("刷新", this::reloadCurrentTab));
        bottomBar.addView(tool("设置", this::showSettings));
        root.addView(bottomBar);

        View bottomLine = new View(this);
        bottomLine.setBackgroundColor(Ui.LINE);
        return root;
    }

    private View tool(String label, Runnable action) {
        TextView t = Ui.text(this, label, 13f, Ui.TEXT);
        t.setGravity(Gravity.CENTER);
        t.setPadding(0, Ui.dp(this, 10), 0, Ui.dp(this, 10));
        t.setLayoutParams(new LinearLayout.LayoutParams(0, -2, 1f));
        t.setOnClickListener(v -> action.run());
        return t;
    }

    // ---------------- 数据加载 ----------------
    private void setLoading(boolean on) {
        loadingOn = on;
        loading.setVisibility(on ? View.VISIBLE : View.GONE);
        if (on) emptyView.setVisibility(View.GONE);
    }

    private void showEmpty(String msg) {
        emptyView.setText(msg);
        emptyView.setVisibility(items.isEmpty() ? View.VISIBLE : View.GONE);
    }

    private void loadRoots() {
        final int seq = ++loadSeq;
        setLoading(true);
        new Thread(() -> {
            try {
                JSONObject r = Api.get("/api/roots");
                JSONArray roots = r.optJSONArray("roots");
                List<Item> list = new ArrayList<>();
                if (roots != null) {
                    for (int i = 0; i < roots.length(); i++) {
                        JSONObject o = roots.getJSONObject(i);
                        Item it = new Item();
                        it.name = o.optString("path", "");
                        it.path = o.optString("path", "");
                        it.isDir = true;
                        it.kind = "dir";
                        it.count = -1;
                        it.size = o.optLong("total", 0);
                        it.mtime = 0;
                        list.add(it);
                    }
                }
                runOnUiThread(() -> {
                    if (seq != loadSeq) return;
                    currentPath = "";
                    parentPath = "";
                    viewTitle = "全部磁盘";
                    titleView.setText(App.friendlyPcName(App.deviceName));
                    pathView.setText(App.host + ":" + App.port + " · 全部磁盘");
                    items.clear();
                    items.addAll(list);
                    adapter.notifyDataSetChanged();
                    setLoading(false);
                    showEmpty("电脑端没有共享任何目录，请检查 config.json");
                });
            } catch (Exception e) {
                fail(seq, e);
            }
        }).start();
    }

    private void loadDir(String path) {
        final int seq = ++loadSeq;
        setLoading(true);
        new Thread(() -> {
            try {
                String sort = sortMode == 1 ? "time" : sortMode == 2 ? "size"
                        : sortMode == 3 ? "type" : "name";
                JSONObject r = Api.get("/api/list?path=" + Api.enc(path) + "&sort=" + sort
                        + "&hidden=" + (showHidden ? "1" : "0"));
                JSONArray arr = r.optJSONArray("items");
                List<Item> list = new ArrayList<>();
                if (arr != null) {
                    for (int i = 0; i < arr.length(); i++) list.add(Item.from(arr.getJSONObject(i)));
                }
                String p = r.optString("path", path);
                String parent = r.optString("parent", "");
                String title = baseName(p);
                boolean writable = r.optBoolean("writable", true);
                runOnUiThread(() -> {
                    if (seq != loadSeq) return;
                    currentPath = p;
                    parentPath = parent;
                    viewTitle = title;
                    titleView.setText(App.friendlyPcName(App.deviceName));
                    pathView.setText(App.host + ":" + App.port + " · " + p);
                    items.clear();
                    items.addAll(list);
                    adapter.notifyDataSetChanged();
                    setLoading(false);
                    showEmpty("这个文件夹是空的");
                    if (!writable && App.allowWrite) {
                        // 权限问题：目标目录不可写
                        pathView.setText(App.host + ":" + App.port + " · " + p + "（电脑端对该目录无写权限）");
                    }
                });
            } catch (Exception e) {
                fail(seq, e);
            }
        }).start();
    }

    private void fail(int seq, Exception e) {
        runOnUiThread(() -> {
            if (seq != loadSeq) return;
            setLoading(false);
            String msg = e.getMessage() == null ? "加载失败" : e.getMessage();
            if (e instanceof Api.ApiException && ((Api.ApiException) e).status == 401) {
                App.forget(BrowseActivity.this);
                Ui.toast(BrowseActivity.this, "授权已失效，请重新配对");
                startActivity(new Intent(BrowseActivity.this, PairActivity.class));
                finish();
                return;
            }
            Ui.toast(BrowseActivity.this, msg);
            showEmpty(msg);
        });
    }

    private void reload() {
        if (currentPath.isEmpty()) loadRoots();
        else loadDir(currentPath);
    }

    private void goUp() {
        if (currentPath.isEmpty()) {
            // 已经在「磁盘列表」这一层，返回就是退出
            finish();
            return;
        }
        // parent 指向上级；盘符根（如 D:\）的上级就是磁盘列表
        if (parentPath != null && !parentPath.isEmpty()
                && !parentPath.equalsIgnoreCase(currentPath)) {
            loadDir(parentPath);
            return;
        }
        loadRoots();
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK) {
            goUp();
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }

    private static String baseName(String p) {
        if (p == null || p.isEmpty()) return "全部磁盘";
        String s = p.replace('\\', '/');
        while (s.endsWith("/")) s = s.substring(0, s.length() - 1);
        int i = s.lastIndexOf('/');
        String name = i >= 0 ? s.substring(i + 1) : s;
        if (name.length() == 2 && name.charAt(1) == ':') return name + " 盘";
        return name.isEmpty() ? p : name;
    }

    // ---------------- 交互 ----------------
    private void onItemClick(Item it) {
        if (it.isDir) {
            loadDir(it.path);
            return;
        }
        switch (it.kind) {
            case "image":
            case "text":
                openPreview(it);
                break;
            case "video":
            case "audio":
                playMedia(it);
                break;
            default:
                askDownload(it);
                break;
        }
    }

    /**
     * 视频/音频默认交给手机上的播放器打开：选择器里第一项是本应用内置播放，
     * 其余是 MX Player / VLC / 系统视频这类能直接吃 http 地址的应用。
     * 勾选"始终"之后系统会记住，下次点视频直接进选中的播放器。
     */
    private void playMedia(Item it) {
        Intent inner = new Intent(this, PreviewActivity.class);
        inner.putExtra("path", it.path);
        inner.putExtra("kind", it.kind);
        inner.putExtra("name", it.name);
        inner.putExtra("size", it.size);

        try {
            Intent ext = new Intent(Intent.ACTION_VIEW);
            ext.setDataAndType(Uri.parse(App.baseUrl() + Api.rawUrl(it.path, false)),
                    "video".equals(it.kind) ? "video/*" : "audio/*");
            ext.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            Intent chooser = Intent.createChooser(ext, "选择播放方式");
            chooser.putExtra(Intent.EXTRA_INITIAL_INTENTS, new Intent[]{inner});
            startActivity(chooser);
        } catch (Exception e) {
            startActivity(inner);
        }
    }

    private void openPreview(Item it) {
        Intent i = new Intent(this, PreviewActivity.class);
        i.putExtra("path", it.path);
        i.putExtra("kind", it.kind);
        i.putExtra("name", it.name);
        i.putExtra("size", it.size);
        startActivity(i);
    }

    private void askDownload(Item it) {
        new AlertDialog.Builder(this)
                .setTitle(it.name)
                .setMessage(Ui.size(it.size) + " · " + Ui.relTime(it.mtime) + "\n\n这个类型需要下载到手机后用本地应用打开。")
                .setPositiveButton("下载到手机", (d, w) -> download(it))
                .setNegativeButton("取消", null)
                .show();
    }

    private void download(final Item it) {
        if (dlCancel != null && dlText != null && dlBanner.getVisibility() == View.VISIBLE
                && !dlCancel.get()) {
            Ui.toast(this, "已有一个下载在进行，请等它结束或先点「取消」");
            return;
        }
        dlCancel = new AtomicBoolean(false);
        dlBanner.setVisibility(View.VISIBLE);
        dlBar.setProgress(0);
        dlText.setText("准备下载 " + it.name);
        // 顶部常驻进度条 + 完成后自动切到「本地下载」Tab，直接在应用里找到下载好的文件
        Downloader.download(this, it.path, it.name, it.size, new Downloader.Watch() {
            @Override
            public void onProgress(int pct, String text) {
                dlBar.setProgress(pct);
                dlText.setText(text);
            }

            @Override
            public void onEnd(boolean ok, String savedTo, String err) {
                dlBanner.postDelayed(() -> {
                    dlBanner.setVisibility(View.GONE);
                    if (ok) {
                        loadLocalDownloads();
                        Ui.toast(BrowseActivity.this, "已保存到 " + savedTo
                                + "，已切到「本地下载」");
                        switchTab(2);
                    }
                }, 600);
            }
        }, dlCancel);
    }

    private String guessMime(String name) {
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

    private void onItemLong(Item it) {
        List<String> ops = new ArrayList<>();
        List<Integer> ids = new ArrayList<>();
        if (!it.isDir) {
            ops.add("下载到手机");
            ids.add(0);
        }
        ops.add("重命名");
        ids.add(1);
        ops.add("删除");
        ids.add(2);
        ops.add("详细信息");
        ids.add(3);
        if ("video".equals(it.kind) || "audio".equals(it.kind)) {
            ops.add("应用内播放");
            ids.add(4);
        }

        new AlertDialog.Builder(this)
                .setTitle(it.name)
                .setItems(ops.toArray(new String[0]), (d, which) -> {
                    int id = ids.get(which);
                    if (id == 0) download(it);
                    else if (id == 1) rename(it);
                    else if (id == 2) confirmDelete(it);
                    else if (id == 4) openPreview(it);
                    else detail(it);
                })
                .show();
    }

    private void rename(Item it) {
        if (!App.allowDelete) {
            Ui.toast(this, "电脑端已关闭重命名权限");
            return;
        }
        EditText input = new EditText(this);
        input.setText(it.name);
        input.setSelection(it.name.length());
        LinearLayout box = new LinearLayout(this);
        box.setPadding(Ui.dp(this, 20), Ui.dp(this, 8), Ui.dp(this, 20), 0);
        box.addView(input);

        new AlertDialog.Builder(this)
                .setTitle("重命名")
                .setView(box)
                .setNegativeButton("取消", null)
                .setPositiveButton("确定", (d, w) -> {
                    String name = input.getText().toString().trim();
                    if (name.isEmpty() || name.equals(it.name)) return;
                    new Thread(() -> {
                        try {
                            JSONObject b = new JSONObject();
                            b.put("path", it.path);
                            b.put("new_name", name);
                            Api.post("/api/rename", b);
                            runOnUiThread(() -> {
                                Ui.toast(this, "已重命名");
                                reload();
                            });
                        } catch (Exception e) {
                            runOnUiThread(() -> Ui.toast(this, msg(e)));
                        }
                    }).start();
                })
                .show();
    }

    private void confirmDelete(Item it) {
        if (!App.allowDelete) {
            Ui.toast(this, "电脑端已关闭删除权限");
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle("删除「" + it.name + "」")
                .setMessage("默认移入电脑端回收站，之后可以在电脑上恢复。")
                .setPositiveButton("移入回收站", (d, w) -> doDelete(it, false))
                .setNeutralButton("彻底删除", (d, w) -> new AlertDialog.Builder(this)
                        .setTitle("彻底删除")
                        .setMessage("文件将从电脑上永久删除，无法恢复。确定吗？")
                        .setPositiveButton("确定删除", (d2, w2) -> doDelete(it, true))
                        .setNegativeButton("取消", null)
                        .show())
                .setNegativeButton("取消", null)
                .show();
    }

    private void doDelete(Item it, boolean permanent) {
        new Thread(() -> {
            try {
                JSONObject b = new JSONObject();
                JSONArray arr = new JSONArray();
                arr.put(it.path);
                b.put("paths", arr);
                b.put("permanent", permanent);
                Api.post("/api/delete", b);
                runOnUiThread(() -> {
                    Ui.toast(this, permanent ? "已彻底删除" : "已移入电脑回收站");
                    reload();
                });
            } catch (Exception e) {
                runOnUiThread(() -> Ui.toast(this, msg(e)));
            }
        }).start();
    }

    private void detail(Item it) {
        String info = "名称：" + it.name + "\n"
                + "类型：" + kindLabel(it.kind) + "\n"
                + (it.isDir ? "子项：" + it.count + " 项\n" : "大小：" + Ui.size(it.size) + "\n")
                + "修改时间：" + Ui.time(it.mtime) + "\n"
                + "完整路径：\n" + it.path;
        new AlertDialog.Builder(this)
                .setTitle("详细信息")
                .setMessage(info)
                .setPositiveButton("好", null)
                .show();
    }

    private static String kindLabel(String kind) {
        switch (kind) {
            case "dir": return "文件夹";
            case "image": return "图片";
            case "video": return "视频";
            case "audio": return "音频";
            case "text": return "文本";
            case "pdf": return "PDF 文档";
            case "doc": return "Office 文档";
            case "archive": return "压缩包";
            case "apk": return "安卓安装包";
            case "exe": return "可执行文件";
            default: return "文件";
        }
    }

    private static String msg(Exception e) {
        return e.getMessage() == null ? "操作失败" : e.getMessage();
    }

    private void newFolder() {
        if (!App.allowWrite) {
            Ui.toast(this, "电脑端已关闭上传/新建权限");
            return;
        }
        if (currentPath.isEmpty()) {
            Ui.toast(this, "请先进入一个磁盘");
            return;
        }
        EditText input = new EditText(this);
        input.setHint("文件夹名称");
        LinearLayout box = new LinearLayout(this);
        box.setPadding(Ui.dp(this, 20), Ui.dp(this, 8), Ui.dp(this, 20), 0);
        box.addView(input);

        new AlertDialog.Builder(this)
                .setTitle("新建文件夹")
                .setView(box)
                .setNegativeButton("取消", null)
                .setPositiveButton("创建", (d, w) -> {
                    String name = input.getText().toString().trim();
                    if (name.isEmpty()) return;
                    new Thread(() -> {
                        try {
                            JSONObject b = new JSONObject();
                            b.put("path", currentPath);
                            b.put("name", name);
                            Api.post("/api/mkdir", b);
                            runOnUiThread(() -> {
                                Ui.toast(this, "已创建");
                                reload();
                            });
                        } catch (Exception e) {
                            runOnUiThread(() -> Ui.toast(this, msg(e)));
                        }
                    }).start();
                })
                .show();
    }

    private void chooseSort() {
        String[] opts = {"按名称", "按修改时间", "按大小", "按类型"};
        new AlertDialog.Builder(this)
                .setTitle("排序方式")
                .setSingleChoiceItems(opts, sortMode, (d, which) -> {
                    sortMode = which;
                    d.dismiss();
                    reload();
                })
                .show();
    }

    // ---------------- 上传 ----------------
    private static final int REQ_TREE = 1002;
    private static final int REQ_SHARE_TREE = 1003;
    private final java.util.List<Uri> pendingTrees = new java.util.ArrayList<>();
    private boolean accumulateTrees = false;

    private void pickFile() {
        if (!App.allowWrite) {
            Ui.toast(this, "电脑端已关闭上传权限");
            return;
        }
        if (currentPath.isEmpty()) {
            Ui.toast(this, "请先进入一个磁盘再上传");
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle("发送到当前目录")
                .setItems(new String[]{"选择文件（可多选）", "发送文件夹（含子目录）", "发送多个文件夹"}, (d, w) -> {
                    if (w == 0) {
                        pickManyFiles();
                    } else if (w == 1) {
                        pendingTrees.clear();
                        accumulateTrees = false;
                        pickTree();
                    } else {
                        pendingTrees.clear();
                        accumulateTrees = true;
                        pickTree();
                    }
                })
                .show();
    }

    private void pickManyFiles() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("*/*");
        i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        try {
            startActivityForResult(i, REQ_PICK);
        } catch (Exception e) {
            Ui.toast(this, "无法打开文件选择器");
        }
    }

    private void pickTree() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        try {
            startActivityForResult(i, REQ_TREE);
        } catch (Exception e) {
            Ui.toast(this, "无法打开文件夹选择器");
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (resultCode != RESULT_OK || data == null) return;

        if (requestCode == REQ_PICK) {
            java.util.List<Uri> uris = new java.util.ArrayList<>();
            android.content.ClipData clip = data.getClipData();
            if (clip != null) {
                for (int i = 0; i < clip.getItemCount(); i++) uris.add(clip.getItemAt(i).getUri());
            } else if (data.getData() != null) {
                uris.add(data.getData());
            }
            if (!uris.isEmpty()) uploadFiles(uris);
            return;
        }

        if (requestCode == REQ_SHARE_ADD_FILES) {
            java.util.List<Uri> uris = new java.util.ArrayList<>();
            android.content.ClipData clip = data.getClipData();
            if (clip != null) {
                for (int i = 0; i < clip.getItemCount(); i++) uris.add(clip.getItemAt(i).getUri());
            } else if (data.getData() != null) {
                uris.add(data.getData());
            }
            if (!uris.isEmpty()) copyFilesIntoShare(uris);
            return;
        }

        if (requestCode == REQ_SHARE_ADD_TREE) {
            Uri tree = data.getData();
            if (tree == null) return;
            try {
                getContentResolver().takePersistableUriPermission(tree,
                        Intent.FLAG_GRANT_READ_URI_PERMISSION);
            } catch (Exception ignored) {
            }
            copyTreeIntoShare(tree);
            return;
        }

        if (requestCode == REQ_SHARE_TREE) {
            Uri tree = data.getData();
            if (tree == null) return;
            try {
                getContentResolver().takePersistableUriPermission(tree, Intent.FLAG_GRANT_READ_URI_PERMISSION);
            } catch (Exception ignored) {
            }
            shareTrees(java.util.Collections.singletonList(tree));
            return;
        }

        if (requestCode == REQ_TREE) {
            Uri tree = data.getData();
            if (tree == null) return;
            try {
                getContentResolver().takePersistableUriPermission(tree, Intent.FLAG_GRANT_READ_URI_PERMISSION);
            } catch (Exception ignored) {
            }
            pendingTrees.add(tree);
            if (accumulateTrees) {
                new AlertDialog.Builder(this)
                        .setTitle("已选择 " + pendingTrees.size() + " 个文件夹")
                        .setMessage("继续选别的文件夹，还是现在开始发送？")
                        .setPositiveButton("继续添加", (d, w) -> pickTree())
                        .setNegativeButton("开始发送", (d, w) -> {
                            accumulateTrees = false;
                            java.util.List<Uri> list = new java.util.ArrayList<>(pendingTrees);
                            pendingTrees.clear();
                            uploadTrees(list);
                        })
                        .setNeutralButton("取消", (d, w) -> pendingTrees.clear())
                        .show();
            } else {
                uploadTrees(java.util.Collections.singletonList(tree));
            }
        }
    }

    /** 多选文件：逐个上传到当前目录。 */
    private void uploadFiles(java.util.List<Uri> uris) {
        final TransferProgress prog = new TransferProgress(this, "正在上传");
        TransferService.start(this);
        new Thread(() -> {
            int ok = 0, fail = 0;
            for (int i = 0; i < uris.size(); i++) {
                Uri u = uris.get(i);
                String nm = queryName(u);
                long sz = querySize(u);
                final int idx = i + 1;
                prog.set(0, idx + "/" + uris.size() + " · " + nm + "  0/" + Ui.size(sz));
                try (java.io.InputStream in = getContentResolver().openInputStream(u)) {
                    if (in == null) throw new Exception("读取失败");
                    Api.upload(currentPath, nm, in, sz, (done, total) ->
                            prog.set(total > 0 ? (int) (done * 100 / total) : 0,
                                    idx + "/" + uris.size() + " · " + nm + "  "
                                            + Ui.size(done) + "/" + Ui.size(total)));
                    ok++;
                } catch (Exception e) {
                    fail++;
                }
            }
            final int o = ok, f = fail;
            runOnUiThread(() -> {
                prog.dismiss();
                TransferService.stop(BrowseActivity.this);
                Ui.toast(this, "上传完成 " + o + " 个" + (f > 0 ? "，失败 " + f + " 个" : ""));
                reload();
            });
        }).start();
    }

    private static class DocNode {
        String id;
        String name;
        boolean dir;
        long size;
    }

    /** 文件夹（可多个）：递归建目录 + 逐个文件上传，保留原有层级。 */
    private void uploadTrees(java.util.List<Uri> trees) {
        final TransferProgress prog = new TransferProgress(this, "正在发送文件夹");
        TransferService.start(this);
        new Thread(() -> {
            int[] stat = {0, 0};
            for (Uri tree : trees) {
                String root = treeName(tree);
                ensureDir(currentPath, root);
                String dest = currentPath + "/" + root;
                try {
                    walk(tree, android.provider.DocumentsContract.getTreeDocumentId(tree), dest, stat, prog);
                } catch (Exception e) {
                    stat[1]++;
                }
            }
            final int ok = stat[0], bad = stat[1];
            runOnUiThread(() -> {
                prog.dismiss();
                TransferService.stop(BrowseActivity.this);
                Ui.toast(this, "文件夹发送完成：" + ok + " 个文件" + (bad > 0 ? "，失败 " + bad : ""));
                reload();
            });
        }).start();
    }

    private void walk(Uri tree, String docId, String dest, int[] stat, TransferProgress prog) {
        for (DocNode d : children(tree, docId)) {
            if (d.dir) {
                ensureDir(dest, d.name);
                walk(tree, d.id, dest + "/" + d.name, stat, prog);
            } else {
                prog.set(0, "已发送 " + (stat[0] + 1) + " 个 · " + d.name + "  0/" + Ui.size(d.size));
                try (java.io.InputStream in = getContentResolver().openInputStream(
                        android.provider.DocumentsContract.buildDocumentUriUsingTree(tree, d.id))) {
                    if (in == null) throw new Exception("读取失败");
                    Api.upload(dest, d.name, in, d.size, (done, total) ->
                            prog.set(total > 0 ? (int) (done * 100 / total) : 0,
                                    "已发送 " + (stat[0] + 1) + " 个 · " + d.name + "  "
                                            + Ui.size(done) + "/" + Ui.size(total)));
                    stat[0]++;
                } catch (Exception e) {
                    stat[1]++;
                }
            }
        }
    }

    private java.util.List<DocNode> children(Uri tree, String docId) {
        java.util.List<DocNode> out = new java.util.ArrayList<>();
        Uri uri = android.provider.DocumentsContract.buildChildDocumentsUriUsingTree(tree, docId);
        try (android.database.Cursor c = getContentResolver().query(uri, new String[]{
                android.provider.DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                android.provider.DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                android.provider.DocumentsContract.Document.COLUMN_MIME_TYPE,
                android.provider.DocumentsContract.Document.COLUMN_SIZE}, null, null, null)) {
            while (c != null && c.moveToNext()) {
                DocNode n = new DocNode();
                n.id = c.getString(0);
                n.name = c.getString(1);
                n.dir = android.provider.DocumentsContract.Document.MIME_TYPE_DIR.equals(c.getString(2));
                n.size = c.isNull(3) ? 0 : c.getLong(3);
                if (n.name != null) out.add(n);
            }
        } catch (Exception ignored) {
        }
        return out;
    }

    private String treeName(Uri tree) {
        try (android.database.Cursor c = getContentResolver().query(tree, null, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                int idx = c.getColumnIndex(android.provider.DocumentsContract.Document.COLUMN_DISPLAY_NAME);
                if (idx >= 0 && c.getString(idx) != null) return c.getString(idx);
            }
        } catch (Exception ignored) {
        }
        return "文件夹";
    }

    /** 在 parent 下建子目录，已存在（409）视为成功。 */
    private void ensureDir(String parent, String name) {
        try {
            JSONObject b = new JSONObject();
            b.put("path", parent);
            b.put("name", name);
            Api.post("/api/mkdir", b);
        } catch (Exception ignored) {
        }
    }

    private String queryName(Uri uri) {
        String name = "upload.bin";
        try (android.database.Cursor c = getContentResolver().query(uri, null, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                int idx = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (idx >= 0) name = c.getString(idx);
            }
        } catch (Exception ignored) {
        }
        if (name == null || name.isEmpty()) name = "upload.bin";
        return name;
    }

    private long querySize(Uri uri) {
        try (android.database.Cursor c = getContentResolver().query(uri, null, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                int idx = c.getColumnIndex(OpenableColumns.SIZE);
                if (idx >= 0 && !c.isNull(idx)) return c.getLong(idx);
            }
        } catch (Exception ignored) {
        }
        return 0;
    }

    // ---------------- 菜单 ----------------
    private void showMenu(View anchor) {
        String[] ops = {"搜索文件", "显示隐藏文件：" + (showHidden ? "开" : "关"),
                "共享文件夹到电脑", "共享文件夹管理", "手机收件箱（电脑拖入）", "切换电脑", "关于"};
        new AlertDialog.Builder(this)
                .setItems(ops, (d, which) -> {
                    switch (which) {
                        case 0:
                            doSearch();
                            break;
                        case 1:
                            showHidden = !showHidden;
                            reload();
                            break;
                        case 2:
                            shareFolder();
                            break;
                        case 3:
                            showShareManager();
                            break;
                        case 4:
                            openPhoneInbox();
                            break;
                        case 5:
                            App.disconnect(this);   // 只断开当前连接，保留已授权电脑
                            startActivity(new Intent(this, PairActivity.class));
                            finish();
                            break;
                        default:
                            about();
                            break;
                    }
                })
                .show();
    }

    private void doSearch() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        int pad = Ui.dp(this, 20);
        box.setPadding(pad, Ui.dp(this, 8), pad, 0);

        EditText kw = new EditText(this);
        kw.setHint("文件名关键词（可留空，只用下面条件）");
        box.addView(kw);

        EditText ext = new EditText(this);
        ext.setHint("扩展名：jpg 或 jpg,png,mp4（可留空）");
        box.addView(ext);

        EditText min = new EditText(this);
        min.setHint("最小大小 MB（可留空）");
        min.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
        box.addView(min);

        EditText max = new EditText(this);
        max.setHint("最大大小 MB（可留空）");
        max.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
        box.addView(max);

        new AlertDialog.Builder(this)
                .setTitle("搜索电脑文件")
                .setView(box)
                .setNegativeButton("取消", null)
                .setPositiveButton("搜索", (d, w) -> {
                    String keyword = kw.getText().toString().trim();
                    String exts = ext.getText().toString().trim();
                    Long mn = parseMb(min.getText().toString());
                    Long mx = parseMb(max.getText().toString());
                    if (keyword.isEmpty() && exts.isEmpty() && mn == null && mx == null) {
                        Ui.toast(this, "请至少填一个条件");
                        return;
                    }
                    String scope = currentPath.isEmpty() ? App.host : currentPath;
                    runSearch2(scope, keyword, exts, mn, mx);
                })
                .show();
    }

    private static Long parseMb(String s) {
        try {
            String t = s == null ? "" : s.trim();
            if (t.isEmpty()) return null;
            return (long) (Double.parseDouble(t) * 1024 * 1024);
        } catch (Exception e) {
            return null;
        }
    }

    private void runSearch(String root, String keyword) {
        runSearch2(root, keyword, "", null, null);
    }

    private void runSearch2(String root, final String keyword, String ext, Long minSize, Long maxSize) {
        final int seq = ++loadSeq;
        setLoading(true);
        final String url = "/api/search?path=" + Api.enc(root)
                + "&q=" + Api.enc(keyword)
                + (ext == null || ext.isEmpty() ? "" : "&ext=" + Api.enc(ext))
                + (minSize == null ? "" : "&min=" + minSize)
                + (maxSize == null ? "" : "&max=" + maxSize);
        final StringBuilder desc = new StringBuilder(keyword.isEmpty() ? "" : "名称含“" + keyword + "”");
        if (ext != null && !ext.isEmpty()) desc.append(desc.length() > 0 ? " " : "").append("类型 ").append(ext);
        if (minSize != null) desc.append(" ≥").append(Ui.size(minSize));
        if (maxSize != null) desc.append(" ≤").append(Ui.size(maxSize));
        new Thread(() -> {
            try {
                JSONObject r = Api.get(url);
                JSONArray arr = r.optJSONArray("items");
                List<Item> list = new ArrayList<>();
                if (arr != null) {
                    for (int i = 0; i < arr.length(); i++) list.add(Item.from(arr.getJSONObject(i)));
                }
                boolean truncated = r.optBoolean("truncated", false);
                runOnUiThread(() -> {
                    if (seq != loadSeq) return;
                    items.clear();
                    items.addAll(list);
                    adapter.notifyDataSetChanged();
                    setLoading(false);
                    titleView.setText(App.friendlyPcName(App.deviceName));
                    pathView.setText(App.host + ":" + App.port + " · 搜索 " + desc + " · "
                            + list.size() + " 个结果" + (truncated ? "（已截断）" : ""));
                    showEmpty("没有找到匹配的文件");
                });
            } catch (Exception e) {
                fail(seq, e);
            }
        }).start();
    }

    private void about() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        int pad = Ui.dp(this, 22);
        box.setPadding(pad, Ui.dp(this, 10), pad, 0);
        TextView info = Ui.text(this,
                "成长虾局域网文件管家 v" + App.VERSION + "\n\n"
                        + "当前连接：" + App.friendlyPcName(App.deviceName) + "\n地址：" + App.host + ":" + App.port + "\n\n"
                        + "【系统支持】\n"
                        + "手机端：Android 7.0（API 24）及以上，推荐 Android 10 及以上；需与电脑连接同一 Wi-Fi/局域网。\n"
                        + "下载文件：Android 10+ 写入公共 Download/成长虾局域网文件管家（免存储权限）；旧系统写入应用专属 Download 目录，需允许存储权限。\n"
                        + "电脑端：Windows 10/11 64 位（推荐 1909 及以上）；免安装 exe 无需 Python，源码运行需 Python 3.10+ 与 PySide6。\n\n"
                        + "【v1.0.4 新增】\n"
                        + "· 第三个 Tab「本地下载」：下载的文件直接在应用里列出来，点开就能看；长按可删除 / 移动到指定文件夹 / 加入加密夹。\n"
                        + "· 「加密文件夹」= 应用私有目录（/data/data/com.lanfile.app/files/vault），系统文件管理器和其它 App 都看不到；"
                        + "它不是密码学加密，卸载应用会一并删除。\n"
                        + "· 搜索支持「文件名 + 扩展名 + 大小范围」。\n"
                        + "· 已授权过的电脑可直接连回去，不再要求重新输入配对码；只有电脑端撤销授权或换新电脑才需要配对。\n"
                        + "· 设备名统一简化显示，不再出现沙箱长串。\n\n"
                        + "【传输说明】\n"
                        + "电脑端是 HTTP 服务端、手机是客户端，电脑不能主动把文件推送到手机本地。\n"
                        + "电脑拖入「手机共享」区 = 复制到电脑 phone_shares 共享目录，手机在「电脑文件」Tab 进入本设备收件箱即可下载；\n"
                        + "手机「手机共享」Tab 可把本机文件夹（含默认 CZX-DOWNLOAD）同步上传到电脑。\n\n"
                        + "所有文件操作都在电脑端授权范围内进行，令牌只保存在本机。\n\n"
                        + "感谢阅读。", 12.5f, Ui.TEXT);
        android.widget.ScrollView scroll = new android.widget.ScrollView(this);
        scroll.addView(box);
        box.addView(info);
        TextView dev = Ui.text(this, "开发人员：CZX2099Ai（点击支持微信赞赏）", 12.5f, Ui.PRIMARY);
        dev.setPadding(0, Ui.dp(this, 10), 0, 0);
        dev.setOnClickListener(v -> showDonate("wechat"));
        box.addView(dev);
        TextView mail = Ui.text(this, "Email：1347167507@qq.com（点击支付宝付款）", 12.5f, Ui.PRIMARY);
        mail.setPadding(0, Ui.dp(this, 6), 0, 0);
        mail.setOnClickListener(v -> showDonate("alipay"));
        box.addView(mail);
        new AlertDialog.Builder(this)
                .setTitle("关于 成长虾局域网文件管家")
                .setView(scroll)
                .setPositiveButton("好", null)
                .show();
    }

    // ---------------- 三 Tab：电脑文件 / 手机共享 / 本地下载 ----------------
    private LinearLayout buildTabBar() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setBackgroundColor(Ui.WHITE);
        tabPc = Ui.text(this, "电脑文件", 13.5f, Ui.PRIMARY);
        tabPhone = Ui.text(this, "手机共享", 13.5f, Ui.SUB);
        tabLocal = Ui.text(this, "本地下载", 13.5f, Ui.SUB);
        for (TextView t : new TextView[]{tabPc, tabPhone, tabLocal}) {
            t.setGravity(Gravity.CENTER);
            t.setPadding(0, Ui.dp(this, 10), 0, Ui.dp(this, 10));
            t.setLayoutParams(new LinearLayout.LayoutParams(0, -2, 1f));
        }
        tabPc.setOnClickListener(v -> switchTab(0));
        tabPhone.setOnClickListener(v -> switchTab(1));
        tabLocal.setOnClickListener(v -> switchTab(2));
        bar.addView(tabPc);
        bar.addView(tabPhone);
        bar.addView(tabLocal);
        return bar;
    }

    private void switchTab(int mode) {
        tabMode = mode;
        boolean pc = mode == 0;
        boolean phone = mode == 1;
        boolean local = mode == 2;
        tabPc.setTextColor(pc ? Ui.PRIMARY : Ui.SUB);
        tabPc.setTypeface(pc ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);
        tabPhone.setTextColor(phone ? Ui.PRIMARY : Ui.SUB);
        tabPhone.setTypeface(phone ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);
        tabLocal.setTextColor(local ? Ui.PRIMARY : Ui.SUB);
        tabLocal.setTypeface(local ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);

        listView.setVisibility(pc ? View.VISIBLE : View.GONE);
        emptyView.setVisibility(pc && !loadingOn && items.isEmpty() ? View.VISIBLE : View.GONE);
        loading.setVisibility(pc && loadingOn ? View.VISIBLE : View.GONE);
        if (phoneTab != null) phoneTab.setVisibility(phone ? View.VISIBLE : View.GONE);
        phoneEmptyView.setVisibility(phone && phoneShares.isEmpty() ? View.VISIBLE : View.GONE);
        localListView.setVisibility(local ? View.VISIBLE : View.GONE);
        localEmptyView.setVisibility(local && localEntries.isEmpty() ? View.VISIBLE : View.GONE);
        if (bottomBar != null) bottomBar.setVisibility(View.VISIBLE);
        if (phone) refreshPhoneShares();
        if (local) loadLocalDownloads();
    }

    private void refreshPhoneShares() {
        phoneShares.clear();
        phoneShareIdx.clear();
        try {
            JSONArray arr = new JSONArray(App.shareTrees);
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.optJSONObject(i);
                if (o != null) {
                    phoneShares.add(o);
                    phoneShareIdx.add(i);
                }
            }
        } catch (Exception ignored) {
        }
        buildPhoneRows();
        if (phoneAdapter != null) phoneAdapter.notifyDataSetChanged();
        if (phoneEmptyView != null) {
            // 空态由列表自己画（见 PhoneShareAdapter），这里不再叠一层
            phoneEmptyView.setVisibility(View.GONE);
        }
        refreshSyncStats();
    }

    /** 把所有共享目录里的文件摊平成一张列表（不再显示共享文件夹那一层）。 */
    private void buildPhoneRows() {
        phoneRows.clear();
        for (JSONObject o : phoneShares) {
            if (!"file".equals(o.optString("type", ""))) continue;
            File d = new File(o.optString("path", ""));
            if (d.isDirectory()) collectFiles(d, "", o, 0);
        }
        if (!phoneRows.isEmpty()) {
            java.util.Collections.sort(phoneRows, (a, b) -> {
                String ka = a.share.optString("local", "") + "/" + a.rel;
                String kb = b.share.optString("local", "") + "/" + b.rel;
                return ka.compareToIgnoreCase(kb);
            });
        }
    }

    private void collectFiles(File dir, String rel, JSONObject share, int depth) {
        if (depth > 6 || phoneRows.size() > 800) return;
        File[] kids = dir.listFiles();
        if (kids == null) return;
        for (File f : kids) {
            String r = rel.isEmpty() ? f.getName() : rel + "/" + f.getName();
            if (f.isDirectory()) collectFiles(f, r, share, depth + 1);
            else if (!f.getName().endsWith(".lanfile-part")) {
                PhoneFile pf = new PhoneFile();
                pf.f = f;
                pf.share = share;
                pf.rel = r;
                phoneRows.add(pf);
            }
        }
    }

    class PhoneShareAdapter extends BaseAdapter {
        @Override public int getCount() { return phoneRows.isEmpty() ? 1 : phoneRows.size(); }

        @Override public Object getItem(int position) {
            return phoneRows.isEmpty() ? null : phoneRows.get(position);
        }

        @Override public long getItemId(int position) { return position; }

        @Override
        public View getView(int position, View convertView, ViewGroup parent) {
            if (phoneRows.isEmpty()) {
                LinearLayout box = new LinearLayout(BrowseActivity.this);
                box.setOrientation(LinearLayout.VERTICAL);
                int pad = Ui.dp(BrowseActivity.this, 18);
                box.setPadding(pad, pad, pad, pad);
                TextView t = Ui.text(BrowseActivity.this,
                        "还没有共享文件夹\n点右上角 ⋮ →「共享文件夹到电脑」\n或把文件放进手机 CZX-DOWNLOAD 目录", 13f, Ui.SUB);
                box.addView(t);
                return box;
            }
            LinearLayout row;
            TextView name, sub;
            android.widget.FrameLayout badgeBox;
            if (convertView instanceof LinearLayout && convertView.getTag() instanceof Object[]) {
                row = (LinearLayout) convertView;
            } else {
                row = new LinearLayout(BrowseActivity.this);
                row.setOrientation(LinearLayout.HORIZONTAL);
                row.setGravity(Gravity.CENTER_VERTICAL);
                row.setBackground(Ui.round(Ui.WHITE, Ui.dp(BrowseActivity.this, 12)));
                row.setPadding(Ui.dp(BrowseActivity.this, 12), Ui.dp(BrowseActivity.this, 9),
                        Ui.dp(BrowseActivity.this, 12), Ui.dp(BrowseActivity.this, 9));
                badgeBox = new android.widget.FrameLayout(BrowseActivity.this);
                badgeBox.setLayoutParams(new LinearLayout.LayoutParams(
                        Ui.dp(BrowseActivity.this, 34), Ui.dp(BrowseActivity.this, 34)));
                row.addView(badgeBox);
                LinearLayout col = new LinearLayout(BrowseActivity.this);
                col.setOrientation(LinearLayout.VERTICAL);
                col.setPadding(Ui.dp(BrowseActivity.this, 12), 0, 0, 0);
                name = Ui.text(BrowseActivity.this, "", 14f, Ui.TEXT);
                name.setSingleLine(true);
                name.setEllipsize(android.text.TextUtils.TruncateAt.MIDDLE);
                sub = Ui.text(BrowseActivity.this, "", 10.5f, Ui.SUB);
                sub.setSingleLine(true);
                sub.setEllipsize(android.text.TextUtils.TruncateAt.MIDDLE);
                col.addView(name);
                col.addView(sub);
                row.addView(col, new LinearLayout.LayoutParams(0, -2, 1f));
                row.setTag(new Object[]{badgeBox, name, sub});
            }
            Object[] tags = (Object[]) row.getTag();
            badgeBox = (android.widget.FrameLayout) tags[0];
            name = (TextView) tags[1];
            sub = (TextView) tags[2];

            PhoneFile pf = phoneRows.get(position);
            badgeBox.removeAllViews();
            int bs = Ui.dp(BrowseActivity.this, 34);
            badgeBox.addView(Ui.badge(BrowseActivity.this, kindOf(pf.f.getName()), 34),
                    new android.widget.FrameLayout.LayoutParams(bs, bs));
            name.setText(pf.f.getName());
            sub.setText(pf.share.optString("local", "") + " / " + pf.rel + " · " + Ui.size(pf.f.length()));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
            lp.bottomMargin = Ui.dp(BrowseActivity.this, 6);
            row.setLayoutParams(lp);
            return row;
        }
    }

    /** 单击 = 同步这个文件所在的共享目录；双击 = 直接打开这个文件。 */
    private void onPhoneShareRowTapped(int pos) {
        if (pos < 0 || pos >= phoneRows.size()) return;
        final long now = System.currentTimeMillis();
        final int p = pos;
        if (pos == lastTapPos && now - lastTapTime < 420 && pendingTap != null) {
            tapHandler.removeCallbacks(pendingTap);
            pendingTap = null;
            lastTapPos = -1;
            openLocalFile(phoneRows.get(p).f);
            return;
        }
        lastTapPos = pos;
        lastTapTime = now;
        pendingTap = new Runnable() {
            @Override
            public void run() {
                pendingTap = null;
                syncOneShare(phoneRows.get(p).share);
            }
        };
        tapHandler.postDelayed(pendingTap, 420);
    }

    private void phoneRowMenu(final int pos) {
        if (pos < 0 || pos >= phoneRows.size()) return;
        final PhoneFile pf = phoneRows.get(pos);
        new AlertDialog.Builder(this)
                .setTitle(pf.f.getName())
                .setItems(new String[]{"打开", "立即同步这个共享目录", "删除", "查看信息"}, (d, which) -> {
                    if (which == 0) openLocalFile(pf.f);
                    else if (which == 1) syncOneShare(pf.share);
                    else if (which == 2) {
                        new AlertDialog.Builder(this).setTitle("删除")
                                .setMessage("删除「" + pf.rel + "」？")
                                .setPositiveButton("删除", (dd, ww) -> {
                                    deleteRecursive(pf.f);
                                    refreshPhoneShares();
                                })
                                .setNegativeButton("取消", null).show();
                    } else {
                        new AlertDialog.Builder(this).setTitle("文件信息")
                                .setMessage("名称：" + pf.f.getName()
                                        + "\n共享：" + pf.share.optString("local", "")
                                        + "\n相对路径：" + pf.rel
                                        + "\n大小：" + Ui.size(pf.f.length())
                                        + "\n修改：" + Ui.relTime(pf.f.lastModified() / 1000L))
                                .setPositiveButton("好", null).show();
                    }
                }).show();
    }

    // ---------------- 双向增量同步 ----------------
    /** 顶部统计：文件数 / 未同步 / 已同步（以电脑端递归清单为准）。 */
    private void refreshSyncStats() {
        if (statsRunning) return;
        statsRunning = true;
        new Thread(() -> {
            int total = 0, unsynced = 0, synced = 0;
            for (JSONObject o : new ArrayList<>(phoneShares)) {
                if (!"file".equals(o.optString("type", ""))) continue;
                int[] c = compareShare(o);
                total += c[0];
                unsynced += c[1];
                synced += c[2];
            }
            final int t = total, u = unsynced, sy = synced;
            runOnUiThread(() -> {
                statsRunning = false;
                statTotal = t;
                statUnsynced = u;
                statSynced = sy;
                if (phoneStats != null) {
                    if (t < 0) phoneStats.setText("文件数 — · 未同步 — · 已同步 —（电脑未连接）");
                    else phoneStats.setText("文件数 " + t + " 个 · 未同步 " + u + " 个 · 已同步 " + sy + " 个");
                }
                if (tabPhone != null) tabPhone.setText(u > 0 ? "手机共享 " + u : "手机共享");
            });
        }).start();
    }

    /** 返回 {文件数, 未同步, 已同步}；连不上电脑时返回 {-1,...}。 */
    private int[] compareShare(JSONObject o) {
        File dir = new File(o.optString("path", ""));
        if (!dir.isDirectory()) return new int[]{-1, 0, 0};
        java.util.Map<String, long[]> remote = remoteTree(remoteDirOf(o));
        if (remote == null) return new int[]{-1, 0, 0};
        java.util.Map<String, long[]> local = new java.util.HashMap<>();
        collectLocalMap(dir, "", local, 0);
        int synced = 0, unsynced = 0;
        java.util.Set<String> all = new java.util.HashSet<>();
        all.addAll(local.keySet());
        all.addAll(remote.keySet());
        for (String rel : all) {
            long[] l = local.get(rel), r = remote.get(rel);
            if (l != null && r != null && l[0] == r[0] && Math.abs(l[1] - r[1]) <= 2) synced++;
            else unsynced++;
        }
        return new int[]{all.size(), unsynced, synced};
    }

    private void collectLocalMap(File dir, String rel, java.util.Map<String, long[]> out, int depth) {
        if (depth > 6 || out.size() > 2000) return;
        File[] kids = dir.listFiles();
        if (kids == null) return;
        for (File f : kids) {
            String r = rel.isEmpty() ? f.getName() : rel + "/" + f.getName();
            if (f.isDirectory()) collectLocalMap(f, r, out, depth + 1);
            else if (!f.getName().endsWith(".lanfile-part")) {
                out.put(r, new long[]{f.length(), f.lastModified() / 1000L});
            }
        }
    }

    private String remoteDirOf(JSONObject o) {
        String remote = o.optString("remote", "");
        return App.phoneShareRoot + "/" + App.shareDirName() + "/" + remote;
    }

    /** 拉电脑端某个目录的递归清单；失败返回 null。 */
    private java.util.Map<String, long[]> remoteTree(String dir) {
        try {
            JSONObject r = Api.get("/api/tree?path=" + Api.enc(dir));
            org.json.JSONArray arr = r.optJSONArray("items");
            java.util.Map<String, long[]> m = new java.util.HashMap<>();
            for (int i = 0; arr != null && i < arr.length(); i++) {
                JSONObject it = arr.optJSONObject(i);
                if (it == null || it.optBoolean("is_dir")) continue;
                m.put(it.optString("rel"), new long[]{it.optLong("size"), it.optLong("mtime")});
            }
            return m;
        } catch (Exception e) {
            return null;
        }
    }

    private void syncAllShares() {
        new AlertDialog.Builder(this)
                .setTitle("同步")
                .setMessage("把本机新增/改动的文件上传到电脑，同时把电脑端新增/改动的文件拉回本机。\n只传差异，已同步的会跳过。")
                .setPositiveButton("开始同步", (d, w) -> syncShares(null))
                .setNegativeButton("取消", null)
                .show();
    }

    private void syncOneShare(JSONObject o) {
        syncShares(o);
    }

    /** 双向增量同步：o 为空则同步全部共享目录。 */
    private void syncShares(JSONObject only) {
        if (App.phoneShareRoot == null || App.phoneShareRoot.trim().isEmpty()) {
            Ui.toast(this, "电脑端版本过低，请先更新电脑端");
            return;
        }
        final List<JSONObject> work = new ArrayList<>();
        if (only != null) work.add(only);
        else {
            for (JSONObject o : new ArrayList<>(phoneShares)) {
                if ("file".equals(o.optString("type", ""))) work.add(o);
            }
        }
        if (work.isEmpty()) {
            Ui.toast(this, "还没有可同步的共享文件夹");
            return;
        }
        final TransferProgress prog = new TransferProgress(this, "同步文件");
        TransferService.start(this);
        new Thread(() -> {
            int up = 0, down = 0, skip = 0, fail = 0;
            for (JSONObject o : work) {
                int[] r = syncShareDir(o, prog);
                up += r[0];
                down += r[1];
                skip += r[2];
                fail += r[3];
            }
            final int u = up, dn = down, sk = skip, fa = fail;
            runOnUiThread(() -> {
                prog.dismiss();
                TransferService.stop(BrowseActivity.this);
                Ui.toast(BrowseActivity.this, "同步完成：上传 " + u + " 个，拉回 " + dn
                        + " 个，已是最新跳过 " + sk + " 个" + (fa > 0 ? "，失败 " + fa : ""));
                refreshPhoneShares();
            });
        }).start();
    }

    /** 单个共享目录的双向对账；返回 {上传, 拉回, 跳过, 失败}。 */
    private int[] syncShareDir(JSONObject o, TransferProgress prog) {
        int up = 0, down = 0, skip = 0, fail = 0;
        File dir = new File(o.optString("path", ""));
        if (!dir.isDirectory()) return new int[]{0, 0, 0, 1};
        String remoteDir = remoteDirOf(o);
        ensureDirChain(remoteDir);
        java.util.Map<String, long[]> remote = remoteTree(remoteDir);
        if (remote == null) remote = new java.util.HashMap<>();
        java.util.Map<String, long[]> local = new java.util.HashMap<>();
        collectLocalMap(dir, "", local, 0);

        // 1) 本机有 → 电脑端没有/不同：本机较新就上传，电脑端较新就拉回
        for (java.util.Map.Entry<String, long[]> e : local.entrySet()) {
            String rel = e.getKey();
            long[] l = e.getValue();
            long[] r = remote.get(rel);
            if (r != null && l[0] == r[0] && Math.abs(l[1] - r[1]) <= 2) {
                skip++;
                continue;
            }
            boolean pullFirst = r != null && r[1] > l[1] + 2;
            if (pullFirst) {
                if (downloadOne(remoteDir, rel, dir, prog)) down++;
                else fail++;
                continue;
            }
            if (uploadOne(dir, rel, remoteDir, prog)) up++;
            else fail++;
        }
        // 2) 电脑端有、本机没有：拉回
        for (String rel : remote.keySet()) {
            if (local.containsKey(rel)) continue;
            if (downloadOne(remoteDir, rel, dir, prog)) down++;
            else fail++;
        }
        return new int[]{up, down, skip, fail};
    }

    private boolean uploadOne(File baseDir, String rel, String remoteDir, TransferProgress prog) {
        File f = new File(baseDir, rel);
        String rdir = rel.contains("/") ? remoteDir + "/" + rel.substring(0, rel.lastIndexOf('/')) : remoteDir;
        ensureDirChain(rdir);
        prog.note("上传 " + rel + " · " + Ui.size(f.length()));
        try (java.io.FileInputStream in = new java.io.FileInputStream(f)) {
            Api.upload(rdir, f.getName(), in, f.length(), f.lastModified() / 1000L, true,
                    (done, total) -> prog.note("上传 " + rel + "  " + Ui.size(done) + "/" + Ui.size(total)));
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    private boolean downloadOne(String remoteDir, String rel, File baseDir, TransferProgress prog) {
        File dest = new File(baseDir, rel);
        File parent = dest.getParentFile();
        if (parent != null) parent.mkdirs();
        prog.note("拉回 " + rel);
        try {
            Api.downloadTo(Api.rawUrl(remoteDir + "/" + rel, true), dest,
                    (done, total) -> prog.note("拉回 " + rel + "  " + Ui.size(done) + "/" + Ui.size(total)));
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    /** 逐级创建远端目录（共享根 → 设备目录 → 各级子目录）。 */
    private void ensureDirChain(String absDir) {
        String root = App.phoneShareRoot;
        if (absDir == null || root == null || !absDir.startsWith(root)) return;
        String rest = absDir.substring(root.length());
        String cur = root;
        for (String seg : rest.split("/")) {
            if (seg.isEmpty()) continue;
            ensureDir(cur, seg);
            cur = cur + "/" + seg;
        }
    }

    /** 该共享目录里有多少文件在上次同步之后新增或修改（用于“未同步提醒”）。 */
    private int pendingInShare(JSONObject o) {
        if (!"file".equals(o.optString("type", ""))) return 0;
        File d = new File(o.optString("path", ""));
        if (!d.isDirectory()) return 0;
        long since = App.getLong(this, "sync:" + o.optString("remote", ""), 0);
        return countNewerThan(d, since);
    }

    private int countNewerThan(File dir, long since) {
        File[] kids = dir.listFiles();
        if (kids == null) return 0;
        int n = 0;
        for (File f : kids) {
            if (f.isDirectory()) n += countNewerThan(f, since);
            else if (f.length() > 0 && f.lastModified() / 1000L > since
                    && !f.getName().endsWith(".lanfile-part")) n++;
        }
        return n;
    }

    private static final int REQ_SHARE_ADD_FILES = 1011;
    private static final int REQ_SHARE_ADD_TREE = 1012;
    private File pendingShareDir;
    private String pendingShareRemote = "";

    /** 从手机存储挑文件，复制进这个共享文件夹（另一种做法是 SAF 直接给写权限，Android 11+ 更稳）。 */
    private void pickFilesIntoShare(JSONObject o) {
        pickFilesInto(new File(o.optString("path", "")), o.optString("remote", ""));
    }

    private void pickFilesInto(File dir, String remote) {
        pendingShareDir = dir;
        pendingShareRemote = remote == null ? "" : remote;
        if (pendingShareDir == null || !pendingShareDir.isDirectory()) {
            Ui.toast(this, "目录不存在：" + pendingShareDir);
            return;
        }
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("*/*");
        i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        try {
            startActivityForResult(i, REQ_SHARE_ADD_FILES);
        } catch (Exception e) {
            Ui.toast(this, "无法打开文件选择器");
        }
    }

    private void pickTreeIntoShare(JSONObject o) {
        pendingShareDir = new File(o.optString("path", ""));
        pendingShareRemote = o.optString("remote", "");
        if (!pendingShareDir.isDirectory()) {
            Ui.toast(this, "共享目录不存在：" + pendingShareDir);
            return;
        }
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        try {
            startActivityForResult(i, REQ_SHARE_ADD_TREE);
        } catch (Exception e) {
            Ui.toast(this, "无法打开文件夹选择器");
        }
    }

    private void copyFilesIntoShare(java.util.List<Uri> uris) {
        if (pendingShareDir == null) return;
        final TransferProgress prog = new TransferProgress(this, "添加到共享文件夹");
        new Thread(() -> {
            int ok = 0, bad = 0;
            for (int i = 0; i < uris.size(); i++) {
                Uri u = uris.get(i);
                String nm = queryName(u);
                final int idx = i + 1;
                prog.set(0, idx + "/" + uris.size() + " · " + nm);
                try {
                    File dst = uniqueFile(pendingShareDir, nm);
                    InputStream in = getContentResolver().openInputStream(u);
                    if (in == null) throw new Exception("读取失败");
                    File tmp = new File(dst.getAbsolutePath() + ".lanfile-part");
                    try (OutputStream out = new java.io.FileOutputStream(tmp)) {
                        byte[] buf = new byte[65536];
                        int n;
                        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                        out.flush();
                    } finally {
                        try { in.close(); } catch (Exception ignored) {}
                    }
                    if (!tmp.renameTo(dst)) {
                        if (!(dst.delete() && tmp.renameTo(dst))) throw new Exception("写入失败");
                    }
                    ok++;
                } catch (Exception e) {
                    bad++;
                }
            }
            final int o2 = ok, b2 = bad;
            runOnUiThread(() -> {
                prog.dismiss();
                Ui.toast(this, "已加入共享文件夹 " + o2 + " 个文件"
                        + (b2 > 0 ? "，失败 " + b2 : "") + "\n在列表里点这项 →「立即同步到电脑」");
                refreshPhoneShares();
            });
        }).start();
    }

    private void copyTreeIntoShare(Uri tree) {
        if (pendingShareDir == null) return;
        final File dest = new File(pendingShareDir, treeName(tree));
        final TransferProgress prog = new TransferProgress(this, "添加文件夹到共享");
        new Thread(() -> {
            int[] stat = {0, 0};
            try {
                if (!dest.exists()) dest.mkdirs();
                copyTree(tree, android.provider.DocumentsContract.getTreeDocumentId(tree), dest, stat, prog);
            } catch (Exception e) {
                stat[1]++;
            }
            final int ok = stat[0], bad = stat[1];
            runOnUiThread(() -> {
                prog.dismiss();
                Ui.toast(this, "已加入文件夹（" + ok + " 个文件"
                        + (bad > 0 ? "，失败 " + bad : "") + "）\n点这项 →「立即同步到电脑」");
                refreshPhoneShares();
            });
        }).start();
    }

    private void copyTree(Uri tree, String docId, File dest, int[] stat, TransferProgress prog) {
        java.util.List<DocNode> kids = children(tree, docId);
        for (DocNode n : kids) {
            if (n.dir) {
                File sub = new File(dest, n.name);
                if (!sub.exists()) sub.mkdirs();
                copyTree(tree, n.id, sub, stat, prog);
            } else {
                prog.set(0, dest.getName() + " · " + n.name);
                try {
                    Uri fileUri = android.provider.DocumentsContract
                            .buildDocumentUriUsingTree(tree, n.id);
                    InputStream in = getContentResolver().openInputStream(fileUri);
                    if (in == null) throw new Exception("读取失败");
                    File dst = uniqueFile(dest, n.name);
                    try (OutputStream out = new java.io.FileOutputStream(dst)) {
                        byte[] buf = new byte[65536];
                        int r;
                        while ((r = in.read(buf)) > 0) out.write(buf, 0, r);
                        out.flush();
                    } finally {
                        try { in.close(); } catch (Exception ignored) {}
                    }
                    stat[0]++;
                } catch (Exception e) {
                    stat[1]++;
                }
            }
        }
    }

    private static File uniqueFile(File dir, String name) {
        File f = new File(dir, name);
        if (!f.exists()) return f;
        int dot = name.lastIndexOf('.');
        String b = dot > 0 ? name.substring(0, dot) : name;
        String e = dot > 0 ? name.substring(dot) : "";
        int n = 1;
        while (f.exists()) {
            f = new File(dir, b + "(" + n + ")" + e);
            n++;
        }
        return f;
    }

    private void showLocalFiles(JSONObject o) {
        File dir = new File(o.optString("path", ""));
        if (!dir.exists() || !dir.isDirectory()) {
            Ui.toast(this, "本机目录不存在：" + dir);
            return;
        }
        File[] kids = dir.listFiles();
        List<String> names = new ArrayList<>();
        if (kids != null) {
            for (File f : kids) {
                names.add((f.isDirectory() ? "[文件夹] " : "[文件] ") + f.getName());
            }
        }
        if (names.isEmpty()) names.add("（空目录）");
        new AlertDialog.Builder(this)
                .setTitle(dir.getName() + "（" + names.size() + " 项）")
                .setItems(names.toArray(new String[0]), null)
                .setPositiveButton("关闭", null)
                .show();
    }

    private void walkFile(File dir, String dest, int[] stat, TransferProgress prog) {
        File[] kids = dir.listFiles();
        if (kids == null) return;
        // 先问电脑端这一层已有哪些文件（name → size/mtime），只传新增和变化的
        java.util.Map<String, long[]> remote = listRemoteDir(dest);
        for (File f : kids) {
            if (f.isDirectory()) {
                ensureDir(dest, f.getName());
                walkFile(f, dest + "/" + f.getName(), stat, prog);
            } else if (f.isFile()) {
                long mt = f.lastModified() / 1000L;
                long[] r = remote.get(f.getName());
                if (r != null && r[0] == f.length() && Math.abs(r[1] - mt) <= 2) {
                    stat[2]++;
                    prog.note("已跳过 " + stat[2] + " 个未变化文件 · " + f.getName());
                    continue;
                }
                prog.set(0, "已发送 " + (stat[0] + 1) + " 个 · " + f.getName()
                        + "  0/" + Ui.size(f.length()));
                try (java.io.FileInputStream in = new java.io.FileInputStream(f)) {
                    Api.upload(dest, f.getName(), in, f.length(), mt, true, (done, total) ->
                            prog.set(total > 0 ? (int) (done * 100 / total) : 0,
                                    "已发送 " + (stat[0] + 1) + " 个 · " + f.getName() + "  "
                                            + Ui.size(done) + "/" + Ui.size(total)));
                    stat[0]++;
                } catch (Exception e) {
                    stat[1]++;
                }
            }
        }
    }

    /** 读电脑端某个目录的清单，失败就返回空表（退化成全量上传，不影响功能）。 */
    private java.util.Map<String, long[]> listRemoteDir(String dir) {
        java.util.Map<String, long[]> m = new java.util.HashMap<>();
        try {
            JSONObject r = Api.get("/api/list?path=" + Api.enc(dir));
            org.json.JSONArray arr = r.optJSONArray("items");
            for (int i = 0; arr != null && i < arr.length(); i++) {
                JSONObject it = arr.optJSONObject(i);
                if (it == null || it.optBoolean("is_dir")) continue;
                m.put(it.optString("name"), new long[]{it.optLong("size"), it.optLong("mtime")});
            }
        } catch (Exception ignored) {
        }
        return m;
    }

    /** 打开本设备在电脑 phone_shares 下的收件箱（电脑拖入「手机共享」的文件）。 */
    private void openPhoneInbox() {
        if (App.phoneShareRoot == null || App.phoneShareRoot.trim().isEmpty()) {
            Ui.toast(this, "电脑端版本过低，请先更新电脑端到最新版 V1.0.3");
            return;
        }
        String dev = App.shareDirName();
        String inbox = App.phoneShareRoot + "/" + dev;
        switchTab(0);
        loadDir(inbox);
        Ui.toast(this, "已打开本设备收件箱：电脑拖入「手机共享」的文件在这里");
    }

    /** 捐赠预留：微信赞赏码 / 支付宝收款码。图片放入 res/drawable 后自动显示。 */
    private void showDonate(String kind) {
        boolean wx = "wechat".equals(kind);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        int pad = Ui.dp(this, 22);
        box.setPadding(pad, Ui.dp(this, 12), pad, 0);
        android.widget.ImageView img = new android.widget.ImageView(this);
        int resId = getResources().getIdentifier(wx ? "donate_wechat" : "donate_alipay",
                "drawable", getPackageName());
        if (resId != 0) {
            img.setImageResource(resId);
            int sz = Ui.dp(this, 220);
            box.addView(img, new LinearLayout.LayoutParams(sz, sz));
        } else {
            TextView tip = Ui.text(this, wx
                    ? "微信赞赏码为预留位置。\n请把赞赏码图片放到 res/drawable/donate_wechat.png 后重新编译。"
                    : "支付宝收款码为预留位置。\n请把收款码图片放到 res/drawable/donate_alipay.png 后重新编译；\n也可在支付宝搜索 1347167507@qq.com 转账。",
                    12f, Ui.SUB);
            box.addView(tip);
        }
        AlertDialog.Builder b = new AlertDialog.Builder(this)
                .setTitle(wx ? "支持开发者 · 微信赞赏" : "支持开发者 · 支付宝")
                .setView(box)
                .setPositiveButton("关闭", null);
        if (!wx) {
            b.setNeutralButton("复制邮箱", (d, w) -> {
                android.content.ClipboardManager cm =
                        (android.content.ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
                if (cm != null) {
                    cm.setPrimaryClip(android.content.ClipData.newPlainText("email", "1347167507@qq.com"));
                    Ui.toast(this, "邮箱已复制");
                }
            });
        }
        b.show();
    }

    /** 选择手机文件夹，共享到电脑端「手机共享/<电脑名>_<IP>/」。 */
    private void shareFolder() {
        if (App.phoneShareRoot == null || App.phoneShareRoot.trim().isEmpty()) {
            Ui.toast(this, "电脑端版本过低，请先更新电脑端到最新版 V1.0.3");
            return;
        }
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        try {
            startActivityForResult(i, REQ_SHARE_TREE);
        } catch (Exception e) {
            Ui.toast(this, "无法打开文件夹选择器");
        }
    }

    private void shareTrees(java.util.List<Uri> trees) {
        String root = App.phoneShareRoot;
        String devRaw = (App.deviceName == null || App.deviceName.isEmpty() ? "手机" : App.deviceName)
                + "_" + (App.host == null ? "unknown" : App.host);
        final String dev = devRaw.replaceAll("[\\/:*?\"<>|\\s]+", "_");
        ensureDir(root, dev);
        final String destRoot = root + "/" + dev;
        final TransferProgress prog = new TransferProgress(this, "共享文件夹到电脑");
        TransferService.start(this);
        final List<String[]> shared = new ArrayList<>();
        new Thread(() -> {
            int[] stat = {0, 0};
            for (Uri tree : trees) {
                String rootName = treeName(tree);
                ensureDir(destRoot, rootName);
                String dest = destRoot + "/" + rootName;
                try {
                    walk(tree, android.provider.DocumentsContract.getTreeDocumentId(tree), dest, stat, prog);
                    shared.add(new String[]{rootName, rootName});
                } catch (Exception e) {
                    stat[1]++;
                }
            }
            final int ok = stat[0], bad = stat[1];
            runOnUiThread(() -> {
                prog.dismiss();
                TransferService.stop(BrowseActivity.this);
                for (String[] p : shared) addShareTree(p[0], p[1]);
                App.save(BrowseActivity.this);
                Ui.toast(this, "已共享到电脑「手机共享/" + dev + "」：" + ok + " 个文件"
                        + (bad > 0 ? "，失败 " + bad : ""));
                reload();
            });
        }).start();
    }

    /** 记录一条本机共享文件夹（local=手机目录名，remote=电脑端设备目录下的相对文件夹名）。 */
    private void addShareTree(String local, String remote) {
        try {
            JSONArray arr = new JSONArray(App.shareTrees);
            for (int i = 0; i < arr.length(); i++) {
                if (remote.equals(arr.getJSONObject(i).optString("remote", ""))) return;
            }
            JSONObject o = new JSONObject();
            o.put("local", local);
            o.put("remote", remote);
            o.put("time", System.currentTimeMillis() / 1000L);
            arr.put(o);
            App.shareTrees = arr.toString();
        } catch (Exception ignored) {
        }
    }

    /** 共享文件夹管理：列出本机已共享目录，可移除（同步删除电脑端副本）。 */
    private void showShareManager() {
        final JSONArray arr;
        try {
            arr = new JSONArray(App.shareTrees);
        } catch (Exception e) {
            return;
        }
        if (arr.length() == 0) {
            Ui.toast(this, "还没有共享过文件夹");
            return;
        }
        String[] labels = new String[arr.length()];
        for (int i = 0; i < arr.length(); i++) {
            JSONObject o = arr.optJSONObject(i);
            labels[i] = (o == null ? "?" : o.optString("local", "?")) + "  →  "
                    + (o == null ? "?" : o.optString("remote", "?"));
        }
        new AlertDialog.Builder(this)
                .setTitle("共享文件夹管理（" + arr.length() + "）")
                .setItems(labels, (d, which) -> confirmRemoveShare(which))
                .setNegativeButton("关闭", null)
                .show();
    }

    private void confirmRemoveShare(final int index) {
        final JSONArray arr;
        final JSONObject o;
        try {
            arr = new JSONArray(App.shareTrees);
            if (index < 0 || index >= arr.length()) return;
            o = arr.getJSONObject(index);
        } catch (Exception e) {
            return;
        }
        final String remote = o.optString("remote", "");
        final String local = o.optString("local", "");
        new AlertDialog.Builder(this)
                .setTitle("移除共享")
                .setMessage("移除「" + local + "」的共享？\n将同时删除电脑端该共享副本，手机本地文件不受影响。")
                .setPositiveButton("移除", (d, w) -> removeShareOnServer(index, remote))
                .setNegativeButton("取消", null)
                .show();
    }

    private void removeShareOnServer(final int index, final String remote) {
        ProgressBar bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setIndeterminate(true);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        int pad = Ui.dp(this, 20);
        box.setPadding(pad, Ui.dp(this, 14), pad, Ui.dp(this, 6));
        box.addView(bar, new LinearLayout.LayoutParams(-1, Ui.dp(this, 16)));
        TextView msg = Ui.text(this, "正在移除…", 12f, Ui.SUB);
        msg.setPadding(0, Ui.dp(this, 8), 0, 0);
        box.addView(msg);
        final AlertDialog dlg = new AlertDialog.Builder(this)
                .setTitle("共享管理").setView(box).setCancelable(false).create();
        dlg.show();
        new Thread(() -> {
            String err = null;
            try {
                JSONObject body = new JSONObject();
                body.put("rel", remote);
                Api.post("/api/phone_share/remove", body);
            } catch (Exception e) {
                err = e.getMessage() == null ? "移除失败" : e.getMessage();
            }
            final String ferr = err;
            runOnUiThread(() -> {
                if (dlg.isShowing()) dlg.dismiss();
                if (ferr == null) {
                    try {
                        JSONArray arr = new JSONArray(App.shareTrees);
                        if (index < arr.length()) arr.remove(index);
                        App.shareTrees = arr.toString();
                        App.save(BrowseActivity.this);
                    } catch (Exception ignored) {
                    }
                    Ui.toast(BrowseActivity.this, "已移除共享");
                    reload();
                } else {
                    Ui.toast(BrowseActivity.this, "移除失败：" + ferr);
                }
            });
        }).start();
    }

    /** 上传/发送进度弹窗：水平进度条 + 状态文字，回调切回主线程。 */
    private static class TransferProgress {
        final Activity act;
        final AlertDialog dlg;
        final ProgressBar bar;
        final TextView msg;

        TransferProgress(Activity a, String title) {
            act = a;
            LinearLayout box = new LinearLayout(a);
            box.setOrientation(LinearLayout.VERTICAL);
            int pad = Ui.dp(a, 20);
            box.setPadding(pad, Ui.dp(a, 14), pad, Ui.dp(a, 6));
            bar = new ProgressBar(a, null, android.R.attr.progressBarStyleHorizontal);
            bar.setMax(100);
            bar.setProgress(0);
            box.addView(bar, new LinearLayout.LayoutParams(-1, Ui.dp(a, 16)));
            msg = Ui.text(a, "准备中…", 12f, Ui.SUB);
            msg.setPadding(0, Ui.dp(a, 8), 0, 0);
            box.addView(msg);
            dlg = new AlertDialog.Builder(a)
                    .setTitle(title)
                    .setView(box)
                    .setCancelable(false)
                    .create();
            dlg.show();
        }

        void set(final int pct, final String text) {
            act.runOnUiThread(() -> {
                bar.setProgress(Math.max(0, Math.min(100, pct)));
                msg.setText(text);
            });
        }

        void note(final String text) {
            act.runOnUiThread(() -> msg.setText(text));
        }

        void dismiss() {
            act.runOnUiThread(() -> {
                if (dlg.isShowing()) dlg.dismiss();
            });
        }
    }

    // ---------------- 列表适配器 ----------------
    // ================= 本地下载 Tab =================
    private void loadLocalDownloads() {
        localEntries.clear();
        if (Build.VERSION.SDK_INT >= 29) {
            android.database.Cursor c = null;
            try {
                Uri q = MediaStore.Downloads.EXTERNAL_CONTENT_URI;
                String[] proj = {MediaStore.Downloads._ID, MediaStore.Downloads.DISPLAY_NAME,
                        MediaStore.Downloads.SIZE, MediaStore.Downloads.DATE_MODIFIED,
                        MediaStore.Downloads.RELATIVE_PATH};
                String sel = MediaStore.Downloads.RELATIVE_PATH + " LIKE ?";
                c = getContentResolver().query(q, proj, sel,
                        new String[]{"%" + DL_FOLDER + "%"},
                        MediaStore.Downloads.DATE_MODIFIED + " DESC");
                while (c != null && c.moveToNext()) {
                    String nm = c.getString(1);
                    if (nm == null || nm.isEmpty()) continue;
                    LocalEntry e = new LocalEntry();
                    e.name = nm;
                    e.size = c.getLong(2);
                    e.mtime = c.getLong(3);
                    e.folder = c.getString(4) == null ? "" : c.getString(4);
                    e.uri = android.content.ContentUris.withAppendedId(q, c.getLong(0));
                    localEntries.add(e);
                }
            } catch (Exception ignored) {
            } finally {
                if (c != null) c.close();
            }
        }
        addLocalFiles(App.appDownloadDir(this), false);
        addLocalFiles(App.vaultDir(this), true);
        // 「排序」菜单对本地下载列表同样生效（含新增的按类型）
        java.util.Collections.sort(localEntries, (a, b) -> {
            switch (sortMode) {
                case 1: return Long.compare(b.mtime, a.mtime);
                case 2: return Long.compare(b.size, a.size);
                case 3: {
                    int c = extOf(a.name).compareToIgnoreCase(extOf(b.name));
                    return c != 0 ? c : a.name.compareToIgnoreCase(b.name);
                }
                default: return a.name.compareToIgnoreCase(b.name);
            }
        });
        if (localAdapter != null) localAdapter.notifyDataSetChanged();
        if (localEmptyView != null) {
            localEmptyView.setVisibility(
                    localEntries.isEmpty() && tabMode == 2 ? View.VISIBLE : View.GONE);
        }
    }

    private void addLocalFiles(File dir, boolean vault) {
        File[] kids = dir == null ? null : dir.listFiles();
        if (kids == null) return;
        java.util.Arrays.sort(kids, (a, b) -> Long.compare(b.lastModified(), a.lastModified()));
        for (File f : kids) {
            if (!f.isFile() || f.getName().endsWith(".lanfile-part")) continue;
            LocalEntry e = new LocalEntry();
            e.name = f.getName();
            e.size = f.length();
            e.mtime = f.lastModified() / 1000L;
            e.file = f;
            e.vault = vault;
            e.folder = vault ? "加密夹" : dir.getName();
            try {
                e.uri = FileProviderLite.uriFor(f);
            } catch (Exception ignored) {
                continue;
            }
            localEntries.add(e);
        }
    }

    private void openLocalEntry(LocalEntry e) {
        if (e.name != null && e.name.toLowerCase().endsWith(".apk") && e.file != null) {
            installApk(e.file);
            return;
        }
        try {
            Intent i = new Intent(Intent.ACTION_VIEW);
            i.setDataAndType(e.uri, Downloader.guessMime(e.name));
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (Exception ex) {
            Ui.toast(this, "没有能打开 " + e.name + " 的应用");
        }
    }

    private void localMenu(final LocalEntry e) {
        final String[] ops = {"打开", "移动到指定文件夹…",
                e.vault ? "移出加密文件夹" : "加入加密文件夹", "删除", "查看信息"};
        new AlertDialog.Builder(this)
                .setTitle(e.name)
                .setItems(ops, (d, which) -> {
                    switch (which) {
                        case 0:
                            openLocalEntry(e);
                            break;
                        case 1:
                            moveLocal(e);
                            break;
                        case 2:
                            vaultLocal(e);
                            break;
                        case 3:
                            deleteLocal(e);
                            break;
                        default:
                            detailLocal(e);
                            break;
                    }
                })
                .show();
    }

    private void detailLocal(LocalEntry e) {
        new AlertDialog.Builder(this)
                .setTitle("文件信息")
                .setMessage("名称：" + e.name
                        + "\n大小：" + Ui.size(e.size)
                        + "\n位置：" + (e.vault ? "应用私有 加密夹（系统文件管理器不可见）"
                        : (e.file != null ? e.file.getAbsolutePath() : "公共 Download/" + DL_FOLDER))
                        + "\n修改：" + Ui.relTime(e.mtime))
                .setPositiveButton("好", null)
                .show();
    }

    private void deleteLocal(final LocalEntry e) {
        new AlertDialog.Builder(this)
                .setTitle("删除")
                .setMessage("确定删除「" + e.name + "」？")
                .setPositiveButton("删除", (d, w) -> {
                    boolean ok = false;
                    try {
                        if (e.file != null) ok = e.file.delete();
                        else ok = getContentResolver().delete(e.uri, null, null) > 0;
                    } catch (Exception ignored) {
                    }
                    Ui.toast(BrowseActivity.this, ok ? "已删除" : "删除失败");
                    loadLocalDownloads();
                })
                .setNegativeButton("取消", null)
                .show();
    }

    private void moveLocal(final LocalEntry e) {
        if (e.vault) {
            Ui.toast(this, "加密夹里的文件请先「移出加密文件夹」");
            return;
        }
        final EditText input = new EditText(this);
        input.setHint("例如 电影（留空 = 下载根目录）");
        new AlertDialog.Builder(this)
                .setTitle("移动到指定文件夹")
                .setMessage("目标：Download/" + DL_FOLDER + "/<文件夹>")
                .setView(input)
                .setPositiveButton("移动", (d, w) -> {
                    String folder = input.getText().toString().trim()
                            .replaceAll("[\\\\/:*?\"<>|]", "_");
                    boolean ok = false;
                    try {
                        if (e.file != null) {
                            File target = folder.isEmpty()
                                    ? App.appDownloadDir(this)
                                    : new File(App.appDownloadDir(this), folder);
                            if (!target.exists()) target.mkdirs();
                            File dest = new File(target, e.name);
                            ok = e.file.renameTo(dest);
                        } else if (Build.VERSION.SDK_INT >= 29) {
                            ContentValues cv = new ContentValues();
                            cv.put(MediaStore.Downloads.RELATIVE_PATH,
                                    Environment.DIRECTORY_DOWNLOADS + "/" + DL_FOLDER
                                            + (folder.isEmpty() ? "" : "/" + folder));
                            ok = getContentResolver().update(e.uri, cv, null, null) > 0;
                        }
                    } catch (Exception ignored) {
                    }
                    Ui.toast(BrowseActivity.this, ok ? "已移动" : "移动失败（系统限制或同名文件已存在）");
                    loadLocalDownloads();
                })
                .setNegativeButton("取消", null)
                .show();
    }

    private void vaultLocal(final LocalEntry e) {
        try {
            if (e.vault) {
                File out = new File(App.appDownloadDir(this), e.name);
                copyTo(e.uri, out);
                if (e.file != null) e.file.delete();
                Ui.toast(this, "已移出加密夹 → 下载目录");
            } else {
                File target = new File(App.vaultDir(this), e.name);
                copyTo(e.uri, target);
                if (e.file != null) e.file.delete();
                else getContentResolver().delete(e.uri, null, null);
                Ui.toast(this, "已加入加密夹（应用私有目录，系统文件管理器看不到）");
            }
        } catch (Exception ex) {
            Ui.toast(this, "操作失败：" + (ex.getMessage() == null ? "" : ex.getMessage()));
        }
        loadLocalDownloads();
    }

    private void copyTo(Uri src, File dst) throws Exception {
        InputStream in = getContentResolver().openInputStream(src);
        if (in == null) throw new Exception("读不到源文件");
        File tmp = new File(dst.getAbsolutePath() + ".lanfile-part");
        try (OutputStream out = new java.io.FileOutputStream(tmp)) {
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            out.flush();
        } finally {
            try {
                in.close();
            } catch (Exception ignored) {
            }
        }
        if (!tmp.renameTo(dst)) {
            if (!(dst.delete() && tmp.renameTo(dst))) throw new Exception("写入失败");
        }
    }

    /**
     * 应用内文件浏览（不弹窗）：把共享目录的内容直接铺在当前界面之上。
     * 点文件夹下钻、点文件用系统应用打开（APK 走安装器）、长按可删除/查看信息。
     */
    private void showLocalBrowser(File startDir, JSONObject share) {
        browserRoot = startDir;
        browserRemote = share == null ? "" : share.optString("remote", "");
        browserDir = startDir;
        ensureBrowserPanel();
        if (browserPanel != null) browserPanel.setVisibility(View.VISIBLE);
        refreshBrowser();
    }

    private void ensureBrowserPanel() {
        if (browserPanel != null || contentBox == null) return;
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setBackgroundColor(Ui.WHITE);
        panel.setLayoutParams(new android.widget.FrameLayout.LayoutParams(-1, -1));

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setBackgroundColor(Color.parseColor("#F5F7FA"));
        bar.setPadding(Ui.dp(this, 10), Ui.dp(this, 6), Ui.dp(this, 10), Ui.dp(this, 6));
        TextView back = Ui.text(this, "← 返回", 12.5f, Ui.PRIMARY);
        back.setPadding(0, 0, Ui.dp(this, 10), 0);
        back.setOnClickListener(v -> panel.setVisibility(View.GONE));
        bar.addView(back);
        TextView up = Ui.text(this, "↑ 上级", 12.5f, Ui.PRIMARY);
        up.setPadding(0, 0, Ui.dp(this, 10), 0);
        up.setOnClickListener(v -> browserParent());
        bar.addView(up);
        browserPath = Ui.text(this, "", 10.5f, Ui.SUB);
        browserPath.setSingleLine(true);
        browserPath.setEllipsize(android.text.TextUtils.TruncateAt.MIDDLE);
        bar.addView(browserPath, new LinearLayout.LayoutParams(0, -2, 1f));
        panel.addView(bar);

        browserList = new ListView(this);
        browserList.setDivider(null);
        browserList.setDividerHeight(0);
        browserList.setCacheColorHint(Color.TRANSPARENT);
        browserList.setPadding(Ui.dp(this, 12), Ui.dp(this, 6), Ui.dp(this, 12), Ui.dp(this, 6));
        browserList.setClipToPadding(false);
        browserList.setAdapter(new BaseAdapter() {
            @Override public int getCount() { return browserKids.isEmpty() ? 1 : browserKids.size(); }

            @Override public Object getItem(int position) {
                return browserKids.isEmpty() ? null : browserKids.get(position);
            }

            @Override public long getItemId(int position) { return position; }

            @Override
            public View getView(int position, View convertView, ViewGroup parent) {
                if (browserKids.isEmpty()) {
                    TextView empty = Ui.text(BrowseActivity.this,
                            "这个文件夹是空的，点右下角「添加文件」放进来", 12.5f, Ui.SUB);
                    empty.setGravity(Gravity.CENTER);
                    empty.setPadding(0, Ui.dp(BrowseActivity.this, 24), 0, 0);
                    return empty;
                }
                File f = browserKids.get(position);
                LinearLayout row = new LinearLayout(BrowseActivity.this);
                row.setOrientation(LinearLayout.HORIZONTAL);
                row.setGravity(Gravity.CENTER_VERTICAL);
                row.setPadding(0, Ui.dp(BrowseActivity.this, 7), 0, Ui.dp(BrowseActivity.this, 7));
                android.widget.FrameLayout badgeBox = new android.widget.FrameLayout(BrowseActivity.this);
                int bs = Ui.dp(BrowseActivity.this, 32);
                badgeBox.setLayoutParams(new LinearLayout.LayoutParams(bs, bs));
                badgeBox.addView(Ui.badge(BrowseActivity.this,
                                f.isDirectory() ? "dir" : kindOf(f.getName()), 32),
                        new android.widget.FrameLayout.LayoutParams(bs, bs));
                row.addView(badgeBox);
                LinearLayout col = new LinearLayout(BrowseActivity.this);
                col.setOrientation(LinearLayout.VERTICAL);
                col.setPadding(Ui.dp(BrowseActivity.this, 10), 0, 0, 0);
                TextView nm = Ui.text(BrowseActivity.this, f.getName(), 13.5f, Ui.TEXT);
                nm.setSingleLine(true);
                nm.setEllipsize(android.text.TextUtils.TruncateAt.MIDDLE);
                TextView sub = Ui.text(BrowseActivity.this,
                        f.isDirectory() ? "文件夹"
                                : Ui.size(f.length()) + " · " + Ui.relTime(f.lastModified() / 1000L),
                        10.5f, Ui.SUB);
                col.addView(nm);
                col.addView(sub);
                row.addView(col, new LinearLayout.LayoutParams(0, -2, 1f));
                return row;
            }
        });
        browserList.setOnItemClickListener((p, v, pos, id) -> {
            if (pos < 0 || pos >= browserKids.size()) return;
            File f = browserKids.get(pos);
            if (f.isDirectory()) {
                browserDir = f;
                refreshBrowser();
            } else {
                openLocalFile(f);
            }
        });
        browserList.setOnItemLongClickListener((p, v, pos, id) -> {
            if (pos >= 0 && pos < browserKids.size()) browserItemMenu(browserKids.get(pos));
            return true;
        });
        panel.addView(browserList, new LinearLayout.LayoutParams(-1, 0, 1f));

        LinearLayout foot = new LinearLayout(this);
        foot.setOrientation(LinearLayout.HORIZONTAL);
        foot.setBackgroundColor(Ui.WHITE);
        foot.setPadding(Ui.dp(this, 8), Ui.dp(this, 8), Ui.dp(this, 8), Ui.dp(this, 8));
        TextView add = Ui.text(this, "添加文件", 13f, Ui.PRIMARY);
        add.setGravity(Gravity.CENTER);
        add.setPadding(0, Ui.dp(this, 10), 0, Ui.dp(this, 10));
        add.setLayoutParams(new LinearLayout.LayoutParams(0, -2, 1f));
        add.setOnClickListener(v -> pickFilesInto(browserDir, browserRemote));
        foot.addView(add);
        TextView sort = Ui.text(this, "排序", 13f, Ui.TEXT);
        sort.setGravity(Gravity.CENTER);
        sort.setPadding(0, Ui.dp(this, 10), 0, Ui.dp(this, 10));
        sort.setLayoutParams(new LinearLayout.LayoutParams(0, -2, 1f));
        sort.setOnClickListener(v -> chooseSort());
        foot.addView(sort);
        panel.addView(foot);

        contentBox.addView(panel);
        browserPanel = panel;
    }

    private void refreshBrowser() {
        browserKids.clear();
        if (browserDir != null && browserDir.isDirectory()) {
            File[] arr = browserDir.listFiles();
            if (arr != null) {
                for (File f : arr) {
                    if (!f.getName().endsWith(".lanfile-part")) browserKids.add(f);
                }
            }
        }
        java.util.Collections.sort(browserKids, (a, b) -> {
            if (a.isDirectory() != b.isDirectory()) return a.isDirectory() ? -1 : 1;
            switch (sortMode) {
                case 1:
                    return Long.compare(b.lastModified(), a.lastModified());
                case 2:
                    return Long.compare(b.length(), a.length());
                case 3: {
                    String ea = a.isDirectory() ? "" : extOf(a.getName());
                    String eb = b.isDirectory() ? "" : extOf(b.getName());
                    int c = ea.compareToIgnoreCase(eb);
                    if (c != 0) return c;
                    break;
                }
                default:
                    break;
            }
            return a.getName().compareToIgnoreCase(b.getName());
        });
        if (browserPath != null && browserDir != null) {
            browserPath.setText(browserDir.getAbsolutePath());
        }
        if (browserList != null && browserList.getAdapter() instanceof BaseAdapter) {
            ((BaseAdapter) browserList.getAdapter()).notifyDataSetChanged();
        }
    }

    private static String extOf(String name) {
        int i = name.lastIndexOf('.');
        return i > 0 && i < name.length() - 1 ? name.substring(i + 1) : "";
    }

    private void browserParent() {
        if (browserDir == null || browserRoot == null) return;
        File parent = browserDir.getParentFile();
        if (parent != null && parent.getAbsolutePath().startsWith(browserRoot.getAbsolutePath())) {
            browserDir = parent;
            refreshBrowser();
        } else {
            Ui.toast(this, "已经是最上层共享目录");
        }
    }

    private void browserItemMenu(final File f) {
        new AlertDialog.Builder(this)
                .setTitle(f.getName())
                .setItems(new String[]{"打开", "删除", "查看信息"}, (d, which) -> {
                    if (which == 0) {
                        if (f.isDirectory()) {
                            browserDir = f;
                            refreshBrowser();
                        } else {
                            openLocalFile(f);
                        }
                    } else if (which == 1) {
                        new AlertDialog.Builder(this).setTitle("删除")
                                .setMessage("删除「" + f.getName() + "」？")
                                .setPositiveButton("删除", (dd, ww) -> {
                                    deleteRecursive(f);
                                    refreshBrowser();
                                    refreshPhoneShares();
                                })
                                .setNegativeButton("取消", null).show();
                    } else {
                        new AlertDialog.Builder(this).setTitle("文件信息")
                                .setMessage("名称：" + f.getName()
                                        + "\n路径：" + f.getAbsolutePath()
                                        + "\n大小：" + (f.isDirectory() ? "文件夹" : Ui.size(f.length()))
                                        + "\n修改：" + Ui.relTime(f.lastModified() / 1000L))
                                .setPositiveButton("好", null).show();
                    }
                }).show();
    }

    private void openLocalFile(File f) {
        if (f.getName().toLowerCase().endsWith(".apk")) {
            installApk(f);
            return;
        }
        try {
            Intent i = new Intent(Intent.ACTION_VIEW);
            i.setDataAndType(FileProviderLite.uriFor(f), Downloader.guessMime(f.getName()));
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (Exception e) {
            Ui.toast(this, "没有能打开 " + f.getName() + " 的应用");
        }
    }

    /** APK 直接调系统安装器：已声明 REQUEST_INSTALL_PACKAGES，首次需用户允许本应用安装未知应用。 */
    private void installApk(File f) {
        try {
            if (!f.isFile() || !f.canRead()) {
                Ui.toast(this, "安装包不可读：" + f.getName());
                return;
            }
            Intent i = new Intent(Intent.ACTION_VIEW);
            i.setDataAndType(FileProviderLite.uriFor(f), "application/vnd.android.package-archive");
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (Exception e) {
            new AlertDialog.Builder(this)
                    .setTitle("无法调起安装器")
                    .setMessage("请在系统「设置 → 应用 → 成长虾局域网文件管家 → 安装未知应用」里允许，\n"
                            + "或把这个 APK 用系统文件管理器打开安装。\n\n" + e)
                    .setPositiveButton("去设置", (d, w) -> {
                        try {
                            startActivity(new Intent(
                                    android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                                    android.net.Uri.parse("package:" + getPackageName())));
                        } catch (Exception ignored) {
                        }
                    })
                    .setNegativeButton("好", null)
                    .show();
        }
    }

    private static void deleteRecursive(File f) {
        try {
            if (f.isDirectory()) {
                File[] kids = f.listFiles();
                if (kids != null) for (File k : kids) deleteRecursive(k);
            }
            f.delete();
        } catch (Exception ignored) {
        }
    }

    class LocalAdapter extends BaseAdapter {
        @Override public int getCount() { return localEntries.size(); }

        @Override public Object getItem(int position) { return localEntries.get(position); }

        @Override public long getItemId(int position) { return position; }

        @Override
        public View getView(int position, View convertView, ViewGroup parent) {
            LinearLayout row;
            TextView name, sub;
            android.widget.FrameLayout badgeBox;
            if (convertView == null) {
                row = new LinearLayout(BrowseActivity.this);
                row.setOrientation(LinearLayout.HORIZONTAL);
                row.setGravity(Gravity.CENTER_VERTICAL);
                row.setBackground(Ui.round(Ui.WHITE, Ui.dp(BrowseActivity.this, 12)));
                row.setPadding(Ui.dp(BrowseActivity.this, 12), Ui.dp(BrowseActivity.this, 9),
                        Ui.dp(BrowseActivity.this, 12), Ui.dp(BrowseActivity.this, 9));
                badgeBox = new android.widget.FrameLayout(BrowseActivity.this);
                badgeBox.setLayoutParams(new LinearLayout.LayoutParams(
                        Ui.dp(BrowseActivity.this, 34), Ui.dp(BrowseActivity.this, 34)));
                row.addView(badgeBox);
                LinearLayout col = new LinearLayout(BrowseActivity.this);
                col.setOrientation(LinearLayout.VERTICAL);
                col.setPadding(Ui.dp(BrowseActivity.this, 10), 0, 0, 0);
                name = Ui.text(BrowseActivity.this, "", 14f, Ui.TEXT);
                name.setSingleLine(true);
                name.setEllipsize(android.text.TextUtils.TruncateAt.MIDDLE);
                sub = Ui.text(BrowseActivity.this, "", 11f, Ui.SUB);
                sub.setSingleLine(true);
                col.addView(name);
                col.addView(sub);
                row.addView(col, new LinearLayout.LayoutParams(0, -2, 1f));
                row.setTag(new Object[]{badgeBox, name, sub});
            } else {
                row = (LinearLayout) convertView;
            }
            Object[] tags = (Object[]) row.getTag();
            badgeBox = (android.widget.FrameLayout) tags[0];
            name = (TextView) tags[1];
            sub = (TextView) tags[2];
            LocalEntry e = localEntries.get(position);
            badgeBox.removeAllViews();
            int bs = Ui.dp(BrowseActivity.this, 34);
            badgeBox.addView(Ui.badge(BrowseActivity.this,
                    e.vault ? "archive" : kindOf(e.name), 34),
                    new android.widget.FrameLayout.LayoutParams(bs, bs));
            name.setText(e.name);
            sub.setText(Ui.size(e.size) + " · " + Ui.relTime(e.mtime)
                    + (e.vault ? " · 加密夹（点开可见）" : ""));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
            lp.bottomMargin = Ui.dp(BrowseActivity.this, 6);
            row.setLayoutParams(lp);
            return row;
        }
    }

    private static String kindOf(String name) {
        String n = name == null ? "" : name.toLowerCase();
        int dot = n.lastIndexOf('.');
        String ext = dot >= 0 ? n.substring(dot + 1) : "";
        if (ext.matches("jpg|jpeg|png|gif|webp|bmp|heic")) return "image";
        if (ext.matches("mp4|mkv|mov|avi|webm|3gp|flv")) return "video";
        if (ext.matches("mp3|wav|flac|aac|m4a|ogg")) return "audio";
        if (ext.equals("pdf")) return "pdf";
        if (ext.matches("doc|docx|xls|xlsx|ppt|pptx|txt|md")) return "doc";
        if (ext.matches("zip|rar|7z|tar|gz")) return "archive";
        if (ext.equals("apk")) return "apk";
        if (ext.matches("exe|msi|bat|sh")) return "exe";
        return "text";
    }

    // ================= 底部工具条 =================
    private void showPlusMenu() {
        String[] ops = {"上传文件到电脑", "上传整个文件夹", "在电脑上新建文件夹", "刷新当前列表"};
        new AlertDialog.Builder(this)
                .setTitle("＋ 上传 / 新建")
                .setItems(ops, (d, w) -> {
                    if (w != 3 && tabMode != 0) {
                        switchTab(0);
                        Ui.toast(this, "已切到「电脑文件」，请重新点一次；新建/上传都作用于电脑");
                        return;
                    }
                    switch (w) {
                        case 0:
                            pickFile();
                            break;
                        case 1:
                            pickTree();
                            break;
                        case 2:
                            newFolder();
                            break;
                        default:
                            reloadCurrentTab();
                            break;
                    }
                })
                .show();
    }

    private void reloadCurrentTab() {
        if (tabMode == 2) loadLocalDownloads();
        else if (tabMode == 1) refreshPhoneShares();
        else reload();
    }

    private void showSettings() {
        String[] ops = {
                "搜索电脑文件（名称 / 扩展名 / 大小）",
                showHidden ? "隐藏文件：开（点击关闭）" : "隐藏文件：关（点击打开）",
                "共享文件夹到电脑",
                "共享文件夹管理（哪些文件暴露给电脑）",
                "手机收件箱（电脑拖入的文件）",
                "切换电脑",
                "关于 / 系统支持",
        };
        new AlertDialog.Builder(this)
                .setTitle("设置")
                .setItems(ops, (d, which) -> {
                    switch (which) {
                        case 0:
                            doSearch();
                            break;
                        case 1:
                            showHidden = !showHidden;
                            reload();
                            break;
                        case 2:
                            shareFolder();
                            break;
                        case 3:
                            showShareManager();
                            break;
                        case 4:
                            openPhoneInbox();
                            break;
                        case 5:
                            App.disconnect(this);   // 只断开当前连接，保留已授权电脑
                            startActivity(new Intent(this, PairActivity.class));
                            finish();
                            break;
                        default:
                            about();
                            break;
                    }
                })
                .show();
    }

    class FileAdapter extends BaseAdapter {

        @Override
        public int getCount() {
            return items.size();
        }

        @Override
        public Object getItem(int position) {
            return items.get(position);
        }

        @Override
        public long getItemId(int position) {
            return position;
        }

        @Override
        public View getView(int position, View convertView, ViewGroup parent) {
            LinearLayout row;
            android.widget.FrameLayout badgeBox;
            TextView name;
            TextView sub;

            if (convertView == null) {
                row = new LinearLayout(BrowseActivity.this);
                row.setOrientation(LinearLayout.HORIZONTAL);
                row.setGravity(Gravity.CENTER_VERTICAL);
                row.setBackground(Ui.round(Ui.WHITE, Ui.dp(BrowseActivity.this, 12)));
                row.setPadding(Ui.dp(BrowseActivity.this, 12), Ui.dp(BrowseActivity.this, 10),
                        Ui.dp(BrowseActivity.this, 12), Ui.dp(BrowseActivity.this, 10));

                badgeBox = new android.widget.FrameLayout(BrowseActivity.this);
                badgeBox.setLayoutParams(new LinearLayout.LayoutParams(
                        Ui.dp(BrowseActivity.this, 38), Ui.dp(BrowseActivity.this, 38)));
                row.addView(badgeBox);

                LinearLayout col = new LinearLayout(BrowseActivity.this);
                col.setOrientation(LinearLayout.VERTICAL);
                col.setPadding(Ui.dp(BrowseActivity.this, 12), 0, 0, 0);

                name = Ui.text(BrowseActivity.this, "", 14.5f, Ui.TEXT);
                name.setTypeface(Typeface.DEFAULT_BOLD);
                name.setSingleLine(true);
                name.setEllipsize(android.text.TextUtils.TruncateAt.MIDDLE);
                sub = Ui.text(BrowseActivity.this, "", 11f, Ui.SUB);
                col.addView(name);
                col.addView(sub);
                row.addView(col, new LinearLayout.LayoutParams(0, -2, 1f));

                row.setTag(new Object[]{badgeBox, name, sub});
            } else {
                row = (LinearLayout) convertView;
            }

            Object[] tags = (Object[]) row.getTag();
            badgeBox = (android.widget.FrameLayout) tags[0];
            name = (TextView) tags[1];
            sub = (TextView) tags[2];

            Item it = items.get(position);
            badgeBox.removeAllViews();
            int bs = Ui.dp(BrowseActivity.this, 38);
            badgeBox.addView(Ui.badge(BrowseActivity.this, it.kind, 38),
                    new android.widget.FrameLayout.LayoutParams(bs, bs));

            name.setText(it.name);
            if (it.isDir) {
                sub.setText(it.count >= 0 ? ("文件夹 · " + it.count + " 项") : "磁盘 / 目录");
            } else {
                sub.setText(Ui.size(it.size) + " · " + Ui.relTime(it.mtime));
            }

            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
            lp.bottomMargin = Ui.dp(BrowseActivity.this, 7);
            row.setLayoutParams(lp);
            return row;
        }
    }
}
