#!/bin/sh
# Builds Budgetly.apk inside the RE Studio worker image (offline): javac -> D8 (from JADX) -> Apktool -> sign.
set -eu
W=/work; T=/tmp/b; rm -rf $T; mkdir -p $T/stubs $T/classes $T/dex $T/app
find $W/stubs -name '*.java' > $T/stubs.txt
javac --release 8 -nowarn -d $T/stubs @$T/stubs.txt
find $W/src -name '*.java' > $T/src.txt
javac --release 8 -nowarn -g -cp $T/stubs -d $T/classes @$T/src.txt
(cd $T/stubs && jar cf $T/android-stubs.jar .)
java -cp /opt/jadx/lib/jadx-1.5.1-all.jar com.android.tools.r8.D8 --release --min-api 24 \
  --lib $T/android-stubs.jar --lib "$(dirname "$(dirname "$(readlink -f "$(which javac)")")")" \
  --output $T/dex $(find $T/classes -name '*.class')
cp -r $W/app/. $T/app/
apktool b -f -o $T/unsigned.apk $T/app
python3 - "$T/unsigned.apk" "$T/dex/classes.dex" <<'PY'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1], "a", zipfile.ZIP_DEFLATED) as z:
    z.write(sys.argv[2], "classes.dex")
PY
mkdir -p $T/signed
java -Djava.io.tmpdir=$T -jar /opt/apksigner/uber-apk-signer.jar -a $T/unsigned.apk -o $T/signed
cp $T/signed/*.apk $W/Budgetly.apk
ls -l $W/Budgetly.apk
