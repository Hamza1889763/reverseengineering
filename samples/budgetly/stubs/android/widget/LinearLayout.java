package android.widget;
import android.content.Context;
public class LinearLayout extends android.view.ViewGroup {
  public static final int HORIZONTAL = 0; public static final int VERTICAL = 1;
  public LinearLayout(Context context) { super(null); throw new RuntimeException("Stub!"); }
  public void setOrientation(int orientation) { throw new RuntimeException("Stub!"); }
  public void setGravity(int gravity) { throw new RuntimeException("Stub!"); }
  public static class LayoutParams extends android.view.ViewGroup.MarginLayoutParams {
    public LayoutParams(int width, int height) { super(0, 0); throw new RuntimeException("Stub!"); }
    public LayoutParams(int width, int height, float weight) { super(0, 0); throw new RuntimeException("Stub!"); } }
}
