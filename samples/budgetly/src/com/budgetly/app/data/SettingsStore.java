package com.budgetly.app.data;

import android.content.Context;
import android.content.SharedPreferences;

/** User preferences: monthly budget, display currency and the optional PIN lock. */
public final class SettingsStore {
    private static final String PREFS = "budgetly_settings";

    private final SharedPreferences prefs;

    public SettingsStore(Context context) {
        prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    public long monthlyBudgetCents() { return prefs.getLong("budget_cents", 150000L); }
    public void setMonthlyBudgetCents(long cents) { prefs.edit().putLong("budget_cents", cents).apply(); }

    public String currency() { return prefs.getString("currency", "USD"); }
    public void setCurrency(String code) { prefs.edit().putString("currency", code.toUpperCase()).apply(); }

    public boolean pinEnabled() { return prefs.getString("pin_hash", null) != null; }
    public String pinHash() { return prefs.getString("pin_hash", null); }
    public String pinSalt() { return prefs.getString("pin_salt", null); }

    public void setPin(String hash, String salt) {
        prefs.edit().putString("pin_hash", hash).putString("pin_salt", salt).putInt("pin_failures", 0).apply();
    }

    public void clearPin() {
        prefs.edit().remove("pin_hash").remove("pin_salt").remove("pin_failures").remove("lock_until").apply();
    }

    public int pinFailures() { return prefs.getInt("pin_failures", 0); }
    public void setPinFailures(int n) { prefs.edit().putInt("pin_failures", n).apply(); }

    public long lockedUntil() { return prefs.getLong("lock_until", 0L); }
    public void setLockedUntil(long millis) { prefs.edit().putLong("lock_until", millis).apply(); }

    public String cachedRates() { return prefs.getString("fx_rates", null); }
    public long cachedRatesTime() { return prefs.getLong("fx_time", 0L); }
    public void cacheRates(String json, long time) { prefs.edit().putString("fx_rates", json).putLong("fx_time", time).apply(); }
}
