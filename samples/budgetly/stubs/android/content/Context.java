package android.content;
import android.content.res.AssetManager; import android.content.res.Resources;
public abstract class Context {
  public static final int MODE_PRIVATE = 0;
  public abstract SharedPreferences getSharedPreferences(String name, int mode);
  public abstract AssetManager getAssets();
  public abstract Resources getResources();
  public abstract void startActivity(Intent intent);
  public abstract void sendBroadcast(Intent intent);
  public abstract String getPackageName();
  public abstract Context getApplicationContext();
}
