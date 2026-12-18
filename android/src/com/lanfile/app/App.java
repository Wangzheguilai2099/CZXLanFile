package com.lanfile.app;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.Environment;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;

/** 全局状态：当前连接的电脑与令牌，持久化到 SharedPreferences。 */
public class App {

    public static final String VERSION = "1.0.4";
    public static final String DEFAULT_SHARE_DIR = "CZX-DOWNLOAD";

    public static String host = "";
    public static int port = 8765;
    public static String token = "";
    public static String deviceName = "";
    public static boolean allowWrite = true;
    public static boolean allowDelete = true;
    public static String phoneShareRoot = "";
    public static String shareTrees = "[]";
    /** 已授权过的电脑：[{ip,port,name,token,last}]，用于免配对码直连。 */
    public static String knownHosts = "[]";

    private static SharedPreferences prefs(Context ctx) {
        return ctx.getApplicationContext().getSharedPreferences("lanfile", Context.MODE_PRIVATE);
    }

    public static void save(Context ctx) {
        prefs(ctx).edit()
                .putString("host", host)
                .putInt("port", port)
                .putString("token", token)
                .putString("deviceName", deviceName)
                .putBoolean("allowWrite", allowWrite)
                .putBoolean("allowDelete", allowDelete)
                .putString("phoneShareRoot", phoneShareRoot)
                .putString("shareTrees", shareTrees)
                .putString("knownHosts", knownHosts)
                .apply();
    }

    public static void load(Context ctx) {
        SharedPreferences p = prefs(ctx);
        host = p.getString("host", "");
        port = p.getInt("port", 8765);
        token = p.getString("token", "");
        deviceName = p.getString("deviceName", "");
        allowWrite = p.getBoolean("allowWrite", true);
        allowDelete = p.getBoolean("allowDelete", true);
        phoneShareRoot = p.getString("phoneShareRoot", "");
        shareTrees = p.getString("shareTrees", "[]");
        knownHosts = p.getString("knownHosts", "[]");
    }

    public static void forget(Context ctx) {
        host = "";
        token = "";
        deviceName = "";
        prefs(ctx).edit().clear().apply();
    }

    /**
     * 「切换电脑」用：断开当前连接，但**保留**已授权电脑列表与共享设置。
     * 这样回到电脑列表时，以前连过的电脑可以直接点「直连」，不会被要求重新配对。
     */
    public static void disconnect(Context ctx) {
        host = "";
        port = 8765;
        token = "";
        deviceName = "";
        save(ctx);
    }

    /** 本机局域网 IPv4（优先 wlan），拿不到返回空串。 */
    public static String localIp() {
        try {
            java.util.Enumeration<java.net.NetworkInterface> ifs =
                    java.net.NetworkInterface.getNetworkInterfaces();
            String fallback = "";
            while (ifs.hasMoreElements()) {
                java.net.NetworkInterface ni = ifs.nextElement();
                if (!ni.isUp() || ni.isLoopback()) continue;
                for (java.net.InterfaceAddress ia : ni.getInterfaceAddresses()) {
                    java.net.InetAddress a = ia.getAddress();
                    if (!(a instanceof java.net.Inet4Address) || a.isLoopbackAddress()) continue;
                    String ip = a.getHostAddress();
                    if (ip.startsWith("169.254.")) continue;
                    if (ni.getName() != null && ni.getName().startsWith("wlan")) return ip;
                    if (fallback.isEmpty()) fallback = ip;
                }
            }
            return fallback;
        } catch (Exception e) {
            return "";
        }
    }

    /**
     * 本机在电脑 phone_shares 下的目录名：「手机名_本机IP」。
     * 电脑端按末尾 IP 匹配授权设备，所以这里必须是**手机**的名字和 IP（早期版本误用了电脑名，会导致电脑侧对不上设备）。
     */
    public static String shareDirName() {
        String ip = localIp();
        String nm = friendlyPhoneName(android.os.Build.MODEL, ip);
        String safe = nm.replaceAll("[\\\\/:*?\"<>|\\s]+", "_");
        if (safe.isEmpty()) safe = "安卓手机";
        return safe + "_" + (ip.isEmpty() ? "unknown" : ip);
    }

    // ---------------- 简易长整型偏好（未同步时间等） ----------------

    public static long getLong(Context ctx, String key, long def) {
        try {
            return prefs(ctx).getLong(key, def);
        } catch (Exception e) {
            return def;
        }
    }

    public static void putLong(Context ctx, String key, long value) {
        try {
            prefs(ctx).edit().putLong(key, value).apply();
        } catch (Exception ignored) {
        }
    }

    public static boolean paired() {
        return host != null && !host.isEmpty() && token != null && !token.isEmpty();
    }

    public static String baseUrl() {
        return "http://" + host + ":" + port;
    }

    // ---------------- 已知电脑（免重复配对） ----------------

    /** 记录/更新一台已授权的电脑；同一 ip:port 只保留一条，令牌取最新。 */
    public static void rememberHost(Context ctx, String name, String ip, int port, String tok) {
        try {
            JSONArray arr = new JSONArray(knownHosts);
            JSONArray out = new JSONArray();
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.optJSONObject(i);
                if (o == null) continue;
                if (ip.equals(o.optString("ip", "")) && port == o.optInt("port", 8765)) continue;
                out.put(o);
            }
            JSONObject o = new JSONObject();
            o.put("ip", ip);
            o.put("port", port);
            o.put("name", friendlyPcName(name));
            o.put("token", tok);
            o.put("last", System.currentTimeMillis() / 1000L);
            out.put(o);
            knownHosts = out.toString();
            save(ctx);
        } catch (Exception ignored) {
        }
    }

    /** 查 ip:port 是否已授权过，返回保存的 token；没有返回空串。 */
    public static String tokenFor(String ip, int port) {
        try {
            JSONArray arr = new JSONArray(knownHosts);
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.optJSONObject(i);
                if (o == null) continue;
                if (ip.equals(o.optString("ip", "")) && port == o.optInt("port", 8765)) {
                    return o.optString("token", "");
                }
            }
        } catch (Exception ignored) {
        }
        return "";
    }

    public static void forgetHost(String ip) {
        try {
            JSONArray arr = new JSONArray(knownHosts);
            JSONArray out = new JSONArray();
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.optJSONObject(i);
                if (o == null) continue;
                if (ip != null && ip.equals(o.optString("ip", ""))) continue;
                out.put(o);
            }
            knownHosts = out.toString();
        } catch (Exception ignored) {
        }
    }

    // ---------------- 名称简化（与电脑端 naming.py 规则镜像） ----------------

    private static final String[] JUNK_HINTS = {
            "sandbox", "vefaas", "buildkit", "localhost", "127.0.0.1",
            "docker", "container", "kube", "ip-10-", "ip-172-", "ip-192-", "unknown"
    };

    private static boolean looksJunk(String name) {
        String n = name == null ? "" : name.trim();
        if (n.isEmpty()) return true;
        String low = n.toLowerCase();
        for (String h : JUNK_HINTS) if (low.contains(h)) return true;
        if (n.matches("[a-z0-9][a-z0-9._-]{18,}") && (n.contains("-") || n.contains("."))) return true;
        return n.length() > 32;
    }

    private static String ipTail(String ip) {
        String tail = "";
        for (String part : (ip == null ? "" : ip).split("\\.")) {
            if (part.matches("\\d+")) tail = part;
        }
        return tail;
    }

    /** 手机名：正常机型名（LIO-AN00 等）原样，异常长串换成「安卓手机-IP末段」。 */
    public static String friendlyPhoneName(String name, String ip) {
        String n = name == null ? "" : name.trim();
        if (!looksJunk(n)) return n.length() > 40 ? n.substring(0, 40) : n;
        String tail = ipTail(ip);
        return tail.isEmpty() ? "安卓手机" : "安卓手机-" + tail;
    }

    /** 电脑名：DESKTOP-XXXXXXX / LAPTOP-XXXXXXX 保留，其余简化成「电脑」或「电脑-末段」。 */
    public static String friendlyPcName(String name) {
        String n = name == null ? "" : name.trim();
        if (n.isEmpty()) return "我的电脑";
        String up = n.toUpperCase();
        if (up.startsWith("DESKTOP-") || up.startsWith("LAPTOP-")) {
            return n.length() > 40 ? n.substring(0, 40) : n;
        }
        if (!looksJunk(n)) return n.length() > 40 ? n.substring(0, 40) : n;
        return "电脑";
    }

    // ---------------- 目录 ----------------

    /** 应用专属下载目录（Android 10+ 免权限），Downloader 的落盘位置之一。 */
    public static File appDownloadDir(Context ctx) {
        File base = ctx.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS);
        if (base == null) base = ctx.getFilesDir();
        File dir = new File(base, DEFAULT_SHARE_DIR);
        if (!dir.exists()) dir.mkdirs();
        return dir;
    }

    /** 加密夹：应用私有目录，系统文件管理器和其它应用都看不到（不等同 AES 加密）。 */
    public static File vaultDir(Context ctx) {
        File dir = new File(ctx.getFilesDir(), "vault");
        if (!dir.exists()) dir.mkdirs();
        return dir;
    }

    /**
     * 确保本机默认共享目录 CZX-DOWNLOAD 存在并登记到 shareTrees。
     * 位于应用专属外部 Download 目录（Android 10+ 免存储权限），手机共享 Tab 可一键同步到电脑。
     */
    public static File ensureDefaultShare(Context ctx) {
        File dir = appDownloadDir(ctx);
        try {
            JSONArray arr = new JSONArray(shareTrees);
            boolean exists = false;
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.optJSONObject(i);
                if (o == null) continue;
                if (DEFAULT_SHARE_DIR.equals(o.optString("remote", ""))
                        || dir.getAbsolutePath().equals(o.optString("path", ""))) {
                    exists = true;
                    break;
                }
            }
            if (!exists) {
                JSONObject o = new JSONObject();
                o.put("local", DEFAULT_SHARE_DIR);
                o.put("remote", DEFAULT_SHARE_DIR);
                o.put("type", "file");
                o.put("path", dir.getAbsolutePath());
                o.put("time", System.currentTimeMillis() / 1000L);
                arr.put(o);
                shareTrees = arr.toString();
                save(ctx);
            }
        } catch (Exception ignored) {
        }
        return dir;
    }
}
