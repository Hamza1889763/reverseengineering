package android.content;
public interface SharedPreferences {
  String getString(String key, String defValue);
  boolean getBoolean(String key, boolean defValue);
  float getFloat(String key, float defValue);
  int getInt(String key, int defValue);
  long getLong(String key, long defValue);
  Editor edit();
  interface Editor {
    Editor putString(String key, String value);
    Editor putBoolean(String key, boolean value);
    Editor putFloat(String key, float value);
    Editor putInt(String key, int value);
    Editor putLong(String key, long value);
    Editor remove(String key);
    Editor clear();
    void apply();
    boolean commit();
  }
}
