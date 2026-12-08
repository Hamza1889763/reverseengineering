package com.budgetly.app.util;

import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.Locale;

/** Parsing and formatting of money amounts held as cents. */
public final class Money {
    private Money() { }

    public static String symbolFor(String currency) {
        switch (currency) {
            case "USD": return "$";
            case "EUR": return "€";
            case "GBP": return "£";
            case "PKR": return "Rs ";
            case "INR": return "₹";
            case "JPY": return "¥";
            default: return currency + " ";
        }
    }

    public static String format(long cents, String currency) {
        boolean negative = cents < 0;
        long abs = Math.abs(cents);
        String body = String.format(Locale.US, "%,d.%02d", abs / 100, abs % 100);
        return (negative ? "-" : "") + symbolFor(currency) + body;
    }

    /**
     * Parses user input such as "12", "12.5" or "1,299.99" into cents.
     * Returns -1 when the text is not a valid positive amount.
     */
    public static long parseToCents(String text) {
        if (text == null) return -1;
        String cleaned = text.trim().replace(",", "");
        if (cleaned.isEmpty()) return -1;
        try {
            BigDecimal value = new BigDecimal(cleaned).setScale(2, RoundingMode.HALF_UP);
            if (value.signum() <= 0 || value.compareTo(new BigDecimal("10000000")) > 0) return -1;
            return value.movePointRight(2).longValueExact();
        } catch (NumberFormatException | ArithmeticException e) {
            return -1;
        }
    }

    public static long convert(long cents, double rate) {
        return Math.round(cents * rate);
    }
}
