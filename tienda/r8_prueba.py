"""r8_prueba.py App...: instala el APK de release (con R8), lo abre dos veces, espera a que arranquen los anuncios y mira si se cierra. Capturas en una hoja."""
import sys, time, subprocess, re, io
from PIL import Image
A='/Users/baltajmn/Library/Android/sdk/platform-tools/adb'; S=__import__('os').environ.get('EMU','emulator-5580')
import tempfile; F=tempfile.gettempdir()+'/'
def adb(*a, b=False): r=subprocess.run([A,'-s',S,*a],capture_output=True); return r.stdout if b else (r.stdout+r.stderr).decode(errors='ignore')
def sh(c): return adb('shell',c)
def foto(): return Image.open(io.BytesIO(adb('exec-out','screencap','-p',b=True))).convert('RGB').resize((270,600))
def caidas(p): return [l for l in sh('logcat -b crash -d').splitlines() if 'FATAL' in l or p in l or 'Caused by' in l or 'AndroidRuntime' in l and 'Exception' in l][:8]
def textos():
    sh('uiautomator dump /sdcard/u.xml >/dev/null 2>&1'); x=sh('cat /sdcard/u.xml'); return re.findall(r'text="([^"]+)"[^>]*?bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"',x)+re.findall(r'content-desc="([^"]+)"[^>]*?bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"',x)
def toca(pat):
    for t,a,b,c,d in textos():
        if re.search(pat,t,re.I): sh(f'input tap {(int(a)+int(c))//2} {(int(b)+int(d))//2}'); time.sleep(3); return t
hojas=[]
for n in sys.argv[1:]:
    p='com.baltajmn.'+n.lower(); apk=f'/Users/baltajmn/AndroidStudioProjects/{n}Android/app/build/outputs/apk/release/app-release.apk'
    adb('uninstall',p); r=adb('install','-r',apk).strip().splitlines()[-1]; sh(f'pm grant {p} android.permission.RECORD_AUDIO; pm grant {p} android.permission.POST_NOTIFICATIONS; logcat -b crash -c')
    act=sh(f'cmd package resolve-activity --brief {p}').strip().splitlines()[-1]
    t=[]; fs=[]
    for v in range(3):
        o=sh(f'am start -W -n {act}'); t.append(int((re.search(r'TotalTime: (\d+)',o) or [0,0])[1])); time.sleep(14 if v==0 else 7)
        if v<2: fs.append(foto()); sh(f'am force-stop {p}'); time.sleep(1)
    dentro=[x[0] for x in textos()][:14]; q=toca(r'^(see pro|get pro|pro|go pro|unlock.*|.* pro)$') or toca('pro'); fs.append(foto()); muro=[x[0] for x in textos()][:10]
    vivo=sh(f'pidof {p}').strip(); c=caidas(p)
    print(f'{n}: {r} | arranques {t} ms | vivo {bool(vivo)} | caidas {c or "ninguna"} | {dentro} | toco {q!r}: {muro}',flush=True); hojas.append(fs); sh(f'am force-stop {p}')
if hojas:
    W=Image.new('RGB',(276*sum(len(f) for f in hojas),600),'gray'); x=0
    for f in hojas:
        for i in f: W.paste(i,(x,0)); x+=276
    W.save(F+'r8-'+sys.argv[1]+'.jpg',quality=80); print('hoja',F+'r8-'+sys.argv[1]+'.jpg')
