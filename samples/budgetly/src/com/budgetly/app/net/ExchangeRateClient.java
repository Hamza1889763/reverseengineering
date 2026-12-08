package com.budgetly.app.net;

import android.util.Log;

import com.budgetly.app.data.SettingsStore;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * Fetches currency exchange rates (base USD) from a free public API.
 * Results are cached for six hours so the app also works offline.
 */
public final class ExchangeRateClient {
    private static final String TAG = "ExchangeRates";
    private static final String ENDPOINT = "https://open.er-api.com/v6/latest/USD";
    private static final long CACHE_MS = 6L * 60 * 60 * 1000;
    private static final int TIMEOUT_MS = 8000;

    public interface Callback {
        void onRate(double rate, boolean fromCache);
        void onError(String message);
    }

    private final SettingsStore settings;

    public ExchangeRateClient(SettingsStore settings) {
        this.settings = settings;
    }

    /** Runs on a background thread; the callback is also called on that thread. */
    public void fetchRate(final String currency, final Callback callback) {
        new Thread(new Runnable() {
            @Override
            public void run() {
                String cached = settings.cachedRates();
                boolean fresh = System.currentTimeMillis() - settings.cachedRatesTime() < CACHE_MS;
                try {
                    if (cached != null && fresh) {
                        callback.onRate(rateFrom(cached, currency), true);
                        return;
                    }
                    String body = download(ENDPOINT);
                    settings.cacheRates(body, System.currentTimeMillis());
                    callback.onRate(rateFrom(body, currency), false);
                } catch (IOException e) {
                    Log.w(TAG, "Network error: " + e.getMessage());
                    if (cached != null) {
                        try {
                            callback.onRate(rateFrom(cached, currency), true);
                            return;
                        } catch (JSONException ignored) { }
                    }
                    callback.onError("No internet connection and no saved rates.");
                } catch (JSONException e) {
                    callback.onError("Unexpected reply from the rate service.");
                }
            }
        }, "fx-fetch").start();
    }

    static double rateFrom(String json, String currency) throws JSONException {
        JSONObject root = new JSONObject(json);
        if (!"success".equals(root.optString("result", ""))) throw new JSONException("result not success");
        return root.getJSONObject("rates").getDouble(currency);
    }

    private static String download(String address) throws IOException {
        HttpURLConnection conn = (HttpURLConnection) new URL(address).openConnection();
        conn.setConnectTimeout(TIMEOUT_MS);
        conn.setReadTimeout(TIMEOUT_MS);
        conn.setRequestProperty("Accept", "application/json");
        conn.setRequestProperty("User-Agent", "Budgetly/2.3");
        try {
            int code = conn.getResponseCode();
            if (code != HttpURLConnection.HTTP_OK) throw new IOException("HTTP " + code);
            StringBuilder sb = new StringBuilder();
            try (BufferedReader r = new BufferedReader(new InputStreamReader(conn.getInputStream(), "UTF-8"))) {
                String line;
                while ((line = r.readLine()) != null) sb.append(line);
            }
            return sb.toString();
        } finally {
            conn.disconnect();
        }
    }
}
