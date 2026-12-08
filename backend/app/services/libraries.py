"""Third-party library / framework detection from deterministic evidence (file paths, references, imports).

No AI: every hit names the evidence it rests on. Used for facts, the analysis report, and to keep library
code out of AI reconstruction.
"""
from __future__ import annotations

import re
from collections import defaultdict

# (package/namespace prefix with "/", library name, category)
JAVA_PREFIXES: list[tuple[str, str, str]] = [
    ("androidx/compose/", "Jetpack Compose", "UI framework"),
    ("androidx/", "AndroidX (Jetpack)", "Android support"),
    ("android/support/", "Android Support Library", "Android support"),
    ("com/google/android/material/", "Material Components", "UI"),
    ("com/google/android/gms/ads/", "Google Mobile Ads (AdMob)", "Advertising"),
    ("com/google/android/gms/", "Google Play Services", "Platform services"),
    ("com/google/firebase/", "Firebase", "Backend / analytics"),
    ("com/google/gson/", "Gson", "JSON"),
    ("com/google/protobuf/", "Protocol Buffers", "Serialization"),
    ("com/google/common/", "Guava", "Utilities"),
    ("com/google/zxing/", "ZXing", "Barcode"),
    ("com/google/crypto/tink/", "Tink", "Cryptography"),
    ("com/google/mlkit/", "ML Kit", "Machine learning"),
    ("com/squareup/okhttp/", "OkHttp 2", "Networking"),
    ("okhttp3/", "OkHttp", "Networking"),
    ("okio/", "Okio", "I/O"),
    ("retrofit2/", "Retrofit", "Networking"),
    ("com/squareup/moshi/", "Moshi", "JSON"),
    ("com/squareup/picasso/", "Picasso", "Image loading"),
    ("com/squareup/leakcanary/", "LeakCanary", "Debugging"),
    ("com/bumptech/glide/", "Glide", "Image loading"),
    ("coil/", "Coil", "Image loading"),
    ("com/facebook/react/", "React Native", "Cross-platform framework"),
    ("com/facebook/hermes/", "Hermes JS engine", "Cross-platform framework"),
    ("com/facebook/", "Facebook SDK", "Social / analytics"),
    ("io/flutter/", "Flutter embedding", "Cross-platform framework"),
    ("com/unity3d/", "Unity", "Game engine"),
    ("org/apache/cordova/", "Apache Cordova", "Cross-platform framework"),
    ("com/getcapacitor/", "Capacitor", "Cross-platform framework"),
    ("mono/", "Xamarin / .NET for Android", "Cross-platform framework"),
    ("kotlin/", "Kotlin standard library", "Language runtime"),
    ("kotlinx/coroutines/", "Kotlin Coroutines", "Concurrency"),
    ("kotlinx/serialization/", "kotlinx.serialization", "Serialization"),
    ("kotlinx/", "kotlinx libraries", "Language runtime"),
    ("io/reactivex/", "RxJava", "Reactive"),
    ("rx/", "RxJava 1", "Reactive"),
    ("dagger/", "Dagger / Hilt", "Dependency injection"),
    ("javax/inject/", "javax.inject", "Dependency injection"),
    ("org/koin/", "Koin", "Dependency injection"),
    ("com/jakewharton/", "Jake Wharton libraries (Timber, ThreeTen, ...)", "Utilities"),
    ("timber/", "Timber", "Logging"),
    ("org/greenrobot/", "greenrobot (EventBus / greenDAO)", "Utilities"),
    ("io/realm/", "Realm", "Database"),
    ("net/sqlcipher/", "SQLCipher", "Database"),
    ("org/json/", "org.json", "JSON"),
    ("com/fasterxml/jackson/", "Jackson", "JSON"),
    ("org/apache/commons/", "Apache Commons", "Utilities"),
    ("org/apache/http/", "Apache HttpClient", "Networking"),
    ("org/bouncycastle/", "Bouncy Castle", "Cryptography"),
    ("org/slf4j/", "SLF4J", "Logging"),
    ("io/sentry/", "Sentry", "Crash reporting"),
    ("com/crashlytics/", "Crashlytics", "Crash reporting"),
    ("com/appsflyer/", "AppsFlyer", "Attribution / analytics"),
    ("com/adjust/", "Adjust", "Attribution / analytics"),
    ("com/onesignal/", "OneSignal", "Push notifications"),
    ("com/applovin/", "AppLovin", "Advertising"),
    ("com/ironsource/", "ironSource", "Advertising"),
    ("com/stripe/", "Stripe", "Payments"),
    ("com/airbnb/lottie/", "Lottie", "Animation"),
    ("org/jetbrains/annotations/", "JetBrains annotations", "Annotations"),
    ("org/intellij/", "IntelliJ annotations", "Annotations"),
    ("j$/", "Java 8+ API desugaring", "Language runtime"),
]

NATIVE_SO = {
    "libflutter.so": ("Flutter engine", "Cross-platform framework"),
    "libapp.so": ("Flutter compiled Dart app (AOT)", "Cross-platform framework"),
    "libhermes.so": ("Hermes JS engine", "Cross-platform framework"),
    "libreactnativejni.so": ("React Native", "Cross-platform framework"),
    "libjsc.so": ("JavaScriptCore", "Cross-platform framework"),
    "libunity.so": ("Unity", "Game engine"),
    "libil2cpp.so": ("Unity IL2CPP", "Game engine"),
    "libmonosgen-2.0.so": ("Mono runtime (Xamarin)", "Cross-platform framework"),
    "libsqlcipher.so": ("SQLCipher", "Database"),
    "libcrashlytics.so": ("Crashlytics NDK", "Crash reporting"),
    "libc++_shared.so": ("LLVM libc++", "Language runtime"),
}

DOTNET_PREFIXES = [
    ("System", ".NET base class library", "Framework"), ("Microsoft.", "Microsoft libraries", "Framework"),
    ("Newtonsoft.Json", "Json.NET", "JSON"), ("NLog", "NLog", "Logging"), ("Serilog", "Serilog", "Logging"),
    ("log4net", "log4net", "Logging"), ("Dapper", "Dapper", "Database"), ("EntityFramework", "Entity Framework", "Database"),
    ("AutoMapper", "AutoMapper", "Utilities"), ("Castle.", "Castle Windsor/Core", "Dependency injection"),
    ("Autofac", "Autofac", "Dependency injection"), ("Avalonia", "Avalonia", "UI framework"),
    ("DevExpress", "DevExpress", "UI components"), ("Telerik", "Telerik", "UI components"),
    ("MahApps", "MahApps.Metro", "UI components"), ("RestSharp", "RestSharp", "Networking"),
    ("Polly", "Polly", "Resilience"), ("BouncyCastle", "Bouncy Castle", "Cryptography"),
    ("SQLite", "SQLite", "Database"), ("MySql", "MySQL connector", "Database"), ("Npgsql", "Npgsql", "Database"),
    ("UnityEngine", "Unity", "Game engine"), ("Xamarin", "Xamarin", "Cross-platform framework"),
    ("PresentationFramework", "WPF", "UI framework"), ("PresentationCore", "WPF", "UI framework"),
    ("WindowsBase", "WPF", "UI framework"), ("mscorlib", ".NET Framework core", "Framework"),
    ("netstandard", ".NET Standard", "Framework"),
]

NATIVE_DLLS = [
    (r"^(msvcr|msvcp|vcruntime|ucrtbase|api-ms-win-crt)", "Microsoft Visual C++ runtime", "Language runtime"),
    (r"^(kernel32|ntdll|kernelbase)\.dll$", "Windows kernel API", "OS API"),
    (r"^user32\.dll$", "Windows USER (windows, messages, input)", "OS API"),
    (r"^gdi32\.dll$|^gdiplus\.dll$", "Windows GDI / GDI+", "Graphics"),
    (r"^(advapi32)\.dll$", "Windows Advanced API (registry, services, security)", "OS API"),
    (r"^(ws2_32|wsock32|wininet|winhttp|iphlpapi)\.dll$", "Windows networking", "Networking"),
    (r"^(crypt32|bcrypt|ncrypt)\.dll$", "Windows cryptography", "Cryptography"),
    (r"^(shell32|shlwapi|comdlg32|comctl32)\.dll$", "Windows shell / common controls", "UI"),
    (r"^(ole32|oleaut32|combase)\.dll$", "COM / OLE", "OS API"),
    (r"^(d3d\d+|dxgi|d3dcompiler_\d+|ddraw)\.dll$", "DirectX", "Graphics"),
    (r"^opengl32\.dll$", "OpenGL", "Graphics"),
    (r"^(qt5|qt6)", "Qt", "UI framework"),
    (r"^(libgcc|libstdc\+\+|libwinpthread)", "MinGW GCC runtime", "Language runtime"),
    (r"^mscoree\.dll$", ".NET runtime loader", "Framework"),
    (r"^(python\d+)\.dll$", "Embedded Python", "Language runtime"),
    (r"^(sdl2?)\.dll$", "SDL", "Multimedia"),
    (r"^(libssl|libcrypto|ssleay32|libeay32)", "OpenSSL", "Cryptography"),
    (r"^(libcurl)", "libcurl", "Networking"),
    (r"^(sqlite3)\.dll$", "SQLite", "Database"),
    (r"^(winmm|dsound|xaudio2_\d+)\.dll$", "Windows audio", "Multimedia"),
]


def _java_path(origin: str, path: str) -> str | None:
    """Package path of a decompiled class file, e.g. 'com/foo/Bar.java' -> 'com/foo/Bar.java'."""
    if origin == "jadx" and path.startswith("sources/"):
        return path[len("sources/"):]
    if origin == "apktool" and re.match(r"smali(_classes\d+)?/", path):
        return path.split("/", 1)[1]
    return None


def is_library_path(origin: str, path: str) -> str | None:
    """Library name if this decompiled file belongs to a known third-party package."""
    jp = _java_path(origin, path)
    if jp is None:
        return None
    for prefix, name, _ in JAVA_PREFIXES:
        if jp.startswith(prefix):
            return name
    return None


def detect(app_type: str | None, files: list[tuple[str, str]], facts: dict) -> dict:
    """files: (origin, path) pairs from the index. Returns {"libraries": [...], "app_packages": [...]}."""
    hits: dict[str, dict] = {}

    def add(name: str, category: str, evidence: str, n: int = 1):
        h = hits.setdefault(name, {"name": name, "category": category, "evidence": set(), "count": 0})
        h["count"] += n
        if len(h["evidence"]) < 3:
            h["evidence"].add(evidence)

    app_pkgs: dict[str, int] = defaultdict(int)
    if app_type == "android_apk":
        seen_classes = set()
        for origin, path in files:
            jp = _java_path(origin, path)
            if jp is not None:
                key = jp.rsplit(".", 1)[0]
                if key in seen_classes:  # count each class once (jadx + smali)
                    continue
                seen_classes.add(key)
                for prefix, name, cat in JAVA_PREFIXES:
                    if jp.startswith(prefix):
                        add(name, cat, f"package {prefix.rstrip('/').replace('/', '.')}")
                        break
                else:
                    parts = jp.split("/")
                    app_pkgs[".".join(parts[:3]) if len(parts) > 3 else ".".join(parts[:-1]) or "(default)"] += 1
            elif origin == "apktool" and path.startswith("lib/"):
                so = path.rsplit("/", 1)[-1]
                if so in NATIVE_SO:
                    add(*NATIVE_SO[so], f"native library {path}")
            elif origin == "apktool" and path.startswith("assets/flutter_assets/"):
                add("Flutter embedding", "Cross-platform framework", "assets/flutter_assets/")
            elif origin == "apktool" and path in ("assets/index.android.bundle",):
                add("React Native", "Cross-platform framework", path)
            elif origin == "apktool" and path.startswith("assets/bin/Data/Managed/"):
                add("Unity", "Game engine", "assets/bin/Data/Managed/")
    elif app_type == "dotnet_pe":
        asm = facts.get("assembly") or {}
        refs = list(asm.get("references") or []) + [r.split()[0] for r in asm.get("package_references") or []] \
            + list(asm.get("framework_references") or [])
        for ref in refs:
            for prefix, name, cat in DOTNET_PREFIXES:
                if ref == prefix or ref.startswith(prefix):
                    add(name, cat, f"reference {ref}")
                    break
            else:
                add(ref, "Third-party assembly", f"reference {ref}")
    # PE import table (native and .NET)
    imports = ((facts.get("detection") or {}).get("imports")) or {}
    for dll, funcs in imports.items():
        low = dll.lower()
        for pat, name, cat in NATIVE_DLLS:
            if re.search(pat, low):
                add(name, cat, f"imports {dll}", len(funcs) or 1)
                break
        else:
            add(dll, "Imported DLL", f"imports {dll} ({len(funcs)} functions)", len(funcs) or 1)

    libs = sorted(({**h, "evidence": sorted(h["evidence"])} for h in hits.values()),
                  key=lambda h: (-h["count"], h["name"]))
    manifest_pkg = (facts.get("manifest") or {}).get("package")
    app_packages = sorted(app_pkgs.items(), key=lambda kv: -kv[1])[:20]
    return {
        "libraries": libs,
        "app_packages": [{"package": k, "classes": v, "matches_manifest": bool(manifest_pkg and k.startswith(manifest_pkg[:len(k)]))}
                         for k, v in app_packages],
    }
