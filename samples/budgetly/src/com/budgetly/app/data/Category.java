package com.budgetly.app.data;

/** Spending and income categories. The colour is used for the bars on the Insights screen. */
public enum Category {
    FOOD("Food & groceries", "#E67E22", false),
    TRANSPORT("Transport", "#2980B9", false),
    RENT("Rent & bills", "#8E44AD", false),
    SHOPPING("Shopping", "#D35400", false),
    HEALTH("Health", "#27AE60", false),
    ENTERTAINMENT("Entertainment", "#C0392B", false),
    SALARY("Salary", "#16A085", true),
    OTHER("Other", "#7F8C8D", false);

    public final String label;
    public final String colorHex;
    public final boolean incomeByDefault;

    Category(String label, String colorHex, boolean incomeByDefault) {
        this.label = label;
        this.colorHex = colorHex;
        this.incomeByDefault = incomeByDefault;
    }

    /** Returns the next category in order, wrapping around. Used by the category picker button. */
    public Category next() {
        Category[] all = values();
        return all[(ordinal() + 1) % all.length];
    }

    public static Category fromName(String name) {
        for (Category c : values()) {
            if (c.name().equalsIgnoreCase(name)) return c;
        }
        return OTHER;
    }
}
