package com.budgetly.app.logic;

import com.budgetly.app.data.Category;
import com.budgetly.app.data.Transaction;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.EnumMap;
import java.util.List;
import java.util.Map;

/** Works out totals, category breakdowns and month-end projections for a list of transactions. */
public final class BudgetAnalyzer {

    public static final class Report {
        public long incomeCents;
        public long expenseCents;
        public long budgetCents;
        public long dailyAverageCents;
        public long projectedMonthEndCents;
        public double savingsRate;
        public final List<Map.Entry<Category, Long>> breakdown = new ArrayList<>();
        public final List<String> warnings = new ArrayList<>();

        public long balanceCents() { return incomeCents - expenseCents; }
        public boolean overBudget() { return budgetCents > 0 && expenseCents > budgetCents; }
        public int budgetUsedPercent() {
            return budgetCents <= 0 ? 0 : (int) Math.min(999, expenseCents * 100 / budgetCents);
        }
    }

    private final long budgetCents;
    private final Map<Category, Long> categoryLimits;

    public BudgetAnalyzer(long budgetCents, Map<Category, Long> categoryLimits) {
        this.budgetCents = budgetCents;
        this.categoryLimits = categoryLimits;
    }

    /**
     * @param dayOfMonth  today's day number (1-based), used for the daily average
     * @param daysInMonth number of days in the current month, used for the projection
     */
    public Report analyse(List<Transaction> transactions, int dayOfMonth, int daysInMonth) {
        Report r = new Report();
        r.budgetCents = budgetCents;
        Map<Category, Long> perCategory = new EnumMap<>(Category.class);

        for (Transaction t : transactions) {
            if (t.income) {
                r.incomeCents += t.amountCents;
            } else {
                r.expenseCents += t.amountCents;
                Long prev = perCategory.get(t.category);
                perCategory.put(t.category, (prev == null ? 0L : prev) + t.amountCents);
            }
        }

        r.breakdown.addAll(perCategory.entrySet());
        Collections.sort(r.breakdown, new Comparator<Map.Entry<Category, Long>>() {
            @Override
            public int compare(Map.Entry<Category, Long> a, Map.Entry<Category, Long> b) {
                return Long.compare(b.getValue(), a.getValue());
            }
        });

        int days = Math.max(1, dayOfMonth);
        r.dailyAverageCents = r.expenseCents / days;
        r.projectedMonthEndCents = r.dailyAverageCents * daysInMonth;
        r.savingsRate = r.incomeCents == 0 ? 0 : (double) r.balanceCents() / r.incomeCents;

        if (r.overBudget()) {
            r.warnings.add("You have spent " + r.budgetUsedPercent() + "% of your monthly budget.");
        } else if (budgetCents > 0 && r.projectedMonthEndCents > budgetCents) {
            r.warnings.add("At this pace you will go over budget before the month ends.");
        }
        for (Map.Entry<Category, Long> e : perCategory.entrySet()) {
            Long limit = categoryLimits.get(e.getKey());
            if (limit != null && limit > 0 && e.getValue() > limit) {
                r.warnings.add(e.getKey().label + " is over its suggested limit.");
            }
        }
        if (r.incomeCents > 0 && r.savingsRate < 0.1) {
            r.warnings.add("You are saving less than 10% of your income this month.");
        }
        return r;
    }

    /** Text bar like "██████░░░░" used to draw the category chart without custom views. */
    public static String bar(long value, long max, int width) {
        if (max <= 0) return "";
        int filled = (int) Math.round((double) value / max * width);
        StringBuilder sb = new StringBuilder(width);
        for (int i = 0; i < width; i++) sb.append(i < filled ? '█' : '░');
        return sb.toString();
    }
}
