import hashlib, hmac, json, os, platform, plistlib, re, secrets, shutil, subprocess, threading, time, urllib.parse, urllib.request, uuid, zipfile
from datetime import datetime, timezone
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
try:
    from PIL import Image, ImageOps
except ImportError:
    Image = ImageOps = None

DATA = Path(os.environ.get("FRAME_DATA", "/data"))
SHARE = Path(os.environ.get("FRAME_SHARE", "/share/ipad-kepkeret"))
CACHE, DRIVE = DATA / "jpg", DATA / "drive-cache"
for folder in (DATA, CACHE, DRIVE):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
for folder in (DATA, CACHE, DRIVE):
    folder.chmod(0o700)
opt_file = DATA / "options.json"
OPT = json.loads(opt_file.read_text()) if opt_file.is_file() else {}
if os.environ.get("FRAME_KODI"):
    import xbmcaddon
    settings = xbmcaddon.Addon()
    for name in ("pin", "drive_folder_id", "slide_seconds", "drive_check_seconds"):
        value=settings.getSetting(name)
        if value:
            OPT[name]=value
SECONDS = max(3, min(120, int(OPT.get("slide_seconds", 12))))
FOLDER = OPT.get("drive_folder_id") or ""
DRIVE_SECONDS = max(30, min(3600, int(OPT.get("drive_check_seconds", 60))))
EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
if Image:
    Image.MAX_IMAGE_PIXELS = 30_000_000
STOP=threading.Event()

def get_secret(name, default):
    path = DATA / name
    if not path.exists():
        path.write_text(default)
    return path.read_text().strip()

PIN = get_secret("frame-pin", str(10**9 + secrets.randbelow(9*10**9)))
if re.fullmatch(r"[0-9]{6,16}", OPT.get("pin", "")):
    PIN=OPT["pin"]
KEY = get_secret("frame-key", secrets.token_hex(32)).encode()
ALBUM = {}
LOCK = threading.Lock()
FAILED = {}

def session():
    value = str(int(time.time()) + 31*86400)
    return value + "." + hmac.new(KEY, value.encode(), hashlib.sha256).hexdigest()

def verified(token):
    if not re.fullmatch(r"[0-9]{10}\.[0-9a-f]{64}", token):
        return False
    value, sig = token.split(".", 1)
    return int(value) >= time.time() and hmac.compare_digest(sig, hmac.new(KEY, value.encode(), hashlib.sha256).hexdigest())

def rescan():
    global ALBUM
    next_album = {}
    for folder in (SHARE, DRIVE):
        if not folder.is_dir():
            continue
        root = folder.resolve()
        for f in folder.rglob("*"):
            if len(next_album) >= 3000:
                break
            if f.suffix.lower() not in EXTS or f.is_symlink() or f.name.startswith("."):
                continue
            try:
                f.resolve().relative_to(root)
                st = f.stat()
                if not f.is_file() or st.st_size > 30_000_000:
                    continue
                tag = hashlib.blake2s(f"{f}:{st.st_size}:{st.st_mtime_ns}".encode(), digest_size=16).hexdigest()
                out = CACHE / (tag + ".jpg")
                if not out.exists():
                    if tag in FAILED:
                        continue
                    temp = out.with_suffix(".tmp")
                    if Image is None:
                        if f.suffix.lower() not in {".jpg",".jpeg"}:
                            continue
                        with f.open("rb") as jpeg:
                            if jpeg.read(3)!=b"\xff\xd8\xff":
                                continue
                        shutil.copyfile(f,temp)
                        temp.replace(out)
                        next_album[tag]=(st.st_mtime,out)
                        continue
                    try:
                        with Image.open(f) as original:
                            im = ImageOps.exif_transpose(original)
                            im.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                            if im.mode in ("RGBA","LA") or "transparency" in im.info:
                                rgba = im.convert("RGBA")
                                c = Image.new("RGB", rgba.size, "white")
                                c.paste(rgba, mask=rgba.getchannel("A"))
                                im = c
                            im.convert("RGB").save(temp, "JPEG", quality=88, optimize=True)
                            temp.replace(out)
                    except (OSError, ValueError, Image.DecompressionBombError):
                        FAILED[tag] = True
                        if len(FAILED)>4000:
                            FAILED.pop(next(iter(FAILED)))
                        if temp.exists():
                            temp.unlink()
                        continue
                next_album[tag] = (st.st_mtime, out)
            except (OSError, ValueError):
                continue
    with LOCK:
        ALBUM = dict(sorted(next_album.items(), key=lambda item:item[1][0], reverse=True))
    for f in CACHE.glob("*.jpg"):
        if f.stem not in next_album:
            try:
                f.unlink()
            except FileNotFoundError:
                pass

def scan_loop():
    while not STOP.is_set():
        try:
            rescan()
        except OSError:
            print("A képmappa átmenetileg nem olvasható.", flush=True)
        STOP.wait(8)

def rclone_binary():
    current=shutil.which("rclone")
    if current:
        return current
    folder=DATA/"bin"
    folder.mkdir(mode=0o700,exist_ok=True)
    dest=folder/"rclone-1.76.1"
    if dest.is_file() and os.access(dest,os.X_OK):
        return str(dest)
    machine=platform.machine().lower()
    arch={"aarch64":"arm64","arm64":"arm64","armv7l":"arm-v7","armv8l":"arm-v7","x86_64":"amd64"}.get(machine)
    sha={
        "arm64":"3eef4b7ed3f71f9d8c37ab63939caafb35f61441819bb91c53b4ce5c1181c698",
        "arm-v7":"e50314809549402de2f8aa6173fb48d31af0f0c3bb05abebdd8a4cdbc3c5c05d",
        "amd64":"76e009a1d5d9325eeec3f9e0f6140c48f7b06a8cc66cec4d8ce8f1024ffa6c31",
    }.get(arch)
    if not sha:
        raise ValueError("Unsupported architecture")
    name="rclone-v1.76.1-linux-"+arch
    zip_path=folder/(name+".zip.tmp")
    exe_path=folder/"rclone.tmp"
    try:
        digest=hashlib.sha256()
        size=0
        with urllib.request.urlopen("https://downloads.rclone.org/v1.76.1/"+name+".zip",timeout=30) as reply, zip_path.open("wb") as saved:
            while not STOP.is_set():
                chunk=reply.read(65536)
                if not chunk:
                    break
                size+=len(chunk)
                if size>55_000_000:
                    raise ValueError("Unexpected archive size")
                digest.update(chunk)
                saved.write(chunk)
        if not hmac.compare_digest(digest.hexdigest(),sha):
            raise ValueError("Download checksum mismatch")
        with zipfile.ZipFile(zip_path) as z, z.open(name+"/rclone") as src, exe_path.open("wb") as out:
            shutil.copyfileobj(src,out)
        exe_path.chmod(0o700)
        exe_path.replace(dest)
        return str(dest)
    finally:
        for path in (zip_path,exe_path):
            if path.exists():
                path.unlink()

def drive_loop():
    if not FOLDER:
        return
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,150}", FOLDER):
        print("Érvénytelen Drive mappaazonosító.", flush=True)
        return
    source = DATA / "drive-source.conf"
    cfg, marker = DATA/"rclone.conf", DATA/"drive-config.sha256"
    reported = set()
    while not STOP.is_set():
        try:
            if not source.is_file():
                if "missing" not in reported:
                    print("Drive: hiányzik a drive-source.conf. A helyi mappa ettől még működik.", flush=True)
                    reported.add("missing")
            else:
                raw = source.read_bytes()
                if len(raw) > 65536:
                    raise ValueError("configuration too large")
                digest = hashlib.sha256(raw).hexdigest()
                if not cfg.is_file() or not marker.is_file() or marker.read_text() != digest:
                    cfg.write_bytes(raw)
                    cfg.chmod(0o600)
                    source.chmod(0o600)
                    marker.write_text(digest)
                # copy is intentionally one-way and never removes anything from Drive.
                binary = rclone_binary()
                result = subprocess.run([binary,"--config",str(cfg),"copy","driveframe:",str(DRIVE),
                     "--drive-root-folder-id",FOLDER,"--drive-scope","drive.readonly",
                     "--max-size","30M","--max-depth","5","--transfers","2",
                     "--include","*.{jpg,jpeg,png,webp,gif,bmp,tif,tiff,JPG,JPEG,PNG,WEBP,GIF,BMP,TIF,TIFF}",
                     "--timeout","25s","--contimeout","10s","--retries","1","--low-level-retries","2"],
                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=600)
                if result.returncode:
                    if "failed" not in reported:
                        print("Drive: nem sikerült olvasni a mappát; ellenőrizd az engedélyt és a mappaazonosítót.",flush=True)
                        reported.add("failed")
                else:
                    if "ok" not in reported:
                        print("Drive: az első sikeres letöltési ellenőrzés kész.",flush=True)
                        reported.add("ok")
                    reported.discard("failed")
        except (OSError,ValueError,subprocess.TimeoutExpired):
            if "transient" not in reported:
                print("Drive átmenetileg nem érhető el.",flush=True)
                reported.add("transient")
        STOP.wait(DRIVE_SECONDS)

HEAD = """<!doctype html><html lang="hu"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-status-bar-style" content="black"><title>Pi képkeret</title></head><body>"""
VIEW = HEAD + """<style>html,body{margin:0;width:100%;height:100%;background:#000;color:white;overflow:hidden;font:18px Arial}#pic{position:absolute;display:none}#message{position:absolute;left:15px;bottom:15px}</style><img id="pic" alt="Kép"><div id="message">Képek betöltése…</div><script>
(function(){var ids=[],i=0,k='',w=0,h=0,paint=0,p=document.getElementById('pic'),m=document.getElementById('message');
function fit(){var W=window.innerWidth,H=window.innerHeight;if(!w||!h||!W||!H)return;var q=Math.min(W/w,H/h),x=Math.floor(w*q),y=Math.floor(h*q);p.style.width=x+'px';p.style.height=y+'px';p.style.left=Math.floor((W-x)/2)+'px';p.style.top=Math.floor((H-y)/2)+'px';}
function show(){if(!ids.length)return;var id=ids[i],n=++paint,img=new Image();img.onload=function(){if(n!==paint)return;w=img.naturalWidth||img.width;h=img.naturalHeight||img.height;fit();p.src=img.src;p.style.display='block';m.innerHTML='';};img.onerror=function(){if(n===paint)m.innerHTML='A kép nem tölthető be.';};img.src='/p/'+id;}
function reload(){var x=new XMLHttpRequest();x.open('GET','/album?t='+(new Date()).getTime(),true);x.onreadystatechange=function(){if(x.readyState!==4)return;if(x.status===401){window.location.reload();return;}if(x.status!==200)return;try{var a=JSON.parse(x.responseText);if(!a.length){ids=[];k='';paint++;p.style.display='none';m.innerHTML='Még nincs fotó a mappában.';return;}if(k!==a.join(',')){ids=a;k=a.join(',');i=0;show();}}catch(e){m.innerHTML='Nem sikerült betölteni a képlistát.';}};x.send(null);}
window.onresize=fit;window.onorientationchange=function(){setTimeout(fit,300);};reload();setInterval(reload,10000);setInterval(function(){if(ids.length>1){i=(i+1)%ids.length;show();}},SLIDE_SECONDS*1000);
})();</script></body></html>""".replace("SLIDE_SECONDS",str(SECONDS))
PIN_PAGE = HEAD + """<main style="margin:22px;font:18px Arial"><h1>Pi képkeret</h1><form id="f" action="/unlock" method="post"><label for="pin">Képkeret kódja</label><br><input type="password" id="pin" name="pin" maxlength="20"><button type="submit">Megnyitás</button></form><p id="m"></p></main><script>(function(){if(!window.navigator.standalone)return;document.getElementById('f').onsubmit=function(){var x=new XMLHttpRequest();x.open('POST','/unlock',true);x.setRequestHeader('Content-Type','application/x-www-form-urlencoded');x.setRequestHeader('X-Frame-Request','unlock');x.onreadystatechange=function(){if(x.readyState===4){if(x.status===204)window.location.reload();else document.getElementById('m').innerHTML='A kód nem jó, vagy várj egy kicsit.';}};x.send('pin='+encodeURIComponent(document.getElementById('pin').value));return false;};})();</script></body></html>"""

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def send(self,status,data=b"",mime="text/plain; charset=utf-8",headers=None):
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Robots-Tag","noindex")
        for key,val in (headers or {}).items():
            self.send_header(key,val)
        self.end_headers()
        if data:
            self.wfile.write(data)

    def authorized(self):
        try:
            c=SimpleCookie(self.headers.get("Cookie",""))
            return "frame" in c and verified(c["frame"].value)
        except Exception:
            return False

    def do_GET(self):
        path=urllib.parse.urlsplit(self.path).path
        if path=="/":
            return self.send(200,(VIEW if self.authorized() else PIN_PAGE).encode(),"text/html; charset=utf-8")
        if path=="/ikon":
            return self.send(200,(HEAD+'<main style="margin:22px;font:18px Arial"><h1>Pi képkeret</h1><p>Aláíratlan Apple Web Clip profil: csak eltávolítható ikont ad hozzá, más beállítást nem változtat.</p><a href="/kepkeret.mobileconfig">Teljes képernyős ikon telepítése</a></main></body></html>').encode(),"text/html; charset=utf-8")
        if path=="/kepkeret.mobileconfig":
            host=self.headers.get("Host","")
            if not re.fullmatch(r"(?:[0-9]{1,3}\.){3}[0-9]{1,3}:[0-9]{1,5}",host):
                return self.send(400,b"A helyi IPv4 cimet hasznald.")
            prefix="hu.lutyo.pi-kepkeret"
            uid=lambda name:str(uuid.uuid5(uuid.NAMESPACE_URL,"http://"+host+"/"+name)).upper()
            profile={"PayloadType":"Configuration","PayloadVersion":1,"PayloadIdentifier":prefix,
                     "PayloadUUID":uid("profile"),"PayloadDisplayName":"Pi képkeret teljes képernyő",
                     "PayloadRemovalDisallowed":False,
                     "PayloadContent":[{"PayloadType":"com.apple.webClip.managed","PayloadVersion":1,
                         "PayloadIdentifier":prefix+".icon","PayloadUUID":uid("icon"),
                         "PayloadDisplayName":"Pi képkeret ikon","Label":"Pi képkeret teljes mód",
                         "URL":"http://"+host+"/","FullScreen":True,"IsRemovable":True}]}
            return self.send(200,plistlib.dumps(profile),"application/x-apple-aspen-config",{"Content-Disposition":"inline; filename=pi-kepkeret.mobileconfig"})
        if not self.authorized():
            return self.send(401)
        if path=="/album":
            with LOCK:
                keys=list(ALBUM)
            return self.send(200,json.dumps(keys).encode(),"application/json")
        if re.fullmatch(r"/p/[0-9a-f]{32}",path):
            with LOCK:
                entry=ALBUM.get(path.rsplit("/",1)[1])
            try:
                if entry:
                    return self.send(200,entry[1].read_bytes(),"image/jpeg")
            except FileNotFoundError:
                pass
        self.send(404)

    def do_POST(self):
        if self.path!="/unlock":
            return self.send(404)
        origin=self.headers.get("Origin")
        if origin and urllib.parse.urlsplit(origin).netloc!=self.headers.get("Host"):
            return self.send(403)
        try:
            length=int(self.headers.get("Content-Length","0"))
        except ValueError:
            return self.send(400)
        if not 0 < length < 512:
            return self.send(400)
        pin=urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8","replace")).get("pin",[""])[0]
        if not hmac.compare_digest(pin.encode(),PIN.encode()):
            time.sleep(0.7)
            return self.send(401,b"Hibas kod")
        cookie="frame="+session()+"; Path=/; Max-Age=2678400; HttpOnly; SameSite=Lax"
        hdr={"Set-Cookie":cookie}
        xhr=self.headers.get("X-Frame-Request")=="unlock"
        if not xhr:
            hdr["Location"]="/"
        self.send(204 if xhr else 303,headers=hdr)

def serve():
    print("Helyi képkeret kódja: "+PIN,flush=True)
    threading.Thread(target=scan_loop,daemon=True).start()
    threading.Thread(target=drive_loop,daemon=True).start()
    return ThreadingHTTPServer(("0.0.0.0",int(os.environ.get("FRAME_PORT","8098"))),Handler)

if __name__=="__main__":
    serve().serve_forever()
