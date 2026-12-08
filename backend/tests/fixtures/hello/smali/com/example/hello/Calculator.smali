.class public Lcom/example/hello/Calculator;
.super Ljava/lang/Object;
.source "Calculator.java"


# direct methods
.method public constructor <init>()V
    .registers 1

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V

    return-void
.end method

.method public static add(II)I
    .registers 3

    add-int v0, p0, p1

    return v0
.end method

.method public static factorial(I)J
    .registers 6

    const-wide/16 v0, 0x1

    const/4 v2, 0x2

    :goto_3
    if-gt v2, p0, :cond_a

    int-to-long v3, v2

    mul-long/2addr v0, v3

    add-int/lit8 v2, v2, 0x1

    goto :goto_3

    :cond_a
    return-wide v0
.end method
