package com.budgetly.app.ui;

import android.app.Activity;
import android.os.Bundle;
import android.text.InputType;
import android.view.View;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.Toast;

import com.budgetly.app.data.Category;
import com.budgetly.app.data.Transaction;
import com.budgetly.app.data.TransactionRepository;
import com.budgetly.app.util.Money;

/** Form for adding one income or expense. */
public class AddTransactionActivity extends Activity {
    private static final int MAX_NOTE = 80;

    private Category category = Category.FOOD;
    private EditText amount;
    private EditText note;
    private CheckBox income;
    private Button categoryButton;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setTitle("Add transaction");
        LinearLayout column = Ui.screen(this);
        column.addView(Ui.title(this, "New transaction"));

        amount = Ui.input(this, "Amount, e.g. 12.50", InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
        column.addView(amount);
        note = Ui.input(this, "Note (optional)", InputType.TYPE_CLASS_TEXT);
        column.addView(note);

        categoryButton = Ui.button(this, "", new View.OnClickListener() {
            @Override public void onClick(View v) {
                category = category.next();
                income.setChecked(category.incomeByDefault);
                updateCategoryLabel();
            }
        });
        column.addView(categoryButton);
        updateCategoryLabel();

        income = new CheckBox(this);
        income.setText("This is income");
        column.addView(income);

        column.addView(Ui.button(this, "Save", new View.OnClickListener() {
            @Override public void onClick(View v) { save(); }
        }));
        column.addView(Ui.button(this, "Cancel", new View.OnClickListener() {
            @Override public void onClick(View v) { setResult(RESULT_CANCELED); finish(); }
        }));
    }

    private void updateCategoryLabel() {
        categoryButton.setText("Category: " + category.label + "  (tap to change)");
    }

    private void save() {
        long cents = Money.parseToCents(amount.getText().toString());
        if (cents <= 0) {
            amount.setError("Enter an amount greater than 0");
            return;
        }
        String text = note.getText().toString().trim();
        if (text.length() > MAX_NOTE) {
            note.setError("Keep the note under " + MAX_NOTE + " characters");
            return;
        }
        TransactionRepository.get(this).add(Transaction.create(cents, category, text, income.isChecked()));
        Toast.makeText(this, "Saved", Toast.LENGTH_SHORT).show();
        setResult(RESULT_OK);
        finish();
    }
}
