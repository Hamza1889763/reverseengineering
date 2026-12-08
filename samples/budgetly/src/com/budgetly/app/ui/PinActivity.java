package com.budgetly.app.ui;

import android.app.Activity;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

import com.budgetly.app.data.SettingsStore;
import com.budgetly.app.security.PinHasher;

/** Lock screen. After 5 wrong PINs the app locks for 30 seconds, doubling with each further failure. */
public class PinActivity extends Activity {
    private static final int FREE_ATTEMPTS = 5;
    private static final long BASE_LOCK_MS = 30_000L;

    private SettingsStore settings;
    private TextView status;
    private EditText pin;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        settings = new SettingsStore(this);
        LinearLayout column = Ui.screen(this);
        column.setGravity(Gravity.CENTER);
        column.addView(Ui.title(this, "Enter your PIN"));
        pin = Ui.input(this, "PIN", InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_VARIATION_PASSWORD);
        column.addView(pin);
        status = Ui.label(this, "", 14, Ui.DANGER);
        column.addView(status);
        column.addView(Ui.button(this, "Unlock", new View.OnClickListener() {
            @Override public void onClick(View v) { attempt(); }
        }));
    }

    private void attempt() {
        long now = System.currentTimeMillis();
        long lockedUntil = settings.lockedUntil();
        if (now < lockedUntil) {
            status.setText("Too many attempts. Try again in " + ((lockedUntil - now) / 1000 + 1) + " s.");
            return;
        }
        String entered = pin.getText().toString();
        if (PinHasher.verify(entered, settings.pinSalt(), settings.pinHash())) {
            settings.setPinFailures(0);
            setResult(RESULT_OK);
            finish();
            return;
        }
        int failures = settings.pinFailures() + 1;
        settings.setPinFailures(failures);
        pin.setText("");
        if (failures >= FREE_ATTEMPTS) {
            long lockMs = BASE_LOCK_MS << Math.min(6, failures - FREE_ATTEMPTS);
            settings.setLockedUntil(now + lockMs);
            status.setText("Wrong PIN. Locked for " + lockMs / 1000 + " seconds.");
        } else {
            status.setText("Wrong PIN. " + (FREE_ATTEMPTS - failures) + " attempts left.");
        }
    }

    @Override
    public void onBackPressed() {
        setResult(RESULT_CANCELED);
        finish();
    }
}
