package com.budgetly.app.ui;

import android.app.Activity;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Bundle;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import com.budgetly.app.data.Category;
import com.budgetly.app.data.CategoryLimits;
import com.budgetly.app.data.SettingsStore;
import com.budgetly.app.data.TransactionRepository;
import com.budgetly.app.logic.BudgetAnalyzer;
import com.budgetly.app.net.ExchangeRateClient;
import com.budgetly.app.util.Dates;
import com.budgetly.app.util.Money;

import java.util.Locale;
import java.util.Map;

/** Spending breakdown by category, warnings, projection and a live currency conversion. */
public class InsightsActivity extends Activity {
    private SettingsStore settings;
    private BudgetAnalyzer.Report report;
    private TextView fxResult;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setTitle("Insights");
        settings = new SettingsStore(this);
        String currency = settings.currency();
        LinearLayout column = Ui.screen(this);
        column.addView(Ui.title(this, "Insights"));

        report = new BudgetAnalyzer(settings.monthlyBudgetCents(), CategoryLimits.load(this))
                .analyse(TransactionRepository.get(this).currentMonth(), Dates.dayOfMonth(), Dates.daysInCurrentMonth());

        LinearLayout stats = Ui.card(this);
        stats.addView(Ui.label(this, "Average per day: " + Money.format(report.dailyAverageCents, currency), 15, Ui.TEXT));
        stats.addView(Ui.label(this, "Projected month end: " + Money.format(report.projectedMonthEndCents, currency), 15, Ui.TEXT));
        stats.addView(Ui.label(this, String.format(Locale.US, "Savings rate: %.0f%%", report.savingsRate * 100), 15,
                report.savingsRate >= 0.2 ? Ui.SUCCESS : Ui.TEXT));
        column.addView(stats);

        for (String w : report.warnings) {
            column.addView(Ui.label(this, "⚠ " + w, 14, Ui.DANGER));
        }

        column.addView(Ui.label(this, "Where the money went", 18, Ui.TEXT));
        long max = report.breakdown.isEmpty() ? 0 : report.breakdown.get(0).getValue();
        for (Map.Entry<Category, Long> e : report.breakdown) {
            TextView name = Ui.label(this, e.getKey().label + "  " + Money.format(e.getValue(), currency), 14, Ui.TEXT);
            column.addView(name);
            TextView bar = Ui.label(this, BudgetAnalyzer.bar(e.getValue(), max, 24), 14, Color.parseColor(e.getKey().colorHex));
            bar.setTypeface(Typeface.MONOSPACE);
            column.addView(bar);
        }
        if (report.breakdown.isEmpty()) {
            column.addView(Ui.label(this, "No spending recorded this month.", 14, Ui.MUTED));
        }

        if (!"USD".equals(currency)) {
            fxResult = Ui.label(this, "", 14, Ui.MUTED);
            column.addView(Ui.button(this, "Show spending in US dollars", new View.OnClickListener() {
                @Override public void onClick(View v) { convertToUsd(); }
            }));
            column.addView(fxResult);
        }
    }

    private void convertToUsd() {
        final String currency = settings.currency();
        fxResult.setText("Fetching exchange rate…");
        new ExchangeRateClient(settings).fetchRate(currency, new ExchangeRateClient.Callback() {
            @Override public void onRate(final double rate, final boolean fromCache) {
                runOnUiThread(new Runnable() {
                    @Override public void run() {
                        long usd = Money.convert(report.expenseCents, 1.0 / rate);
                        fxResult.setText("Spent ≈ " + Money.format(usd, "USD")
                                + String.format(Locale.US, "  (1 USD = %.2f %s%s)", rate, currency, fromCache ? ", saved rate" : ""));
                    }
                });
            }
            @Override public void onError(final String message) {
                runOnUiThread(new Runnable() {
                    @Override public void run() { fxResult.setText(message); }
                });
            }
        });
    }
}
