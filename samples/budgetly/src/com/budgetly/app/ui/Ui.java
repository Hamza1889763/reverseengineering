package com.budgetly.app.ui;

import android.content.Context;
import android.graphics.Color;
import android.graphics.Typeface;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** Small view factory so every screen shares the same spacing, colours and text sizes. */
final class Ui {
    static final int PRIMARY = Color.parseColor("#2F6FED");
    static final int TEXT = Color.parseColor("#1F2937");
    static final int MUTED = Color.parseColor("#6B7280");
    static final int DANGER = Color.parseColor("#DC2626");
    static final int SUCCESS = Color.parseColor("#059669");
    static final int SURFACE = Color.parseColor("#F3F4F6");

    private Ui() { }

    static int dp(Context c, int value) {
        return Math.round(value * c.getResources().getDisplayMetrics().density);
    }

    /** A vertical column inside a ScrollView; returns the column so callers can add children. */
    static LinearLayout screen(android.app.Activity activity) {
        ScrollView scroll = new ScrollView(activity);
        scroll.setBackgroundColor(Color.WHITE);
        LinearLayout column = new LinearLayout(activity);
        column.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(activity, 20);
        column.setPadding(pad, pad, pad, pad);
        scroll.addView(column);
        activity.setContentView(scroll);
        return column;
    }

    static TextView title(Context c, String text) {
        TextView t = label(c, text, 24, TEXT);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        return t;
    }

    static TextView label(Context c, String text, float sizeSp, int color) {
        TextView t = new TextView(c);
        t.setText(text);
        t.setTextSize(sizeSp);
        t.setTextColor(color);
        t.setPadding(0, dp(c, 4), 0, dp(c, 4));
        return t;
    }

    static Button button(Context c, String text, View.OnClickListener onClick) {
        Button b = new Button(c);
        b.setText(text);
        b.setOnClickListener(onClick);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.setMargins(0, dp(c, 6), 0, 0);
        b.setLayoutParams(lp);
        return b;
    }

    static EditText input(Context c, String hint, int inputType) {
        EditText e = new EditText(c);
        e.setHint(hint);
        e.setInputType(inputType);
        e.setSingleLine(true);
        return e;
    }

    static LinearLayout card(Context c) {
        LinearLayout card = new LinearLayout(c);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackgroundColor(SURFACE);
        int pad = dp(c, 14);
        card.setPadding(pad, pad, pad, pad);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.setMargins(0, dp(c, 10), 0, dp(c, 4));
        card.setLayoutParams(lp);
        return card;
    }

    static LinearLayout row(Context c) {
        LinearLayout row = new LinearLayout(c);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, dp(c, 8), 0, dp(c, 8));
        return row;
    }
}
