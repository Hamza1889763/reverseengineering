package com.budgetly.app.data;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONException;

import java.util.ArrayList;
import java.util.Calendar;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;

/**
 * Stores all transactions as a JSON array inside SharedPreferences.
 * Kept in memory after the first load; every change is written straight back.
 */
public final class TransactionRepository {
    private static final String TAG = "TxRepository";
    private static final String PREFS = "budgetly_data";
    private static final String KEY_TRANSACTIONS = "transactions_v2";
    private static final int MAX_ENTRIES = 5000;

    private static TransactionRepository instance;

    private final SharedPreferences prefs;
    private final List<Transaction> cache = new ArrayList<>();
    private boolean loaded;

    private TransactionRepository(Context context) {
        prefs = context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    public static synchronized TransactionRepository get(Context context) {
        if (instance == null) instance = new TransactionRepository(context);
        return instance;
    }

    private void ensureLoaded() {
        if (loaded) return;
        loaded = true;
        String raw = prefs.getString(KEY_TRANSACTIONS, "[]");
        try {
            JSONArray arr = new JSONArray(raw);
            for (int i = 0; i < arr.length(); i++) {
                try {
                    cache.add(Transaction.fromJson(arr.getJSONObject(i)));
                } catch (JSONException | IllegalArgumentException bad) {
                    Log.w(TAG, "Skipping corrupt entry " + i + ": " + bad.getMessage());
                }
            }
        } catch (JSONException e) {
            Log.e(TAG, "Stored data is unreadable, starting fresh", e);
        }
        sortNewestFirst();
    }

    private void sortNewestFirst() {
        Collections.sort(cache, new Comparator<Transaction>() {
            @Override
            public int compare(Transaction a, Transaction b) {
                return Long.compare(b.timestamp, a.timestamp);
            }
        });
    }

    private void persist() {
        JSONArray arr = new JSONArray();
        try {
            for (Transaction t : cache) arr.put(t.toJson());
        } catch (JSONException e) {
            Log.e(TAG, "Could not serialise transactions", e);
            return;
        }
        prefs.edit().putString(KEY_TRANSACTIONS, arr.toString()).apply();
    }

    public synchronized void add(Transaction t) {
        ensureLoaded();
        cache.add(0, t);
        if (cache.size() > MAX_ENTRIES) cache.remove(cache.size() - 1);
        sortNewestFirst();
        persist();
        Log.d(TAG, "Added " + t.category + " " + t.amountCents + " (total " + cache.size() + ")");
    }

    public synchronized boolean delete(String id) {
        ensureLoaded();
        for (int i = 0; i < cache.size(); i++) {
            if (cache.get(i).id.equals(id)) {
                cache.remove(i);
                persist();
                return true;
            }
        }
        return false;
    }

    public synchronized List<Transaction> all() {
        ensureLoaded();
        return new ArrayList<>(cache);
    }

    /** Transactions in the given calendar month (month is 0-based, like java.util.Calendar). */
    public synchronized List<Transaction> forMonth(int year, int month) {
        ensureLoaded();
        Calendar c = Calendar.getInstance();
        List<Transaction> out = new ArrayList<>();
        for (Transaction t : cache) {
            c.setTimeInMillis(t.timestamp);
            if (c.get(Calendar.YEAR) == year && c.get(Calendar.MONTH) == month) out.add(t);
        }
        return out;
    }

    public synchronized List<Transaction> currentMonth() {
        Calendar now = Calendar.getInstance();
        return forMonth(now.get(Calendar.YEAR), now.get(Calendar.MONTH));
    }

    public synchronized void clear() {
        cache.clear();
        loaded = true;
        prefs.edit().remove(KEY_TRANSACTIONS).apply();
    }
}
