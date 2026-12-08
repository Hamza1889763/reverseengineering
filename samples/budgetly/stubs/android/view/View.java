package android.view;
import android.content.Context;
public class View {
  public static final int VISIBLE = 0; public static final int GONE = 8;
  public View(Context context) { throw new RuntimeException("Stub!"); }
  public void setPadding(int left, int top, int right, int bottom) { throw new RuntimeException("Stub!"); }
  public void setOnClickListener(OnClickListener l) { throw new RuntimeException("Stub!"); }
  public void setBackgroundColor(int color) { throw new RuntimeException("Stub!"); }
  public void setVisibility(int visibility) { throw new RuntimeException("Stub!"); }
  public void setEnabled(boolean enabled) { throw new RuntimeException("Stub!"); }
  public void setLayoutParams(ViewGroup.LayoutParams params) { throw new RuntimeException("Stub!"); }
  public void setTag(Object tag) { throw new RuntimeException("Stub!"); }
  public Object getTag() { throw new RuntimeException("Stub!"); }
  public final Context getContext() { throw new RuntimeException("Stub!"); }
  public interface OnClickListener { void onClick(View v); }
}
