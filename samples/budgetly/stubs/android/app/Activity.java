package android.app;
import android.content.Intent; import android.os.Bundle; import android.view.View;
public class Activity extends android.view.ContextThemeWrapper {
  public static final int RESULT_OK = -1;
  public static final int RESULT_CANCELED = 0;
  public Activity() { throw new RuntimeException("Stub!"); }
  protected void onCreate(Bundle savedInstanceState) { throw new RuntimeException("Stub!"); }
  protected void onResume() { throw new RuntimeException("Stub!"); }
  protected void onActivityResult(int requestCode, int resultCode, Intent data) { throw new RuntimeException("Stub!"); }
  public void setContentView(View view) { throw new RuntimeException("Stub!"); }
  public void setTitle(CharSequence title) { throw new RuntimeException("Stub!"); }
  public void finish() { throw new RuntimeException("Stub!"); }
  public final void setResult(int resultCode, Intent data) { throw new RuntimeException("Stub!"); }
  public final void setResult(int resultCode) { throw new RuntimeException("Stub!"); }
  public void startActivityForResult(Intent intent, int requestCode) { throw new RuntimeException("Stub!"); }
  public Intent getIntent() { throw new RuntimeException("Stub!"); }
  public final void runOnUiThread(Runnable action) { throw new RuntimeException("Stub!"); }
  public void onBackPressed() { throw new RuntimeException("Stub!"); }
}
