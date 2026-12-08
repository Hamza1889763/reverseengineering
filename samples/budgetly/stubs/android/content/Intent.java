package android.content;
public class Intent {
  public static final String ACTION_SEND = "android.intent.action.SEND";
  public static final String EXTRA_TEXT = "android.intent.extra.TEXT";
  public static final String EXTRA_SUBJECT = "android.intent.extra.SUBJECT";
  public Intent(Context packageContext, Class<?> cls) { throw new RuntimeException("Stub!"); }
  public Intent(String action) { throw new RuntimeException("Stub!"); }
  public Intent putExtra(String name, String value) { throw new RuntimeException("Stub!"); }
  public Intent putExtra(String name, double value) { throw new RuntimeException("Stub!"); }
  public Intent putExtra(String name, long value) { throw new RuntimeException("Stub!"); }
  public Intent putExtra(String name, boolean value) { throw new RuntimeException("Stub!"); }
  public String getStringExtra(String name) { throw new RuntimeException("Stub!"); }
  public double getDoubleExtra(String name, double defaultValue) { throw new RuntimeException("Stub!"); }
  public long getLongExtra(String name, long defaultValue) { throw new RuntimeException("Stub!"); }
  public boolean getBooleanExtra(String name, boolean defaultValue) { throw new RuntimeException("Stub!"); }
  public String getAction() { throw new RuntimeException("Stub!"); }
  public Intent setPackage(String packageName) { throw new RuntimeException("Stub!"); }
  public Intent setType(String type) { throw new RuntimeException("Stub!"); }
  public static Intent createChooser(Intent target, CharSequence title) { throw new RuntimeException("Stub!"); }
}
