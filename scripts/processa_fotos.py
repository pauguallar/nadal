"""
Processa les fotos, GIFs i vídeos nous de la carpeta fotos/:
  1. Fotos  -> JPG reduït (màx. 1600 px), amb nom AAAA-MM-DD.jpg
     GIFs   -> es mantenen animats (AAAA-MM-DD.gif); si són molt grans, es passen a vídeo
     Vídeos -> MP4 compatible amb tots els mòbils (màx. 1280 px i 30 s) + miniatura JPG
  2. Actualitza fotos.json, que és el que llegeix la web.
  3. Amb l'argument «envia» (un cop pujats els canvis), envia un correu per cada novetat.

L'executa GitHub Actions automàticament cada cop que es puja alguna cosa a fotos/.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime, date
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageOps

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

ARREL = Path(__file__).resolve().parent.parent
FOTOS = ARREL / "fotos"
MINIS = FOTOS / "miniatures"
JSON = ARREL / "fotos.json"
ZONA = ZoneInfo(os.environ.get("ZONA_HORARIA", "Europe/Madrid"))
FITXER_NOVES = Path(os.environ.get("FITXER_NOVES", "/tmp/fotos_noves.json"))

EXT_IMATGE = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
EXT_GIF = {".gif"}
EXT_VIDEO = {".mp4", ".mov", ".m4v", ".webm", ".3gp", ".mkv"}
NOM_FET = re.compile(r"^(\d{4}-\d{2}-\d{2})(-\d+)?\.(jpg|gif|mp4)$")
TIPUS = {"jpg": "imatge", "gif": "gif", "mp4": "video"}
MIDA_MAX = 1600
VIDEO_MAX_PX = 1280
VIDEO_MAX_S = 30
GIF_MAX_BYTES = 10 * 1024 * 1024
MESOS = ["gener", "febrer", "març", "abril", "maig", "juny", "juliol",
         "agost", "setembre", "octubre", "novembre", "desembre"]


def data_bonica(d: date) -> str:
    mes = MESOS[d.month - 1]
    return f"{d.day} d'{mes}" if mes[0] in "aeiou" else f"{d.day} de {mes}"


def dies_fins_nadal(d: date) -> int:
    return (date(d.year, 12, 25) - d).days


def nom_lliure(d: date, ext: str) -> Path:
    """AAAA-MM-DD.ext, o AAAA-MM-DD-2.ext... si aquell dia ja hi ha alguna cosa."""
    base, n = d.isoformat(), 2
    nom = base
    while any((FOTOS / f"{nom}.{e}").exists() for e in TIPUS):
        nom = f"{base}-{n}"
        n += 1
    return FOTOS / f"{nom}.{ext}"


def ffmpeg(*args: str) -> None:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("cal ffmpeg per processar vídeos")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def miniatura(video: Path) -> None:
    MINIS.mkdir(exist_ok=True)
    desti = MINIS / f"{video.stem}.jpg"
    escala = f"scale='if(gt(iw,ih),min({MIDA_MAX},iw),-2)':'if(gt(iw,ih),-2,min({MIDA_MAX},ih))'"
    try:
        ffmpeg("-ss", "0.5", "-i", str(video), "-frames:v", "1", "-vf", escala, "-q:v", "3", str(desti))
    except subprocess.CalledProcessError:
        pass
    if not desti.exists() or desti.stat().st_size == 0:  # vídeo de menys de mig segon
        ffmpeg("-i", str(video), "-frames:v", "1", "-vf", escala, "-q:v", "3", str(desti))


def a_mp4(origen: Path, desti: Path) -> None:
    escala = (f"scale='if(gt(iw,ih),min({VIDEO_MAX_PX},iw),-2)':"
              f"'if(gt(iw,ih),-2,min({VIDEO_MAX_PX},ih))'")
    ffmpeg("-i", str(origen), "-t", str(VIDEO_MAX_S), "-vf", escala,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(desti))


def normalitza(origen: Path, d: date) -> Path:
    ext = origen.suffix.lower()

    if ext in EXT_GIF:
        with Image.open(origen) as im:
            animat = getattr(im, "is_animated", False)
        if not animat:
            ext = ".jpg"  # GIF estàtic: el tractem com una foto
        elif origen.stat().st_size <= GIF_MAX_BYTES:
            desti = nom_lliure(d, "gif")
            origen.rename(desti)
            return desti
        else:  # GIF enorme: vídeo en bucle, molt més lleuger
            desti = nom_lliure(d, "mp4")
            a_mp4(origen, desti)
            miniatura(desti)
            origen.unlink()
            return desti

    if ext in EXT_VIDEO:
        desti = nom_lliure(d, "mp4")
        a_mp4(origen, desti)
        miniatura(desti)
        origen.unlink()
        return desti

    with Image.open(origen) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((MIDA_MAX, MIDA_MAX))
        desti = nom_lliure(d, "jpg")
        im.save(desti, "JPEG", quality=85, optimize=True, progressive=True)
    origen.unlink()
    return desti


def entrada(f: Path, text: str) -> dict:
    m = NOM_FET.match(f.name)
    tipus = TIPUS[m.group(3)]
    e = {"fitxer": f"fotos/{f.name}", "data": m.group(1), "tipus": tipus, "text": text}
    if tipus == "video" and (MINIS / f"{f.stem}.jpg").exists():
        e["poster"] = f"fotos/miniatures/{f.stem}.jpg"
    return e


def main() -> int:
    FOTOS.mkdir(exist_ok=True)
    abans = json.loads(JSON.read_text()) if JSON.exists() else []
    ja_publicades = {f["fitxer"] for f in abans}
    textos = {f["fitxer"]: f.get("text", "") for f in abans}
    text_nou = os.environ.get("TEXT_FOTO", "").strip()
    avui = datetime.now(ZONA).date()

    noves, errors = [], 0
    for f in sorted(FOTOS.iterdir()):
        ext = f.suffix.lower()
        if not f.is_file() or f.name.startswith(".") or ext not in EXT_IMATGE | EXT_GIF | EXT_VIDEO:
            continue
        if NOM_FET.match(f.name) and f"fotos/{f.name}" in ja_publicades:
            continue
        md = re.match(r"^(\d{4}-\d{2}-\d{2})", f.name)
        d = date.fromisoformat(md.group(1)) if md else avui
        try:
            if NOM_FET.match(f.name):
                desti = f
                if desti.suffix == ".mp4" and not (MINIS / f"{desti.stem}.jpg").exists():
                    miniatura(desti)
            else:
                desti = normalitza(f, d)
        except Exception as e:
            errors += 1
            print(f"⚠️  No s'ha pogut processar {f.name}: {e}", file=sys.stderr)
            continue
        print(f"Nova: {f.name} -> {desti.name}")
        noves.append(desti)

    llista = []
    for f in sorted(FOTOS.iterdir()):
        if not NOM_FET.match(f.name):
            continue
        text = textos.get(f"fotos/{f.name}", "")
        if f in noves and text_nou and len(noves) == 1:
            text = text_nou
        llista.append(entrada(f, text))
    JSON.write_text(json.dumps(llista, ensure_ascii=False, indent=2) + "\n")
    print(f"fotos.json: {len(llista)} elements")

    FITXER_NOVES.write_text(json.dumps(
        [x for x in llista if ARREL / x["fitxer"] in noves], ensure_ascii=False))
    return 1 if errors else 0


def envia_correu(item: dict, url_base_raw: str, url_web: str) -> None:
    clau = os.environ.get("BUTTONDOWN_API_KEY")
    if not clau:
        print("  (sense BUTTONDOWN_API_KEY: no s'envia cap correu)")
        return
    d = date.fromisoformat(item["data"])
    falten = dies_fins_nadal(d)
    if d < datetime.now(ZONA).date():
        # Un dia que s'havia quedat sense foto i es recupera ara
        article = "l'" if d.day in (1, 11) else "el "
        assumpte = f"🗓️ Recuperem {article}{data_bonica(d)}"
    elif falten > 1:
        assumpte = f"🎄 Falten {falten} dies per Nadal"
    elif falten == 1:
        assumpte = "🎄 Demà és Nadal!"
    elif falten == 0:
        assumpte = "🎄 Bon Nadal!"
    else:
        assumpte = f"📸 La foto del {data_bonica(d)}"

    cos = f"## {data_bonica(d).capitalize()}\n\n"
    if item.get("tipus") == "video":
        enllac = url_web or f"{url_base_raw}{item['fitxer']}"
        if item.get("poster"):
            cos += f"[![Vídeo del {data_bonica(d)}]({url_base_raw}{item['poster']})]({enllac})\n\n"
        cos += f"▶️ **[Mira el vídeo d'avui a la web]({enllac})**\n\n"
    else:
        cos += f"![Foto del {data_bonica(d)}]({url_base_raw}{item['fitxer']})\n\n"
    if item.get("text"):
        cos += f"{item['text']}\n\n"
    if url_web and item.get("tipus") != "video":
        cos += f"[Veure totes les fotos i el compte enrere]({url_web})\n"

    dades = json.dumps({"subject": assumpte, "body": cos, "status": "about_to_send"}).encode()
    peticio = urllib.request.Request(
        "https://api.buttondown.com/v1/emails", data=dades, method="POST",
        headers={
            "Authorization": f"Token {clau}",
            "Content-Type": "application/json",
            "X-Buttondown-Live-Dangerously": "true",  # confirmació única per enviar per API
        },
    )
    with urllib.request.urlopen(peticio, timeout=30) as r:
        print(f"  ✉️  Correu enviat ({r.status}): {assumpte}")


def envia() -> int:
    noves = json.loads(FITXER_NOVES.read_text()) if FITXER_NOVES.exists() else []
    repo = os.environ.get("GITHUB_REPOSITORY")  # usuari/repositori
    branca = os.environ.get("GITHUB_REF_NAME", "main")
    url_web = os.environ.get("URL_WEB", "")
    if not url_web and repo:
        usuari, nom = repo.split("/")
        url_web = f"https://{usuari}.github.io/{nom}/"
    url_base_raw = f"https://raw.githubusercontent.com/{repo}/{branca}/" if repo else url_web

    errors = 0
    for item in noves:
        try:
            envia_correu(item, url_base_raw, url_web)
        except Exception as e:
            errors += 1
            print(f"  ⚠️  No s'ha pogut enviar el correu: {e}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(envia() if sys.argv[1:] == ["envia"] else main())
