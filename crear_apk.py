"""Crea el APK de Android "MR Intelligence" (sin Android Studio): una app nativa con un WebView a pantalla
completa que abre la app de la PC, con permiso de cámara, pantalla siempre encendida y conexión HTTPS que SOLO acepta
el certificado de esta PC (huella SHA-256 fijada dentro del APK).

  py -3 crear_apk.py      -> app_datos/MR-Intelligence.apk   (vuelve a correrlo si cambia la IP o el certificado)
Herramientas en android_sdk/ (build-tools 34 + plataforma 34) y el JDK instalado.
"""
import glob
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile

AQUI = os.path.dirname(os.path.abspath(__file__))
SDK = os.path.join(AQUI, "android_sdk")
BT = glob.glob(os.path.join(SDK, "bt", "*"))[0]
ANDROID_JAR = glob.glob(os.path.join(SDK, "pl", "*", "android.jar"))[0]
TRABAJO = os.path.join(AQUI, "android_app")
SALIDA = os.path.join(AQUI, "app_datos", "MR-Intelligence.apk")
PAQUETE = "com.mrtechnology.intelligence"
JDK = os.path.dirname(shutil.which("javac") or shutil.which("java"))


def ejecutar(args):
    r = subprocess.run(args, capture_output=True, text=True, shell=isinstance(args, str))
    if r.returncode != 0:
        print(r.stdout[-3000:], r.stderr[-3000:])
        raise SystemExit(f"Falló: {args if isinstance(args, str) else args[0]}")
    return r


def main():
    sys.path.insert(0, AQUI)
    import app_celular as A
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    ip = A.ip_local()
    crt, _ = A.certificado(ip)
    huella = x509.load_pem_x509_certificate(open(crt, "rb").read()).fingerprint(hashes.SHA256()).hex()
    url = f"https://{ip}:{A.PUERTO}/?k={A.CLAVE}&app=1"
    import time as _t
    VERSION = int(_t.time() // 60) % 2000000000       # cada APK nuevo es una versión mayor: se instala encima

    shutil.rmtree(TRABAJO, ignore_errors=True)
    src = os.path.join(TRABAJO, "src", *PAQUETE.split("."))
    os.makedirs(src)
    for d in ("mipmap-mdpi", "mipmap-hdpi", "mipmap-xhdpi", "mipmap-xxhdpi", "mipmap-xxxhdpi"):
        os.makedirs(os.path.join(TRABAJO, "res", d))
    os.makedirs(os.path.join(TRABAJO, "res", "values"))

    # ícono (el mismo de MR Intelligence)
    import cv2
    base = cv2.imdecode(__import__("numpy").frombuffer(A._icono(512), "uint8"), cv2.IMREAD_COLOR)
    for d, n in (("mipmap-mdpi", 48), ("mipmap-hdpi", 72), ("mipmap-xhdpi", 96), ("mipmap-xxhdpi", 144), ("mipmap-xxxhdpi", 192)):
        cv2.imwrite(os.path.join(TRABAJO, "res", d, "ic_launcher.png"), cv2.resize(base, (n, n), interpolation=cv2.INTER_AREA))
    open(os.path.join(TRABAJO, "res", "values", "styles.xml"), "w").write(
        '<resources><style name="Tema" parent="android:Theme.Material.NoActionBar">'
        '<item name="android:windowBackground">#06090b</item><item name="android:statusBarColor">#06090b</item>'
        '<item name="android:navigationBarColor">#06090b</item></style></resources>')
    open(os.path.join(TRABAJO, "AndroidManifest.xml"), "w").write(f'''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="{PAQUETE}" android:versionCode="{VERSION}" android:versionName="1.{VERSION}">
  <uses-sdk android:minSdkVersion="29" android:targetSdkVersion="34"/>
  <uses-permission android:name="android.permission.INTERNET"/>
  <uses-permission android:name="android.permission.CAMERA"/>
  <uses-feature android:name="android.hardware.camera" android:required="false"/>
  <application android:label="MR Intelligence" android:icon="@mipmap/ic_launcher" android:theme="@style/Tema"
      android:usesCleartextTraffic="false" android:hardwareAccelerated="true">
    <activity android:name=".MainActivity" android:exported="true" android:screenOrientation="fullSensor"
        android:configChanges="orientation|screenSize|keyboardHidden|screenLayout|smallestScreenSize">
      <intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter>
    </activity>
  </application>
</manifest>''')
    open(os.path.join(src, "MainActivity.java"), "w", encoding="utf-8").write(f'''package {PAQUETE};

import android.Manifest;
import android.app.Activity;
import android.content.pm.PackageManager;
import android.net.http.SslError;
import android.os.Bundle;
import android.os.Build;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.webkit.*;
import java.security.MessageDigest;

public class MainActivity extends Activity {{
    static final String URL = "{url}";
    static final String HUELLA = "{huella}";   // solo se confía en el certificado de la PC de MR Technology
    WebView web;
    FrameLayout raiz;
    View vistaCompleta;
    WebChromeClient.CustomViewCallback alSalir;
    PermissionRequest pendiente;

    @Override protected void onCreate(Bundle b) {{
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        raiz = new FrameLayout(this);
        web = new WebView(this);
        raiz.addView(web, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(raiz);
        sinBarras();
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        web.setWebViewClient(new WebViewClient() {{
            @Override public void onReceivedSslError(WebView v, SslinterfaceHandler h, SslError e) {{ }}
        }});
        web.setWebViewClient(new Cliente(this));
        web.setWebChromeClient(new Cromo(this));
        if (b == null) web.loadUrl(URL); else web.restoreState(b);
    }}

    void sinBarras() {{    // pantalla completa de verdad: sin barra de estado ni de navegación (deslizar para verlas)
        if (Build.VERSION.SDK_INT >= 30) {{
            getWindow().setDecorFitsSystemWindows(false);
            WindowInsetsController c = getWindow().getInsetsController();
            if (c != null) {{
                c.hide(WindowInsets.Type.statusBars() | WindowInsets.Type.navigationBars());
                c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            }}
        }} else {{
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        }}
    }}
    @Override public void onWindowFocusChanged(boolean f) {{ super.onWindowFocusChanged(f); if (f) sinBarras(); }}

    static class Cromo extends WebChromeClient {{
        final MainActivity a;
        Cromo(MainActivity actividad) {{ a = actividad; }}
        @Override public void onShowCustomView(View v, CustomViewCallback cb) {{    // botón "Pantalla completa" de la página
            if (a.vistaCompleta != null) {{ cb.onCustomViewHidden(); return; }}
            a.vistaCompleta = v; a.alSalir = cb;
            a.raiz.addView(v, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
            a.sinBarras();
        }}
        @Override public void onHideCustomView() {{
            if (a.vistaCompleta == null) return;
            a.raiz.removeView(a.vistaCompleta); a.vistaCompleta = null;
            if (a.alSalir != null) a.alSalir.onCustomViewHidden();
            a.alSalir = null; a.sinBarras();
        }}
        @Override public void onPermissionRequest(PermissionRequest r) {{
            if (a.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {{
                r.grant(r.getResources());
            }} else {{
                a.pendiente = r;
                String[] permisos = {{ Manifest.permission.CAMERA }};
                a.requestPermissions(permisos, 1);
            }}
        }}
    }}

    static class Cliente extends WebViewClient {{
        final MainActivity a;
        Cliente(MainActivity actividad) {{ a = actividad; }}
        @Override public void onReceivedSslError(WebView v, SslErrorHandler h, SslError e) {{
            try {{
                byte[] der = e.getCertificate().getX509Certificate().getEncoded();
                MessageDigest md = MessageDigest.getInstance("SHA-256");
                StringBuilder sb = new StringBuilder();
                for (byte x : md.digest(der)) sb.append(String.format("%02x", x));
                if (sb.toString().equals(HUELLA)) {{ h.proceed(); return; }}
            }} catch (Exception ex) {{ }}
            h.cancel();
            a.mostrarError("El certificado no es el de tu PC de MR Technology.");
        }}
        @Override public void onReceivedError(WebView v, WebResourceRequest req, WebResourceError err) {{
            if (req.isForMainFrame()) a.mostrarError("No encuentro la PC. Revisa que esté prendida, con la app abierta, y que estés en el mismo Wi-Fi.");
        }}
    }}

    void mostrarError(String msg) {{
        web.loadDataWithBaseURL(null, "<html><meta name=viewport content='width=device-width,initial-scale=1'><body style='margin:0;background:#06090b;color:#e8f1f3;font:16px sans-serif;display:flex;align-items:center;justify-content:center;height:100vh;text-align:center'><div><div style='font-size:44px'>&#128225;</div><b>MR Intelligence</b><p style='color:#7f9099;padding:0 30px'>" + msg + "</p><button onclick=\\"location.href='" + URL + "'\\" style='background:#3cff50;border:0;border-radius:12px;padding:12px 22px;font-weight:700'>Reintentar</button></div></body></html>", "text/html", "utf-8", null);
    }}

    @Override public void onRequestPermissionsResult(int c, String[] p, int[] g) {{
        if (pendiente != null) {{
            if (g.length > 0 && g[0] == PackageManager.PERMISSION_GRANTED) pendiente.grant(pendiente.getResources()); else pendiente.deny();
            pendiente = null;
        }}
    }}
    @Override protected void onSaveInstanceState(Bundle b) {{ super.onSaveInstanceState(b); web.saveState(b); }}
    @Override public void onBackPressed() {{
        if (vistaCompleta != null) {{ new Cromo(this).onHideCustomView(); return; }}
        if (web.canGoBack()) web.goBack(); else super.onBackPressed();
    }}
}}
''')
    # quitar el bloque de prueba que no compila (dejé solo el Cliente)
    j = os.path.join(src, "MainActivity.java")
    t = open(j, encoding="utf-8").read()
    t = t.replace('''        web.setWebViewClient(new WebViewClient() {
            @Override public void onReceivedSslError(WebView v, SslinterfaceHandler h, SslError e) { }
        });
''', "")
    open(j, "w", encoding="utf-8").write(t)

    aapt2, d8, zipalign, apksigner = (os.path.join(BT, x) for x in ("aapt2.exe", "d8.bat", "zipalign.exe", "apksigner.bat"))
    flat = os.path.join(TRABAJO, "flat.zip")
    ejecutar([aapt2, "compile", "--dir", os.path.join(TRABAJO, "res"), "-o", flat])
    gen, base_apk = os.path.join(TRABAJO, "gen"), os.path.join(TRABAJO, "base.apk")
    os.makedirs(gen)
    ejecutar([aapt2, "link", "-o", base_apk, "-I", ANDROID_JAR, "--manifest", os.path.join(TRABAJO, "AndroidManifest.xml"),
              "--java", gen, flat, "--auto-add-overlay"])
    clases = os.path.join(TRABAJO, "classes")
    os.makedirs(clases)
    fuentes = glob.glob(os.path.join(TRABAJO, "src", "**", "*.java"), recursive=True) + \
        glob.glob(os.path.join(gen, "**", "*.java"), recursive=True)
    ejecutar([os.path.join(JDK, "javac"), "-source", "8", "-target", "8", "-g", "-encoding", "UTF-8", "-nowarn",
              "-classpath", ANDROID_JAR, "-d", clases] + fuentes)
    dex = os.path.join(TRABAJO, "dex")
    os.makedirs(dex)
    ejecutar(f'"{d8}" --lib "{ANDROID_JAR}" --min-api 29 --output "{dex}" ' +
             " ".join(f'"{c}"' for c in glob.glob(os.path.join(clases, "**", "*.class"), recursive=True)))
    sin_firma = os.path.join(TRABAJO, "sin_firma.apk")
    shutil.copy(base_apk, sin_firma)
    with zipfile.ZipFile(sin_firma, "a", zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(dex, "classes.dex"), "classes.dex")
    alineado = os.path.join(TRABAJO, "alineado.apk")
    ejecutar([zipalign, "-f", "-p", "4", sin_firma, alineado])
    llave = os.path.join(AQUI, "app_datos", "mr_firma.keystore")    # firma propia (guárdala: las actualizaciones la necesitan)
    arch_clave = os.path.join(AQUI, "app_datos", "mr_firma_clave.txt")   # contraseña de la firma: solo en esta PC
    if not os.path.exists(arch_clave):
        import secrets
        open(arch_clave, "w").write(secrets.token_urlsafe(18))
    pw = open(arch_clave).read().strip()
    if not os.path.exists(llave):
        ejecutar([os.path.join(JDK, "keytool"), "-genkeypair", "-keystore", llave, "-alias", "mr", "-keyalg", "RSA",
                  "-keysize", "2048", "-validity", "10000", "-storepass", pw, "-keypass", pw,
                  "-dname", "CN=MR Technology, O=MR Technology, C=MX"])
    os.makedirs(os.path.dirname(SALIDA), exist_ok=True)
    ejecutar(f'"{apksigner}" sign --ks "{llave}" --ks-pass pass:{pw} --key-pass pass:{pw} '
             f'--out "{SALIDA}" "{alineado}"')
    ejecutar(f'"{apksigner}" verify "{SALIDA}"')
    print(f"APK listo: {SALIDA}  ({os.path.getsize(SALIDA) / 1024:.0f} KB)  ->  abre {url.split('?')[0]}")


if __name__ == "__main__":
    main()
