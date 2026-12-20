"""Overlay local sobre Winlator 11.3, LGPL-2.1. Commit fijado en el workflow."""
from pathlib import Path
import shutil
from xml.etree import ElementTree as ET
root=Path('app/src/main')
j=root/'java/com/winlator'
src=Path(__file__).resolve().parent
def patch(file,old,new):
    t=file.read_text()
    assert old in t, old
    file.write_text(t.replace(old,new))
g=Path('app/build.gradle')
patch(g,"applicationId 'com.winlator'","applicationId 'pe.conectar.local'")
patch(g,"versionCode 34","versionCode 201")
patch(g,'versionName "11.3"','versionName "0.2.1-local"')
patch(g,'minifyEnabled true','minifyEnabled false')
patch(g,'dependencies {',"""dependencies {
    implementation 'me.zhanghai.android.libarchive:library:1.1.6'""")
patch(g,'ndkVersion',"""packagingOptions { jniLibs { pickFirsts += ['**/libc++_shared.so'] } }
    ndkVersion""")
a='{http://schemas.android.com/apk/res/android}'
ET.register_namespace("android",a[1:-1])
p=root/'AndroidManifest.xml'
xml=ET.parse(p)
m=xml.getroot()
app=m.find('application')
app.set(a+'allowBackup','false')
app.set(a+'label','Conectar')
app.set(a+'icon','@drawable/cn_marca')
for perm in m.findall('uses-permission'):
    if perm.get(a+'name').split('.')[-1] in ('WRITE_EXTERNAL_STORAGE','READ_EXTERNAL_STORAGE'):
        m.remove(perm)
main=app.find('activity')
main.set(a+'exported','false')
main.remove(main.find('intent-filter'))
app.find('provider').set(a+'authorities','pe.conectar.local.FileProvider')
app.append(ET.fromstring("""<activity xmlns:android="http://schemas.android.com/apk/res/android" android:name="com.winlator.Biblioteca" android:theme="@style/AppThemeDark" android:exported="true" android:configChanges="keyboard|keyboardHidden|orientation|screenSize|smallestScreenSize|screenLayout">
<intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter>
<intent-filter><action android:name="android.intent.action.VIEW"/><action android:name="android.intent.action.SEND"/><action android:name="android.intent.action.SEND_MULTIPLE"/><category android:name="android.intent.category.DEFAULT"/><category android:name="android.intent.category.BROWSABLE"/><data android:scheme="content"/><data android:mimeType="application/zip"/><data android:mimeType="application/x-zip-compressed"/><data android:mimeType="application/x-rar-compressed"/><data android:mimeType="application/vnd.rar"/><data android:mimeType="application/octet-stream"/></intent-filter>
<intent-filter><action android:name="android.intent.action.SEND"/><action android:name="android.intent.action.SEND_MULTIPLE"/><category android:name="android.intent.category.DEFAULT"/><data android:mimeType="application/*"/></intent-filter>
</activity>"""))
xml.write(p,encoding="utf-8")
(root/'res/drawable/cn_marca.xml').write_text("""<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="96dp" android:height="96dp" android:viewportWidth="96" android:viewportHeight="96"><path android:fillColor="#071B38" android:pathData="M0,0H96V96H0z"/><path android:fillColor="#62EBDB" android:pathData="M76,23L65,34A22,22 0,1 0,65 62L76,73A37,37 0,1 1,76 23"/><path android:fillColor="#478DFF" android:pathData="M45,35L66,48L45,61Z"/></vector>""")
for file in src.glob('*.java'):shutil.copy(file,j/file.name)
for file in j.rglob('*.java'):
    if '/data/data/com.winlator/' in file.read_text():patch(file,'/data/data/com.winlator/','/data/data/pe.conectar.local/')
    if 'com.winlator.FileProvider' in file.read_text():patch(file,'com.winlator.FileProvider','pe.conectar.local.FileProvider')
p=j/'xenvironment/RootFSInstaller.java'
patch(p,'MainActivity activity','AppCompatActivity activity')
patch(p,'dialog.closeOnUiThread();','''dialog.closeOnUiThread();
            if(activity instanceof com.winlator.Biblioteca)
                activity.runOnUiThread(() -> ((com.winlator.Biblioteca)activity).preparado(success));''')
p=j/'MainActivity.java'
patch(p,'setContentView(R.layout.main_activity);','''if(!getIntent().getBooleanExtra("edit_input_controls",false)){
            startActivity(new Intent(this,Biblioteca.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP));finish();return;
        }
        setContentView(R.layout.main_activity);''')
shutil.copy('LICENSE',root/'assets/Winlator-LICENSE.txt')
print('CONECTAR_LOCAL_ARM64')

test=Path('app/src/androidTest/java/com/winlator')
test.mkdir(exist_ok=True,parents=True)
shutil.copy(src.parent/'qa/LocalTest.java',test/'LocalTest.java')
patch(g,"minSdkVersion 26","minSdkVersion 26\n        testInstrumentationRunner 'com.winlator.LocalTest'")
display=j/'XServerDisplayActivity.java'
patch(display,'Menu menu = navigationView.getMenu();','''Menu menu = navigationView.getMenu();
        menu.add(0, 902010, 0, "IA · Diagnóstico F10");
        menu.add(0, 902009, 1, "IA · Texto F9");''')
patch(display,'case R.id.menu_item_keyboard:', '''case 902010:
            case 902009:
                final com.winlator.xserver.XKeycode cnKey = item.getItemId() == 902010 ? com.winlator.xserver.XKeycode.KEY_F10 : com.winlator.xserver.XKeycode.KEY_F9;
                drawerLayout.closeDrawers();
                drawerLayout.postDelayed(() -> {
                    xServer.injectKeyPress(cnKey);
                    drawerLayout.postDelayed(() -> xServer.injectKeyRelease(cnKey), 180);
                }, 290);
                break;
            case R.id.menu_item_keyboard:''')
# Solo el renderizador requiere ARM64. La biblioteca y los respaldos son multi-ABI.
patch(g,"ndk {\n                abiFilters 'arm64-v8a'\n            }","")
patch(g,"minSdkVersion 26","""minSdkVersion 26
        externalNativeBuild {
            cmake { abiFilters 'arm64-v8a' }
        }""")
