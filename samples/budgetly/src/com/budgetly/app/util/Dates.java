package com.budgetly.app.util;

import java.text.SimpleDateFormat;
import java.util.Calendar;
import java.util.Date;
import java.util.Locale;

public final class Dates {
    private Dates() { }

    public static String shortDate(long millis) {
        return new SimpleDateFormat("d MMM, HH:mm", Locale.getDefault()).format(new Date(millis));
    }

    public static String monthTitle(Calendar c) {
        return new SimpleDateFormat("MMMM yyyy", Locale.getDefault()).format(c.getTime());
    }

    public static int daysInCurrentMonth() {
        return Calendar.getInstance().getActualMaximum(Calendar.DAY_OF_MONTH);
    }

    public static int dayOfMonth() {
        return Calendar.getInstance().get(Calendar.DAY_OF_MONTH);
    }
}
