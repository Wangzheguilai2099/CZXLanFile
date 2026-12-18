package com.lanfile.app;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;

/** 与电脑端通信的极简 HTTP 封装。所有方法都是阻塞的，请在子线程调用。 */
public class Api {

    public static final int CONNECT_TIMEOUT = 6000;

    public interface Progress {
        void onProgress(long done, long total);
    }

    public static class ApiException extends Exception {
        public int status;

        public ApiException(String msg, int status) {
            super(msg);
            this.status = status;
        }
    }

    public static String enc(String v) {
        try {
            return URLEncoder.encode(v == null ? "" : v, "UTF-8").replace("+", "%20");
        } catch (Exception e) {
            return "";
        }
    }

    private static HttpURLConnection open(String path, String method, int readTimeout) throws IOException {
        URL url = new URL("http://" + App.host + ":" + App.port + path);
        HttpURLConnection c = (HttpURLConnection) url.openConnection();
        c.setRequestMethod(method);
        c.setConnectTimeout(CONNECT_TIMEOUT);
        c.setReadTimeout(readTimeout);
        c.setRequestProperty("Accept", "application/json");
        if (App.token != null && !App.token.isEmpty()) {
            c.setRequestProperty("Authorization", "Bearer " + App.token);
        }
        return c;
    }

    private static String readAll(InputStream in) throws IOException {
        if (in == null) return "";
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) bos.write(buf, 0, n);
        in.close();
        return new String(bos.toByteArray(), "UTF-8");
    }

    private static JSONObject parse(String body, int status) throws ApiException {
        try {
            JSONObject o = new JSONObject(body == null || body.isEmpty() ? "{}" : body);
            if (status >= 400 || !o.optBoolean("ok", true)) {
                String msg = o.optString("error", "请求失败");
                throw new ApiException(msg, status);
            }
            return o;
        } catch (JSONException e) {
            throw new ApiException("返回数据格式异常", status);
        }
    }

    /** GET，path 需自带 query 且已编码。 */
    public static JSONObject get(String path) throws IOException, ApiException {
        HttpURLConnection c = open(path, "GET", 20000);
        int status = c.getResponseCode();
        String body = status >= 400 ? readAll(c.getErrorStream()) : readAll(c.getInputStream());
        c.disconnect();
        return parse(body, status);
    }

    public static JSONObject get(String path, int readTimeout) throws IOException, ApiException {
        HttpURLConnection c = open(path, "GET", readTimeout);
        int status = c.getResponseCode();
        String body = status >= 400 ? readAll(c.getErrorStream()) : readAll(c.getInputStream());
        c.disconnect();
        return parse(body, status);
    }

    public static JSONObject post(String path, JSONObject body) throws IOException, ApiException {
        HttpURLConnection c = open(path, "POST", 20000);
        byte[] data = body == null ? new byte[0] : body.toString().getBytes("UTF-8");
        c.setDoOutput(true);
        c.setRequestProperty("Content-Type", "application/json; charset=utf-8");
        c.setFixedLengthStreamingMode(data.length);
        OutputStream out = c.getOutputStream();
        out.write(data);
        out.close();
        int status = c.getResponseCode();
        String resp = status >= 400 ? readAll(c.getErrorStream()) : readAll(c.getInputStream());
        c.disconnect();
        return parse(resp, status);
    }

    /** 免认证的探测，用于局域网扫描后确认目标可用。 */
    public static JSONObject ping(String host, int port) throws IOException, ApiException {
        URL url = new URL("http://" + host + ":" + port + "/api/ping");
        HttpURLConnection c = (HttpURLConnection) url.openConnection();
        c.setConnectTimeout(1500);
        c.setReadTimeout(3000);
        int status = c.getResponseCode();
        String body = status >= 400 ? readAll(c.getErrorStream()) : readAll(c.getInputStream());
        c.disconnect();
        return parse(body, status);
    }

    /** 读取二进制流（图片、文本等）到内存。 */
    public static byte[] bytes(String path) throws IOException {
        HttpURLConnection c = open(path, "GET", 30000);
        InputStream in = c.getInputStream();
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) bos.write(buf, 0, n);
        in.close();
        c.disconnect();
        return bos.toByteArray();
    }

    public static Bitmap bitmap(String path) throws IOException {
        HttpURLConnection c = open(path, "GET", 20000);
        InputStream in = c.getInputStream();
        Bitmap bm = BitmapFactory.decodeStream(in);
        in.close();
        c.disconnect();
        return bm;
    }

    /** 生成文件流地址。令牌同时放进 query，避免播放器不透传自定义请求头时被拒。 */
    public static String rawUrl(String path, boolean download) {
        String u = "/api/raw?path=" + enc(path) + "&tk=" + enc(App.token);
        if (download) u += "&dl=1";
        return u;
    }

    /** 下载到本地文件，用于在线播放失败后的兜底。 */
    public static void downloadTo(String path, java.io.File dest, Progress cb) throws IOException {
        HttpURLConnection c = open(path, "GET", 60000);
        int status = c.getResponseCode();
        if (status >= 400) {
            c.disconnect();
            throw new IOException("HTTP " + status);
        }
        long total = c.getContentLength();
        InputStream in = c.getInputStream();
        java.io.FileOutputStream out = new java.io.FileOutputStream(dest);
        try {
            byte[] buf = new byte[65536];
            int n;
            long done = 0;
            while ((n = in.read(buf)) > 0) {
                out.write(buf, 0, n);
                done += n;
                if (cb != null) cb.onProgress(done, total);
            }
        } finally {
            try {
                out.close();
            } catch (Exception ignored) {
            }
            try {
                in.close();
            } catch (Exception ignored) {
            }
            c.disconnect();
        }
    }

    /** 下载到任意输出流（如 MediaStore），支持进度回调与外部取消。 */
    public static void downloadToStream(String path, java.io.OutputStream out, Progress cb,
                                        java.util.concurrent.atomic.AtomicBoolean cancel) throws IOException {
        HttpURLConnection c = open(path, "GET", 60000);
        int status = c.getResponseCode();
        if (status >= 400) {
            c.disconnect();
            throw new IOException("HTTP " + status);
        }
        long total = c.getContentLengthLong();
        InputStream in = c.getInputStream();
        byte[] buf = new byte[65536];
        int n;
        long done = 0;
        try {
            while ((n = in.read(buf)) > 0) {
                if (cancel != null && cancel.get()) throw new IOException("已取消");
                out.write(buf, 0, n);
                done += n;
                if (cb != null) cb.onProgress(done, total);
            }
            out.flush();
        } finally {
            try { out.close(); } catch (Exception ignored) {}
            try { in.close(); } catch (Exception ignored) {}
            c.disconnect();
        }
    }

    /** 上传：以原始字节流 POST，服务端按 Content-Length 落盘。 */
    public static JSONObject upload(String dir, String name, InputStream in, long size, Progress cb)
            throws IOException, ApiException {
        return upload(dir, name, in, size, 0L, false, cb);
    }

    /**
     * 上传（带增量参数）：mtimeSec 传本机文件修改时间，skipSame=true 时
     * 服务端发现目标文件大小与修改时间一致就直接跳过，不重写磁盘。
     */
    public static JSONObject upload(String dir, String name, InputStream in, long size,
                                    long mtimeSec, boolean skipSame, Progress cb)
            throws IOException, ApiException {
        String path = "/api/upload?dir=" + enc(dir) + "&name=" + enc(name)
                + "&mtime=" + mtimeSec + (skipSame ? "&skip_same=1" : "");
        HttpURLConnection c = open(path, "POST", 60000);
        c.setDoOutput(true);
        c.setRequestProperty("Content-Type", "application/octet-stream");
        if (size > 0) c.setFixedLengthStreamingMode(size);
        else c.setChunkedStreamingMode(65536);
        OutputStream out = c.getOutputStream();
        byte[] buf = new byte[65536];
        int n;
        long done = 0;
        while ((n = in.read(buf)) > 0) {
            out.write(buf, 0, n);
            done += n;
            if (cb != null) cb.onProgress(done, size);
        }
        out.flush();
        out.close();
        in.close();
        int status = c.getResponseCode();
        String resp = status >= 400 ? readAll(c.getErrorStream()) : readAll(c.getInputStream());
        c.disconnect();
        return parse(resp, status);
    }
}
