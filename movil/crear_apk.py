"""Arma el APK público de MR Intelligence para Android: la app de movil/app completa adentro (modelos incluidos), sin internet.
  py -3 movil/crear_apk.py  ->  movil/descargas/MR-Intelligence.apk
Usa android_sdk/ (build-tools 34 + plataforma 34) y el JDK. La firma vive solo en app_datos/ y nunca se publica.
No lleva ninguna dirección, clave ni dato de esta PC (el APK privado que se conecta a la PC es crear_apk.py)."""
import glob, os, re, shutil, sys, zipfile
AQUI = os.path.dirname(os.path.abspath(__file__)); RAIZ = os.path.dirname(AQUI); sys.path.insert(0, RAIZ)
import cv2
from crear_apk import ANDROID_JAR, BT, JDK, ejecutar
PAQ, T, SAL = "com.mrtechnology.movil", os.path.join(RAIZ, "android_app_movil"), os.path.join(AQUI, "descargas", "MR-Intelligence.apk")
VERSION = re.search(r'VERSION = "([\d.]+)"', open(os.path.join(AQUI, "app", "mr.js"), encoding="utf-8").read()).group(1)      # la misma de la app: 1.9.4 -> 10904
NUM = int(os.environ.get("MR_NUM") or sum(int(n) * p for n, p in zip(VERSION.split("."), (10000, 100, 1))))
JAVA = '''package com.mrtechnology.movil;
import android.Manifest; import android.app.Activity; import android.content.*; import android.content.pm.PackageManager; import android.net.Uri; import android.os.*; import android.provider.MediaStore; import android.util.Base64; import android.view.*; import android.webkit.*;
import java.io.*; import java.util.*;

/** La página de la app vive dentro del APK y se abre como https://mr.app/ para que el sistema permita la cámara. No usa internet. */
public class Principal extends Activity {
    WebView web; PermissionRequest pendiente; ValueCallback<Uri[]> archivo; final Map<String, OutputStream> abiertos = new HashMap<>(); final Map<String, Uri> uris = new HashMap<>();

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        web = new WebView(this); web.setBackgroundColor(0xff1b2025); setContentView(web);
        WebSettings s = web.getSettings(); s.setJavaScriptEnabled(true); s.setDomStorageEnabled(true); s.setMediaPlaybackRequiresUserGesture(false); s.setAllowFileAccess(false); s.setAllowContentAccess(true);
        web.addJavascriptInterface(new Puente(this), "MRAndroid"); web.setWebViewClient(new Cliente(this)); web.setWebChromeClient(new Cromo(this));
        web.loadUrl("https://mr.app/index.html"); barras();
    }
    void barras() {
        if (Build.VERSION.SDK_INT >= 30) { getWindow().setDecorFitsSystemWindows(false); WindowInsetsController c = getWindow().getInsetsController(); if (c != null) { c.hide(WindowInsets.Type.systemBars()); c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE); } }
        else getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
    }
    @Override public void onWindowFocusChanged(boolean f) { super.onWindowFocusChanged(f); if (f) barras(); }
    @Override protected void onPause() { super.onPause(); web.onPause(); }
    @Override protected void onResume() { super.onResume(); web.onResume(); }

    static class Cliente extends WebViewClient {
        final Principal a; Cliente(Principal p) { a = p; }
        static String tipo(String r) { return r.endsWith(".html") ? "text/html" : r.endsWith("js") ? "text/javascript" : r.endsWith(".css") ? "text/css" : r.endsWith(".wasm") ? "application/wasm" : r.endsWith(".webp") ? "image/webp" : r.endsWith(".png") ? "image/png" : r.endsWith(".woff2") ? "font/woff2" : r.endsWith("manifest") ? "application/manifest+json" : "application/octet-stream"; }
        @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest q) {
            Uri u = q.getUrl(); Map<String, String> h = new HashMap<>(); h.put("Cross-Origin-Opener-Policy", "same-origin"); h.put("Cross-Origin-Embedder-Policy", "require-corp"); h.put("Cross-Origin-Resource-Policy", "same-origin");
            if ("mr.app".equals(u.getHost())) try { String r = u.getPath().substring(1); return new WebResourceResponse(tipo(r), r.endsWith(".html") ? "utf-8" : null, 200, "OK", h, a.getAssets().open("app/" + r)); } catch (IOException e) { }
            if ("blob".equals(u.getScheme()) || "data".equals(u.getScheme())) return null;
            return new WebResourceResponse("text/plain", "utf-8", 404, "No", h, new ByteArrayInputStream(new byte[0]));      // nada sale a internet
        }
        static long caida = -60000;
        /** Si el teléfono cierra la página por falta de memoria, se abre otra vez en lugar de cerrar la app (mr.js ve la caída y usa el procesador). Si vuelve a pasar enseguida, se cierra para no quedarse dando vueltas. */
        @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
            ViewGroup g = (ViewGroup) v.getParent(); if (g != null) g.removeView(v); v.destroy(); long t = SystemClock.elapsedRealtime(), antes = caida; caida = t; if (t - antes < 20000) a.finish(); else a.recreate(); return true;
        }
        @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest q) { return !"mr.app".equals(q.getUrl().getHost()); }
    }
    static class Cromo extends WebChromeClient {
        final Principal a; Cromo(Principal p) { a = p; }
        @Override public void onPermissionRequest(PermissionRequest r) {
            if (!"mr.app".equals(r.getOrigin().getHost())) { r.deny(); return; }
            String[] v = { PermissionRequest.RESOURCE_VIDEO_CAPTURE };
            if (a.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) r.grant(v); else { a.pendiente = r; a.requestPermissions(new String[] { Manifest.permission.CAMERA }, 1); }
        }
        @Override public boolean onShowFileChooser(WebView w, ValueCallback<Uri[]> cb, FileChooserParams p) {
            if (a.archivo != null) a.archivo.onReceiveValue(null); a.archivo = cb; Intent i = new Intent(Intent.ACTION_GET_CONTENT); i.addCategory(Intent.CATEGORY_OPENABLE); i.setType("video/*");
            try { a.startActivityForResult(i, 2); return true; } catch (ActivityNotFoundException e) { a.archivo = null; return false; }
        }
    }
    /** Lo que la página le pide a Android: guardar en Películas o Descargas lo que graba (llega en pedazos) y recordar si estaba usando la gráfica. */
    static class Puente {
        final Principal a; Puente(Principal p) { a = p; }
        /** ¿La página estaba usando la gráfica cuando se cerró? commit() lo escribe en el disco al momento. */
        @JavascriptInterface public void ponViva(boolean v) { a.getSharedPreferences("mr", 0).edit().putBoolean("viva", v).commit(); }
        @JavascriptInterface public void ponTam(int v) { a.getSharedPreferences("mr", 0).edit().putInt("tam", v).commit(); }
        @JavascriptInterface public int quedoTam() { return a.getSharedPreferences("mr", 0).getInt("tam", 0); }
        @JavascriptInterface public boolean quedoViva() { return a.getSharedPreferences("mr", 0).getBoolean("viva", false); }
        @JavascriptInterface public boolean empezar(String n, String t) {
            try { boolean v = t.startsWith("video/"); ContentValues c = new ContentValues(); c.put(MediaStore.MediaColumns.DISPLAY_NAME, n); c.put(MediaStore.MediaColumns.MIME_TYPE, t); c.put(MediaStore.MediaColumns.RELATIVE_PATH, (v ? Environment.DIRECTORY_MOVIES : Environment.DIRECTORY_DOWNLOADS) + "/MR Intelligence");
                Uri u = a.getContentResolver().insert(v ? MediaStore.Video.Media.EXTERNAL_CONTENT_URI : MediaStore.Downloads.EXTERNAL_CONTENT_URI, c); a.uris.put(n, u); a.abiertos.put(n, a.getContentResolver().openOutputStream(u)); return true; } catch (Exception e) { return false; }
        }
        @JavascriptInterface public boolean parte(String n, String b64) { try { a.abiertos.get(n).write(Base64.decode(b64, Base64.DEFAULT)); return true; } catch (Exception e) { return false; } }
        @JavascriptInterface public boolean terminar(String n) { try { a.abiertos.remove(n).close(); a.uris.remove(n); return true; } catch (Exception e) { return false; } }
        /** No se pudo guardar completo: quita el pedazo para no dejar un video roto ni ocupar espacio. */
        @JavascriptInterface public void tirar(String n) { try { a.abiertos.remove(n).close(); } catch (Exception e) { } try { a.getContentResolver().delete(a.uris.remove(n), null, null); } catch (Exception e) { } }
    }
    @Override protected void onActivityResult(int c, int r, Intent d) { super.onActivityResult(c, r, d); if (c == 2 && archivo != null) { archivo.onReceiveValue(r == RESULT_OK && d != null && d.getData() != null ? new Uri[] { d.getData() } : null); archivo = null; } }
    @Override public void onRequestPermissionsResult(int c, String[] p, int[] g) { if (pendiente != null) { if (g.length > 0 && g[0] == PackageManager.PERMISSION_GRANTED) pendiente.grant(new String[] { PermissionRequest.RESOURCE_VIDEO_CAPTURE }); else pendiente.deny(); pendiente = null; } }
}
'''


def main():
    shutil.rmtree(T, ignore_errors=True); src = os.path.join(T, "src", *PAQ.split(".")); os.makedirs(src); os.makedirs(T + "/res/values"); os.makedirs(T + "/dex"); os.makedirs(T + "/clases"); os.makedirs(T + "/gen")
    b = cv2.imread(os.path.join(AQUI, "app", "img", "icono-512.png"))
    for d, n in (("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)): os.makedirs(f"{T}/res/mipmap-{d}"); cv2.imwrite(f"{T}/res/mipmap-{d}/ic_launcher.png", cv2.resize(b, (n, n), interpolation=cv2.INTER_AREA))
    open(T + "/res/values/styles.xml", "w").write('<resources><style name="Tema" parent="android:Theme.Material.NoActionBar"><item name="android:windowBackground">#1b2025</item><item name="android:statusBarColor">#1b2025</item><item name="android:navigationBarColor">#1b2025</item></style></resources>')
    open(T + "/AndroidManifest.xml", "w", encoding="utf-8").write(f'''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="{PAQ}" android:versionCode="{NUM}" android:versionName="{VERSION}">
  <uses-sdk android:minSdkVersion="29" android:targetSdkVersion="34"/><uses-permission android:name="android.permission.CAMERA"/><uses-permission android:name="android.permission.VIBRATE"/><uses-feature android:name="android.hardware.camera" android:required="false"/>
  <application android:label="MR Intelligence" android:icon="@mipmap/ic_launcher" android:theme="@style/Tema" android:allowBackup="false" android:hardwareAccelerated="true" android:largeHeap="true">
    <activity android:name=".Principal" android:exported="true" android:configChanges="orientation|screenSize|keyboardHidden|screenLayout|smallestScreenSize|uiMode"><intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter></activity>
  </application></manifest>''')
    open(src + "/Principal.java", "w", encoding="utf-8").write(JAVA); x = lambda n: os.path.join(BT, n)
    ejecutar([x("aapt2.exe"), "compile", "--dir", T + "/res", "-o", T + "/res.zip"]); ejecutar([x("aapt2.exe"), "link", "-o", T + "/base.apk", "-I", ANDROID_JAR, "--manifest", T + "/AndroidManifest.xml", "--java", T + "/gen", T + "/res.zip", "--auto-add-overlay"])
    ejecutar([os.path.join(JDK, "javac"), "-source", "8", "-target", "8", "-encoding", "UTF-8", "-nowarn", "-classpath", ANDROID_JAR, "-d", T + "/clases"] + glob.glob(T + "/**/*.java", recursive=True))
    ejecutar(f'"{x("d8.bat")}" --release --lib "{ANDROID_JAR}" --min-api 29 --output "{T}/dex" ' + " ".join(f'"{c}"' for c in glob.glob(T + "/clases/**/*.class", recursive=True)))
    with zipfile.ZipFile(T + "/base.apk", "a", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(T + "/dex/classes.dex", "classes.dex")
        for f in glob.glob(os.path.join(AQUI, "app", "**", "*"), recursive=True):
            r = os.path.relpath(f, AQUI).replace("\\", "/")
            if os.path.isfile(f) and not r.endswith("sw.js"): z.write(f, "assets/" + r)
    ejecutar([x("zipalign.exe"), "-f", "-p", "4", T + "/base.apk", T + "/al.apk"]); D = os.path.join(RAIZ, "app_datos"); pw = open(os.path.join(D, "mr_firma_clave.txt")).read().strip(); os.makedirs(os.path.dirname(SAL), exist_ok=True)
    os.environ["MR_PW"] = pw; ejecutar(f'"{x("apksigner.bat")}" sign --ks "{D}/mr_firma.keystore" --ks-pass env:MR_PW --key-pass env:MR_PW --out "{SAL}" "{T}/al.apk"'); ejecutar(f'"{x("apksigner.bat")}" verify --min-sdk-version 29 "{SAL}"')
    if os.path.exists(SAL + ".idsig"): os.remove(SAL + ".idsig")
    shutil.rmtree(T); print(f"APK listo: {SAL} ({os.path.getsize(SAL) / 2**20:.0f} MB)")


if __name__ == "__main__": main()
