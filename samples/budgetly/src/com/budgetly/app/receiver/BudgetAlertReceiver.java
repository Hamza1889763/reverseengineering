package com.budgetly.app.receiver;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;
import android.widget.Toast;

import com.budgetly.app.data.CategoryLimits;
import com.budgetly.app.data.SettingsStore;
import com.budgetly.app.data.TransactionRepository;
import com.budgetly.app.logic.BudgetAnalyzer;
import com.budgetly.app.util.Dates;

/** Re-checks the budget whenever a transaction is saved and warns the user if they went over. */
public class BudgetAlertReceiver extends BroadcastReceiver {
    public static final String ACTION_CHECK = "com.budgetly.app.action.BUDGET_CHECK";
    private static final String TAG = "BudgetAlert";

    @Override
    public void onReceive(Context context, Intent intent) {
        if (!ACTION_CHECK.equals(intent.getAction())) return;
        SettingsStore settings = new SettingsStore(context);
        BudgetAnalyzer.Report report = new BudgetAnalyzer(settings.monthlyBudgetCents(), CategoryLimits.load(context))
                .analyse(TransactionRepository.get(context).currentMonth(), Dates.dayOfMonth(), Dates.daysInCurrentMonth());
        Log.i(TAG, "Budget used: " + report.budgetUsedPercent() + "%");
        if (report.overBudget()) {
            Toast.makeText(context, "Over budget: " + report.budgetUsedPercent() + "% used", Toast.LENGTH_LONG).show();
        }
    }
}
