package com.budgetly.app.ui;

import android.app.Activity;
import android.os.Bundle;
import android.text.InputType;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.Toast;

import com.budgetly.app.data.SettingsStore;
import com.budgetly.app.data.TransactionRepository;
import com.budgetly.app.security.PinHasher;
import com.budgetly.app.util.Money;

import java.util.Arrays;
import java.util.List;

/** Monthly budget, display currency, PIN lock and data reset. */
public class SettingsActivity extends Activity {
    private static final List<String> CURRENCIES = Arrays.asList("USD", "EUR", "GBP", "PKR", "INR", "JPY", "AED", "CAD");

    private SettingsStore settings;
    private long resetArmedAt;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setTitle("Settings");
        settings = new SettingsStore(this);
        LinearLayout column = Ui.screen(this);
        column.addView(Ui.title(this, "Settings"));

        column.addView(Ui.label(this, "Monthly budget", 15, Ui.TEXT));
        final EditText budget = Ui.input(this, "e.g. 1500", InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
        budget.setText(String.valueOf(settings.monthlyBudgetCents() / 100));
        column.addView(budget);

        column.addView(Ui.label(this, "Currency (" + join(CURRENCIES) + ")", 15, Ui.TEXT));
        final EditText currency = Ui.input(this, "USD", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS);
        currency.setText(settings.currency());
        column.addView(currency);

        column.addView(Ui.button(this, "Save", new View.OnClickListener() {
            @Override public void onClick(View v) {
                long cents = Money.parseToCents(budget.getText().toString());
                String code = currency.getText().toString().trim().toUpperCase();
                if (cents <= 0) { budget.setError("Enter a budget greater than 0"); return; }
                if (!CURRENCIES.contains(code)) { currency.setError("Choose one of the listed currencies"); return; }
                settings.setMonthlyBudgetCents(cents);
                settings.setCurrency(code);
                Toast.makeText(SettingsActivity.this, "Settings saved", Toast.LENGTH_SHORT).show();
                setResult(RESULT_OK);
                finish();
            }
        }));

        column.addView(Ui.label(this, "App lock", 18, Ui.TEXT));
        final EditText pin = Ui.input(this, settings.pinEnabled() ? "New PIN (4–8 digits)" : "Choose a PIN (4–8 digits)",
                InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_VARIATION_PASSWORD);
        column.addView(pin);
        column.addView(Ui.button(this, settings.pinEnabled() ? "Change PIN" : "Turn on PIN lock", new View.OnClickListener() {
            @Override public void onClick(View v) {
                String value = pin.getText().toString();
                if (!PinHasher.isValidPin(value)) { pin.setError("Use 4 to 8 digits"); return; }
                String salt = PinHasher.newSalt();
                settings.setPin(PinHasher.hash(value, salt), salt);
                Toast.makeText(SettingsActivity.this, "PIN lock is on", Toast.LENGTH_SHORT).show();
                finish();
            }
        }));
        if (settings.pinEnabled()) {
            column.addView(Ui.button(this, "Turn off PIN lock", new View.OnClickListener() {
                @Override public void onClick(View v) {
                    settings.clearPin();
                    Toast.makeText(SettingsActivity.this, "PIN lock is off", Toast.LENGTH_SHORT).show();
                    finish();
                }
            }));
        }

        column.addView(Ui.label(this, "Danger zone", 18, Ui.DANGER));
        column.addView(Ui.button(this, "Delete all transactions", new View.OnClickListener() {
            @Override public void onClick(View v) {
                long now = System.currentTimeMillis();
                if (now - resetArmedAt > 4000) {
                    resetArmedAt = now;
                    Toast.makeText(SettingsActivity.this, "Tap again to delete everything", Toast.LENGTH_LONG).show();
                    return;
                }
                TransactionRepository.get(SettingsActivity.this).clear();
                Toast.makeText(SettingsActivity.this, "All transactions deleted", Toast.LENGTH_SHORT).show();
                finish();
            }
        }));
    }

    private static String join(List<String> items) {
        StringBuilder sb = new StringBuilder();
        for (String s : items) {
            if (sb.length() > 0) sb.append(", ");
            sb.append(s);
        }
        return sb.toString();
    }
}
