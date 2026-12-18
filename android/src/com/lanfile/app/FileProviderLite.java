package com.lanfile.app;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;

/**
 * 极简文件内容提供者（不引入 AndroidX，所以不用官方 FileProvider）。
 * 只做一件事：把应用私有目录/应用外部目录里的文件以 content:// 形式交给别的 App 打开，
 * 避免 Android 7.0+ 直接用 file:// 触发 FileUriExposedException。
 */
public class FileProviderLite extends ContentProvider {

    public static final String AUTHORITY = "com.lanfile.app.files";

    /** 生成可被外部 App 读取的 content uri。 */
    public static Uri uriFor(File f) {
        return new Uri.Builder().scheme("content").authority(AUTHORITY)
                .appendPath(f.getAbsolutePath()).build();
    }

    private static boolean allowed(Context ctx, File f) {
        try {
            String p = f.getCanonicalPath();
            String[] roots = {
                    ctx.getFilesDir().getCanonicalPath(),
                    ctx.getCacheDir().getCanonicalPath(),
                    ctx.getExternalFilesDir(null) == null ? "" : ctx.getExternalFilesDir(null).getCanonicalPath(),
            };
            for (String r : roots) {
                if (!r.isEmpty() && p.startsWith(r)) return true;
            }
        } catch (Exception ignored) {
        }
        return false;
    }

    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        File f = new File(uri.getPath() == null ? "" : uri.getPath());
        if (getContext() == null || !allowed(getContext(), f) || !f.isFile()) {
            throw new FileNotFoundException(String.valueOf(uri));
        }
        return ParcelFileDescriptor.open(f, ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override
    public Cursor query(Uri uri, String[] projection, String selection, String[] selectionArgs,
                        String sortOrder) {
        File f = new File(uri.getPath() == null ? "" : uri.getPath());
        String[] cols = projection != null ? projection
                : new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE};
        MatrixCursor c = new MatrixCursor(cols, 1);
        Object[] row = new Object[cols.length];
        for (int i = 0; i < cols.length; i++) {
            if (OpenableColumns.DISPLAY_NAME.equals(cols[i])) row[i] = f.getName();
            else if (OpenableColumns.SIZE.equals(cols[i])) row[i] = f.length();
            else row[i] = null;
        }
        c.addRow(row);
        return c;
    }

    @Override
    public String getType(Uri uri) {
        File f = new File(uri.getPath() == null ? "" : uri.getPath());
        return Downloader.guessMime(f.getName());
    }

    @Override
    public Uri insert(Uri uri, ContentValues values) {
        return null;
    }

    @Override
    public int delete(Uri uri, String selection, String[] selectionArgs) {
        return 0;
    }

    @Override
    public int update(Uri uri, ContentValues values, String selection, String[] selectionArgs) {
        return 0;
    }
}
