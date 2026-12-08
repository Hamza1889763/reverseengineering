package com.budgetly.app.logic;

import com.budgetly.app.data.Transaction;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/** Builds a CSV file (RFC 4180 quoting) that spreadsheet apps can open. */
public final class CsvExporter {
    private CsvExporter() { }

    public static String export(List<Transaction> transactions) {
        SimpleDateFormat iso = new SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US);
        StringBuilder sb = new StringBuilder("date,type,category,amount,note\n");
        for (Transaction t : transactions) {
            sb.append(iso.format(new Date(t.timestamp))).append(',')
              .append(t.income ? "income" : "expense").append(',')
              .append(escape(t.category.label)).append(',')
              .append(String.format(Locale.US, "%.2f", t.amountCents / 100.0)).append(',')
              .append(escape(t.note)).append('\n');
        }
        return sb.toString();
    }

    static String escape(String field) {
        if (field == null) return "";
        // Prevent spreadsheet formula injection from notes starting with = + - @
        String safe = field;
        if (!safe.isEmpty() && "=+-@".indexOf(safe.charAt(0)) >= 0) safe = "'" + safe;
        if (safe.contains(",") || safe.contains("\"") || safe.contains("\n")) {
            return "\"" + safe.replace("\"", "\"\"") + "\"";
        }
        return safe;
    }
}
