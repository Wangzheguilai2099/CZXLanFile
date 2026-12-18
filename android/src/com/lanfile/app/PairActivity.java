package com.lanfile.app;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONObject;

import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** 启动页：自动发现局域网电脑 + 配对授权。 */
public class PairActivity extends Activity {

    private static final int DISCOVER_PORT = 8766;
    private static final String PROBE = "LANFILE_DISCOVER";

    private LinearLayout listBox;
    private TextView statusText;
    private TextView currentBox;
    private final Map<String, String[]> found = new LinkedHashMap<>(); // key=ip:port -> [name, ip, port]
    private boolean scanning = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Ui.statusBar(this, Ui.BG, true);
        App.load(this);
        setContentView(buildUi());
        tryAutoEnter();
        scan();
    }

    // ---------------- 界面 ----------------
    private View buildUi() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Ui.BG);
        root.setPadding(Ui.dp(this, 20), Ui.dp(this, 28), Ui.dp(this, 20), Ui.dp(this, 20));

        // 品牌
        LinearLayout brand = new LinearLayout(this);
        brand.setOrientation(LinearLayout.HORIZONTAL);
        brand.setGravity(Gravity.CENTER_VERTICAL);
        ImageView logo = new ImageView(this);
        int ls = Ui.dp(this, 48);
        LinearLayout.LayoutParams llp = new LinearLayout.LayoutParams(ls, ls);
        logo.setLayoutParams(llp);
        logo.setImageResource(R.drawable.appicon);
        logo.setScaleType(ImageView.ScaleType.FIT_CENTER);
        brand.addView(logo);

        LinearLayout titles = new LinearLayout(this);
        titles.setOrientation(LinearLayout.VERTICAL);
        titles.setPadding(Ui.dp(this, 12), 0, 0, 0);
        TextView t1 = Ui.text(this, "成长虾局域网文件管家", 18f, Ui.TEXT);
        t1.setTypeface(Typeface.DEFAULT_BOLD);
        TextView t2 = Ui.text(this, "小工具 · 版本 " + App.VERSION, 11f, Ui.SUB);
        titles.addView(t1);
        titles.addView(t2);
        brand.addView(titles);
        root.addView(brand);

        TextView hint = Ui.text(this, "手机与电脑连同一个 Wi-Fi，就能直接浏览、下载、上传电脑上的文件。",
                13f, Ui.SUB);
        hint.setPadding(0, Ui.dp(this, 18), 0, Ui.dp(this, 14));
        hint.setLineSpacing(Ui.dp(this, 3), 1f);
        root.addView(hint);

        // 当前连接提示
        currentBox = new TextView(this);
        currentBox.setVisibility(View.GONE);
        currentBox.setTextSize(13f);
        currentBox.setPadding(Ui.dp(this, 14), Ui.dp(this, 11), Ui.dp(this, 14), Ui.dp(this, 11));
        LinearLayout.LayoutParams cbp = new LinearLayout.LayoutParams(-1, -2);
        cbp.bottomMargin = Ui.dp(this, 12);
        currentBox.setLayoutParams(cbp);
        root.addView(currentBox);

        // 设备列表卡片
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(Ui.round(Ui.WHITE, Ui.dp(this, 16)));
        card.setPadding(Ui.dp(this, 16), Ui.dp(this, 14), Ui.dp(this, 16), Ui.dp(this, 14));

        LinearLayout cardHead = new LinearLayout(this);
        cardHead.setOrientation(LinearLayout.HORIZONTAL);
        cardHead.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = Ui.text(this, "附近的电脑", 13f, Ui.SUB);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setLayoutParams(new LinearLayout.LayoutParams(0, -2, 1));
        cardHead.addView(title);
        statusText = Ui.text(this, "扫描中…", 12f, Ui.PRIMARY);
        cardHead.addView(statusText);
        card.addView(cardHead);

        ScrollView scroll = new ScrollView(this);
        LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(-1, 0, 1f);
        sp.topMargin = Ui.dp(this, 6);
        scroll.setLayoutParams(sp);
        listBox = new LinearLayout(this);
        listBox.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(listBox);
        card.addView(scroll);

        LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(-1, 0, 1f);
        card.setLayoutParams(cp);
        root.addView(card);

        // 底部按钮
        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setPadding(0, Ui.dp(this, 14), 0, 0);

        TextView rescan = new TextView(this);
        rescan.setText("重新扫描");
        rescan.setTextColor(Ui.PRIMARY);
        rescan.setTextSize(14f);
        rescan.setGravity(Gravity.CENTER);
        rescan.setPadding(0, Ui.dp(this, 12), 0, Ui.dp(this, 12));
        rescan.setBackground(Ui.round(Ui.WHITE, Ui.dp(this, 11)));
        LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(0, -2, 1f);
        rp.rightMargin = Ui.dp(this, 10);
        rescan.setLayoutParams(rp);
        rescan.setOnClickListener(v -> scan());
        actions.addView(rescan);

        TextView manual = new TextView(this);
        manual.setText("手动输入 IP");
        manual.setTextColor(Color.WHITE);
        manual.setTextSize(14f);
        manual.setTypeface(Typeface.DEFAULT_BOLD);
        manual.setGravity(Gravity.CENTER);
        manual.setPadding(0, Ui.dp(this, 12), 0, Ui.dp(this, 12));
        manual.setBackground(Ui.round(Ui.PRIMARY, Ui.dp(this, 11)));
        manual.setLayoutParams(new LinearLayout.LayoutParams(0, -2, 1f));
        manual.setOnClickListener(v -> manualConnect());
        actions.addView(manual);

        root.addView(actions);
        return root;
    }

    private void renderFound() {
        listBox.removeAllViews();
        if (found.isEmpty()) {
            TextView empty = Ui.text(this, "没有发现电脑。请确认：\n· 电脑端程序已启动\n· 手机和电脑在同一个 Wi-Fi\n· 电脑防火墙允许 成长虾局域网文件管家 通过",
                    12f, Ui.SUB);
            empty.setPadding(0, Ui.dp(this, 16), 0, Ui.dp(this, 16));
            empty.setLineSpacing(Ui.dp(this, 3), 1f);
            listBox.addView(empty);
            return;
        }
        for (Map.Entry<String, String[]> e : found.entrySet()) {
            final String[] v = e.getValue();
            listBox.addView(deviceRow(v[0], v[1], Integer.parseInt(v[2])));
        }
    }

    private View deviceRow(String name, String ip, int port) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(Ui.dp(this, 4), Ui.dp(this, 10), Ui.dp(this, 4), Ui.dp(this, 10));

        TextView icon = new TextView(this);
        icon.setText("PC");
        icon.setTextColor(Color.WHITE);
        icon.setTextSize(11f);
        icon.setTypeface(Typeface.DEFAULT_BOLD);
        icon.setGravity(Gravity.CENTER);
        int s = Ui.dp(this, 38);
        icon.setLayoutParams(new LinearLayout.LayoutParams(s, s));
        icon.setBackground(Ui.round(Ui.PRIMARY, Ui.dp(this, 10)));
        row.addView(icon);

        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(Ui.dp(this, 12), 0, 0, 0);
        // 简单标识：电脑名称为主标题（已简化，不显示沙箱长串），IP 为副标题（去掉端口，方便识别）
        String pcName = App.friendlyPcName(name);
        TextView n = Ui.text(this, pcName, 14f, Ui.TEXT);
        n.setTypeface(Typeface.DEFAULT_BOLD);
        boolean known = !App.tokenFor(ip, port).isEmpty();
        TextView a = Ui.text(this, known ? ip + " · 已授权，点击直接连接" : ip, 11f,
                known ? Ui.OK : Ui.SUB);
        a.setSingleLine(true);
        a.setEllipsize(android.text.TextUtils.TruncateAt.END);
        col.addView(n);
        col.addView(a);
        row.addView(col, new LinearLayout.LayoutParams(0, -2, 1f));

        TextView go = Ui.text(this, known ? "直连" : "连接", 13f, Ui.PRIMARY);
        go.setPadding(Ui.dp(this, 12), Ui.dp(this, 6), Ui.dp(this, 12), Ui.dp(this, 6));
        go.setBackground(Ui.roundStroke(Color.parseColor("#EAF0FF"), Ui.dp(this, 9),
                Color.parseColor("#D6E2FF"), Ui.dp(this, 1)));
        row.addView(go);

        row.setOnClickListener(v -> {
            // 已授权过的电脑：直接用保存的令牌连回去，不再要求输入配对码
            if (!App.tokenFor(ip, port).isEmpty()) directConnect(name, ip, port);
            else askCode(name, ip, port);
        });
        row.setBackground(Ui.round(Color.parseColor("#FAFBFD"), Ui.dp(this, 10)));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.topMargin = Ui.dp(this, 6);
        row.setLayoutParams(lp);
        return row;
    }

    // ---------------- 扫描 ----------------
    private void scan() {
        if (scanning) return;
        scanning = true;
        found.clear();
        renderFound();
        statusText.setText("扫描中…");
        statusText.setTextColor(Ui.PRIMARY);

        new Thread(() -> {
            try {
                DatagramSocket ds = new DatagramSocket();
                ds.setBroadcast(true);
                ds.setSoTimeout(400);
                byte[] probe = PROBE.getBytes("UTF-8");
                // 255.255.255.255 在部分路由器下会被丢弃，同时往本机网段的定向广播地址再发一次
                InetAddress all = InetAddress.getByName("255.255.255.255");
                ds.send(new DatagramPacket(probe, probe.length, new InetSocketAddress(all, DISCOVER_PORT)));
                String[] extra = localBroadcastAddresses();
                for (String host : extra) {
                    try {
                        ds.send(new DatagramPacket(probe, probe.length,
                                new InetSocketAddress(InetAddress.getByName(host), DISCOVER_PORT)));
                    } catch (Exception ignored) {
                    }
                }

                long deadline = System.currentTimeMillis() + 2600;
                byte[] buf = new byte[2048];
                while (System.currentTimeMillis() < deadline) {
                    DatagramPacket resp = new DatagramPacket(buf, buf.length);
                    try {
                        ds.receive(resp);
                    } catch (Exception te) {
                        continue;
                    }
                    try {
                        String json = new String(resp.getData(), 0, resp.getLength(), "UTF-8");
                        JSONObject o = new JSONObject(json);
                        String ip = resp.getAddress().getHostAddress();
                        int port = o.optInt("port", 8765);
                        String name = o.optString("device_name", "电脑");
                        found.put(ip + ":" + port, new String[]{name, ip, String.valueOf(port)});
                        runOnUiThread(this::renderFound);
                    } catch (Exception ignored) {
                    }
                }
                ds.close();
            } catch (Exception ignored) {
            }
            runOnUiThread(() -> {
                scanning = false;
                statusText.setText(found.isEmpty() ? "未发现" : "发现 " + found.size() + " 台");
                statusText.setTextColor(found.isEmpty() ? Ui.SUB : Ui.OK);
                renderFound();
            });
        }).start();
    }

    /** 计算本机所在网段的定向广播地址，提升跨路由器的发现成功率。 */
    private String[] localBroadcastAddresses() {
        List<String> out = new ArrayList<>();
        try {
            java.util.Enumeration<java.net.NetworkInterface> ifs = java.net.NetworkInterface.getNetworkInterfaces();
            while (ifs.hasMoreElements()) {
                java.net.NetworkInterface ni = ifs.nextElement();
                if (!ni.isUp() || ni.isLoopback()) continue;
                for (java.net.InterfaceAddress ia : ni.getInterfaceAddresses()) {
                    InetAddress b = ia.getBroadcast();
                    if (b != null) out.add(b.getHostAddress());
                }
            }
        } catch (Exception ignored) {
        }
        return out.toArray(new String[0]);
    }

    // ---------------- 配对 ----------------
    private void askCode(String name, String ip, int port) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(Ui.dp(this, 20), Ui.dp(this, 10), Ui.dp(this, 20), 0);

        TextView tip = Ui.text(this, "在电脑端窗口中找到 6 位配对码并输入", 13f, Ui.SUB);
        box.addView(tip);

        EditText input = new EditText(this);
        input.setHint("6 位数字");
        input.setInputType(InputType.TYPE_CLASS_NUMBER);
        input.setTextSize(22f);
        input.setGravity(Gravity.CENTER);
        input.setLetterSpacing(0.3f);
        LinearLayout.LayoutParams ip2 = new LinearLayout.LayoutParams(-1, -2);
        ip2.topMargin = Ui.dp(this, 10);
        input.setLayoutParams(ip2);
        box.addView(input);

        AlertDialog dlg = new AlertDialog.Builder(this)
                .setTitle("配对 " + name)
                .setView(box)
                .setPositiveButton("连接", null)
                .setNegativeButton("取消", null)
                .create();
        dlg.setOnShowListener(d -> dlg.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String code = input.getText().toString().trim();
            if (code.length() < 4) {
                Ui.toast(this, "请输入 6 位配对码");
                return;
            }
            dlg.dismiss();
            doPair(name, ip, port, code);
        }));
        dlg.show();
    }

    private void doPair(String name, String ip, int port, String code) {
        statusText.setText("正在配对…");
        new Thread(() -> {
            try {
                JSONObject body = new JSONObject();
                body.put("code", code);
                body.put("device", App.friendlyPhoneName(android.os.Build.MODEL, ip));
                try {
                    String androidId = android.provider.Settings.Secure.getString(
                            getContentResolver(), android.provider.Settings.Secure.ANDROID_ID);
                    if (androidId != null && !androidId.isEmpty()) body.put("device_id", androidId);
                } catch (Exception ignored) {
                }
                App.host = ip;
                App.port = port;
                App.token = "";
                JSONObject r = Api.post("/api/pair", body);
                String token = r.optString("token", "");
                if (token.isEmpty()) throw new Exception("没有拿到令牌");
                App.token = token;
                App.deviceName = r.optString("device_name", name);
                App.allowWrite = r.optBoolean("allow_write", true);
                App.allowDelete = r.optBoolean("allow_delete", true);
                App.phoneShareRoot = r.optString("phone_share_root", "");
                App.save(this);
                App.rememberHost(this, App.deviceName, ip, port, token);
                runOnUiThread(() -> {
                    Ui.toast(this, "已连接到 " + App.friendlyPcName(App.deviceName));
                    enterBrowse();
                });
            } catch (Exception e) {
                runOnUiThread(() -> {
                    String msg = e.getMessage() == null ? "配对失败" : e.getMessage();
                    if (msg.contains("配对码")) msg = "配对码不正确或在电脑端已失效，请重新查看";
                    Ui.toast(this, msg);
                    statusText.setText("配对失败");
                    statusText.setTextColor(Ui.DANGER);
                });
            }
        }).start();
    }

    /**
     * 已授权过的电脑：用本地保存的令牌直接连回去，不再要求输入配对码。
     * 只有令牌失效（电脑端被撤销/移除授权，返回 401）时才回落到配对码流程。
     */
    private void directConnect(String name, String ip, int port) {
        String saved = App.tokenFor(ip, port);
        statusText.setText("正在连接…");
        statusText.setTextColor(Ui.PRIMARY);
        new Thread(() -> {
            String oldHost = App.host, oldToken = App.token;
            int oldPort = App.port;
            try {
                App.host = ip;
                App.port = port;
                App.token = saved;
                JSONObject info = Api.get("/api/info");
                String pc = info.optString("device_name", name);
                App.deviceName = pc;
                App.allowWrite = info.optBoolean("allow_write", true);
                App.allowDelete = info.optBoolean("allow_delete", true);
                App.phoneShareRoot = info.optString("phone_share_root", App.phoneShareRoot);
                App.save(this);
                App.rememberHost(this, pc, ip, port, saved);
                runOnUiThread(() -> {
                    Ui.toast(this, "已连接 " + App.friendlyPcName(pc));
                    enterBrowse();
                });
            } catch (Api.ApiException ae) {
                // 令牌失效或没权限：恢复现场，走配对码
                App.host = oldHost;
                App.port = oldPort;
                App.token = oldToken;
                App.forgetHost(ip);
                App.save(this);
                runOnUiThread(() -> {
                    statusText.setText("需要重新授权");
                    statusText.setTextColor(Ui.SUB);
                    Ui.toast(this, "这台电脑的授权已失效，请输入配对码");
                    askCode(name, ip, port);
                });
            } catch (Exception e) {
                App.host = oldHost;
                App.port = oldPort;
                App.token = oldToken;
                runOnUiThread(() -> {
                    statusText.setText("连接失败");
                    statusText.setTextColor(Ui.DANGER);
                    Ui.toast(this, "连不上这台电脑，请确认电脑端程序在运行");
                });
            }
        }).start();
    }

    private void manualConnect() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(Ui.dp(this, 20), Ui.dp(this, 10), Ui.dp(this, 20), 0);
        TextView tip = Ui.text(this, "输入电脑端显示的地址，例如 192.168.1.20:8765", 13f, Ui.SUB);
        box.addView(tip);
        EditText input = new EditText(this);
        input.setHint("192.168.1.20:8765");
        input.setInputType(InputType.TYPE_TEXT_VARIATION_URI);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.topMargin = Ui.dp(this, 10);
        input.setLayoutParams(lp);
        box.addView(input);

        new AlertDialog.Builder(this)
                .setTitle("手动连接")
                .setView(box)
                .setNegativeButton("取消", null)
                .setPositiveButton("下一步", (d, w) -> {
                    String raw = input.getText().toString().trim().replace("http://", "");
                    if (raw.isEmpty()) return;
                    String ip = raw;
                    int port = 8765;
                    if (raw.contains(":")) {
                        String[] parts = raw.split(":");
                        ip = parts[0];
                        try {
                            port = Integer.parseInt(parts[1]);
                        } catch (Exception ignored) {
                        }
                    }
                    askCode(ip, ip, port);
                })
                .show();
    }

    // ---------------- 自动进入 ----------------
    private void tryAutoEnter() {
        if (!App.paired()) return;
        new Thread(() -> {
            try {
                JSONObject p = Api.ping(App.host, App.port);
                App.deviceName = p.optString("device_name", App.deviceName);
                runOnUiThread(() -> {
                    showCurrent("已连接 " + App.friendlyPcName(App.deviceName) + " · " + App.host);
                    enterBrowse();
                });
            } catch (Exception e) {
                runOnUiThread(() -> showCurrent(null));
            }
        }).start();
    }

    private void showCurrent(String text) {
        if (text == null) {
            currentBox.setText("上次连接的电脑当前不在线，请确认电脑端程序已启动");
            currentBox.setTextColor(Color.parseColor("#B54708"));
            currentBox.setBackground(Ui.round(Color.parseColor("#FFF6E5"), Ui.dp(this, 12)));
        } else {
            currentBox.setText(text);
            currentBox.setTextColor(Ui.OK);
            currentBox.setBackground(Ui.round(Color.parseColor("#E9F8EF"), Ui.dp(this, 12)));
        }
        currentBox.setVisibility(View.VISIBLE);
    }

    private void enterBrowse() {
        startActivity(new Intent(this, BrowseActivity.class));
        finish();
    }
}
