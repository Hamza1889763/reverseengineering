package com.budgetly.app.ui;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.util.Log;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import com.budgetly.app.data.CategoryLimits;
import com.budgetly.app.data.SettingsStore;
import com.budgetly.app.data.Transaction;
import com.budgetly.app.data.TransactionRepository;
import com.budgetly.app.logic.BudgetAnalyzer;
import com.budgetly.app.logic.CsvExporter;
import com.budgetly.app.receiver.BudgetAlertReceiver;
import com.budgetly.app.util.Dates;
import com.budgetly.app.util.Money;

import java.util.Calendar;
import java.util.List;

/** Home screen: this month's balance, budget progress and the latest transactions. */
public class MainActivity extends Activity {
    private static final String TAG = "Main";
    static final int REQ_ADD = 1;
    static final int REQ_UNLOCK = 2;
    static final int REQ_SETTINGS = 3;
    private static final int RECENT_LIMIT = 15;

    private TransactionRepository repo;
    private SettingsStore settings;
    private LinearLayout column;
    private boolean unlocked;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        repo = TransactionRepository.get(this);
        settings = new SettingsStore(this);
        column = Ui.screen(this);
        if (settings.pinEnabled() && !unlocked) {
            startActivityForResult(new Intent(this, PinActivity.class), REQ_UNLOCK);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        render();
    }

    private void render() {
        column.removeAllViews();
        String currency = settings.currency();
        column.addView(Ui.title(this, "Budgetly"));
        column.addView(Ui.label(this, Dates.monthTitle(Calendar.getInstance()), 15, Ui.MUTED));

        List<Transaction> month = repo.currentMonth();
        BudgetAnalyzer.Report report = new BudgetAnalyzer(settings.monthlyBudgetCents(), CategoryLimits.load(this))
                .analyse(month, Dates.dayOfMonth(), Dates.daysInCurrentMonth());

        LinearLayout summary = Ui.card(this);
        summary.addView(Ui.label(this, "Balance this month", 13, Ui.MUTED));
        TextView balance = Ui.label(this, Money.format(report.balanceCents(), currency), 30,
                report.balanceCents() >= 0 ? Ui.SUCCESS : Ui.DANGER);
        summary.addView(balance);
        summary.addView(Ui.label(this, "In " + Money.format(report.incomeCents, currency)
                + "   ·   Out " + Money.format(report.expenseCents, currency), 14, Ui.TEXT));
        summary.addView(Ui.label(this, BudgetAnalyzer.bar(Math.min(report.expenseCents, report.budgetCents), report.budgetCents, 20)
                + "  " + report.budgetUsedPercent() + "% of " + Money.format(report.budgetCents, currency), 14,
                report.overBudget() ? Ui.DANGER : Ui.PRIMARY));
        column.addView(summary);

        column.addView(Ui.button(this, "+ Add transaction", new View.OnClickListener() {
            @Override public void onClick(View v) {
                startActivityForResult(new Intent(MainActivity.this, AddTransactionActivity.class), REQ_ADD);
            }
        }));
        column.addView(Ui.button(this, "Insights", new View.OnClickListener() {
            @Override public void onClick(View v) { startActivity(new Intent(MainActivity.this, InsightsActivity.class)); }
        }));
        column.addView(Ui.button(this, "Export CSV", new View.OnClickListener() {
            @Override public void onClick(View v) { shareCsv(); }
        }));
        column.addView(Ui.button(this, "Settings", new View.OnClickListener() {
            @Override public void onClick(View v) {
                startActivityForResult(new Intent(MainActivity.this, SettingsActivity.class), REQ_SETTINGS);
            }
        }));

        column.addView(Ui.label(this, "Recent", 18, Ui.TEXT));
        if (month.isEmpty()) {
            column.addView(Ui.label(this, "No transactions yet. Tap “Add transaction” to start.", 14, Ui.MUTED));
        }
        for (int i = 0; i < Math.min(RECENT_LIMIT, month.size()); i++) {
            column.addView(transactionRow(month.get(i), currency));
        }
    }

    private View transactionRow(final Transaction t, String currency) {
        LinearLayout row = Ui.row(this);
        LinearLayout text = new LinearLayout(this);
        text.setOrientation(LinearLayout.VERTICAL);
        text.addView(Ui.label(this, t.note.isEmpty() ? t.category.label : t.note, 15, Ui.TEXT));
        text.addView(Ui.label(this, t.category.label + " · " + Dates.shortDate(t.timestamp), 12, Ui.MUTED));
        row.addView(text, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        row.addView(Ui.label(this, Money.format(t.signedCents(), currency), 15, t.income ? Ui.SUCCESS : Ui.TEXT));
        row.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                // Tap twice within 3 seconds to delete, to avoid accidental removal.
                Object armed = v.getTag();
                if (armed instanceof Long && System.currentTimeMillis() - (Long) armed < 3000) {
                    repo.delete(t.id);
                    Toast.makeText(MainActivity.this, "Deleted", Toast.LENGTH_SHORT).show();
                    render();
                } else {
                    v.setTag(System.currentTimeMillis());
                    Toast.makeText(MainActivity.this, "Tap again to delete", Toast.LENGTH_SHORT).show();
                }
            }
        });
        return row;
    }

    private void shareCsv() {
        List<Transaction> all = repo.all();
        if (all.isEmpty()) {
            Toast.makeText(this, "Nothing to export yet", Toast.LENGTH_SHORT).show();
            return;
        }
        Intent send = new Intent(Intent.ACTION_SEND);
        send.setType("text/csv");
        send.putExtra(Intent.EXTRA_SUBJECT, "Budgetly export");
        send.putExtra(Intent.EXTRA_TEXT, CsvExporter.export(all));
        startActivity(Intent.createChooser(send, "Export transactions"));
        Log.i(TAG, "Exported " + all.size() + " transactions");
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_UNLOCK) {
            if (resultCode == RESULT_OK) unlocked = true; else finish();
        } else if (requestCode == REQ_ADD && resultCode == RESULT_OK) {
            Intent check = new Intent(BudgetAlertReceiver.ACTION_CHECK);
            check.setPackage(getPackageName());
            sendBroadcast(check);
        }
    }
}
