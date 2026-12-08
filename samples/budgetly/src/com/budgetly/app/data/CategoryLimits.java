package com.budgetly.app.data;

import android.content.Context;
import android.util.Log;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.EnumMap;
import java.util.Iterator;
import java.util.Map;

/** Suggested monthly limit per category, read from assets/category_limits.json. */
public final class CategoryLimits {
    private static final String TAG = "CategoryLimits";

    private CategoryLimits() { }

    public static Map<Category, Long> load(Context context) {
        Map<Category, Long> limits = new EnumMap<>(Category.class);
        try (InputStream in = context.getAssets().open("category_limits.json")) {
            JSONObject root = new JSONObject(readAll(in));
            JSONObject obj = root.getJSONObject("limits");
            Iterator<String> keys = obj.keys();
            while (keys.hasNext()) {
                String key = keys.next();
                limits.put(Category.fromName(key), Math.round(obj.getDouble(key) * 100));
            }
            Log.i(TAG, "Loaded " + limits.size() + " limits, schema v" + root.optString("version", "?"));
        } catch (IOException | JSONException e) {
            Log.e(TAG, "Could not read category limits", e);
        }
        return limits;
    }

    static String readAll(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[4096];
        int n;
        while ((n = in.read(buf)) != -1) out.write(buf, 0, n);
        return new String(out.toByteArray(), "UTF-8");
    }
}
