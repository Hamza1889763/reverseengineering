package com.budgetly.app.data;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.UUID;

/** One income or expense entry. Amounts are stored in cents to avoid floating point rounding errors. */
public final class Transaction {
    public final String id;
    public final long amountCents;
    public final Category category;
    public final String note;
    public final long timestamp;
    public final boolean income;

    public Transaction(String id, long amountCents, Category category, String note, long timestamp, boolean income) {
        if (amountCents <= 0) throw new IllegalArgumentException("Amount must be positive");
        this.id = id;
        this.amountCents = amountCents;
        this.category = category;
        this.note = note == null ? "" : note.trim();
        this.timestamp = timestamp;
        this.income = income;
    }

    public static Transaction create(long amountCents, Category category, String note, boolean income) {
        return new Transaction(UUID.randomUUID().toString(), amountCents, category, note, System.currentTimeMillis(), income);
    }

    /** Positive for income, negative for expenses. */
    public long signedCents() {
        return income ? amountCents : -amountCents;
    }

    public JSONObject toJson() throws JSONException {
        JSONObject o = new JSONObject();
        o.put("id", id);
        o.put("amount", amountCents);
        o.put("category", category.name());
        o.put("note", note);
        o.put("ts", timestamp);
        o.put("income", income);
        return o;
    }

    public static Transaction fromJson(JSONObject o) throws JSONException {
        return new Transaction(
                o.getString("id"),
                o.getLong("amount"),
                Category.fromName(o.optString("category", "OTHER")),
                o.optString("note", ""),
                o.getLong("ts"),
                o.optBoolean("income", false));
    }
}
