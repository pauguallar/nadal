"""
Processa les fotos noves de la carpeta fotos/:
  1. Les converteix a JPG, les redueix (màx. 1600 px) i les renombra amb la data (AAAA-MM-DD.jpg).
  2. Actualitza fotos.json, que és el que llegeix la web.
  3. Amb l'argument «envia» (un cop pujats els canvis), envia un correu als subscriptors amb cada foto nova.

L'executa GitHub Actions automàticament cada cop que es puja una foto.
"""
import json
import os
import re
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
JSON = ARREL / "fotos.json"
ZONA = ZoneInfo(os.environ.get("ZONA_HORARIA", "Europe/Madrid"))
EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".gif"}
NOM_FET = re.compile(r"^(\d{4}-\d{2}-\d{2})(-\d+)?\.jpg$")
MIDA_MAX = 1600
MESOS = ["gener", "febrer", "març", "abril", "maig", "juny", "juliol",
         "agost", "setembre", "octubre", "novembre", "desembre"]


def data_bonica(d: date) -> str:
    mes = MESOS[d.month - 1]
    return f"{d.day} d'{mes}" if mes[0] in "aeiou" else f"{d.day} de {mes}"


def dies_fins_nadal(d: date) -> int:
    nadal = date(d.year, 12, 25)
    return (nadal - d).days


def nom_lliure(d: date) -> Path:
    cami = FOTOS / f"{d.isoformat()}.jpg"
    n = 2
    while cami.exists():
        cami = FOTOS / f"{d.isoformat()}-{n}.jpg"
        n += 1
    return cami


def normalitza(origen: Path, d: date) -> Path:
    """Converteix a JPG reduït i amb el nom de la data."""
    with Image.open(origen) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((MIDA_MAX, MIDA_MAX))
        desti = nom_lliure(d)
        im.save(desti, "JPEG", quality=85, optimize=True, progressive=True)
    origen.unlink()
    return desti


def envia_correu(foto: dict, url_imatge: str, url_web: str) -> None:
    clau = os.environ.get("BUTTONDOWN_API_KEY")
    if not clau:
        print("  (sense BUTTONDOWN_API_KEY: no s'envia cap correu)")
        return
    d = date.fromisoformat(foto["data"])
    falten = dies_fins_nadal(d)
    if falten > 1:
        assumpte = f"🎄 Falten {falten} dies per Nadal"
    elif falten == 1:
        assumpte = "🎄 Demà és Nadal!"
    elif falten == 0:
        assumpte = "🎄 Bon Nadal!"
    else:
        assumpte = f"📸 La foto del {data_bonica(d)}"

    cos = f"## {data_bonica(d).capitalize()}\n\n![Foto del {data_bonica(d)}]({url_imatge})\n\n"
    if foto.get("text"):
        cos += f"{foto['text']}\n\n"
    if url_web:
        cos += f"[Veure totes les fotos i el compte enrere]({url_web})\n"

    dades = json.dumps({"subject": assumpte, "body": cos, "status": "about_to_send"}).encode()
    peticio = urllib.request.Request(
        "https://api.buttondown.com/v1/emails",
        data=dades,
        method="POST",
        headers={
            "Authorization": f"Token {clau}",
            "Content-Type": "application/json",
            # Confirmació única que demana Buttondown per enviar per API
            "X-Buttondown-Live-Dangerously": "true",
        },
    )
    with urllib.request.urlopen(peticio, timeout=30) as r:
        print(f"  ✉️  Correu enviat ({r.status}): {assumpte}")


def main() -> int:
    FOTOS.mkdir(exist_ok=True)
    abans = json.loads(JSON.read_text()) if JSON.exists() else []
    ja_enviades = {f["fitxer"] for f in abans}
    textos = {f["fitxer"]: f.get("text", "") for f in abans}
    text_nou = os.environ.get("TEXT_FOTO", "").strip()
    avui = datetime.now(ZONA).date()

    noves = []
    for f in sorted(FOTOS.iterdir()):
        if f.suffix.lower() not in EXT or f.name.startswith("."):
            continue
        m = NOM_FET.match(f.name)
        if m and f"fotos/{f.name}" in ja_enviades:
            continue
        # Foto nova: si el nom ja porta data (AAAA-MM-DD...), la fem servir; si no, avui
        md = re.match(r"^(\d{4}-\d{2}-\d{2})", f.name)
        d = date.fromisoformat(md.group(1)) if md else avui
        if m:  # ja té el format final, però no era al JSON
            desti = f
        else:
            desti = normalitza(f, d)
        print(f"Nova foto: {f.name} -> {desti.name}")
        noves.append(desti)

    llista = []
    for f in sorted(FOTOS.glob("*.jpg")):
        m = NOM_FET.match(f.name)
        if not m:
            continue
        clau = f"fotos/{f.name}"
        text = textos.get(clau, "")
        if f in noves and text_nou and len(noves) == 1:
            text = text_nou
        llista.append({"fitxer": clau, "data": m.group(1), "text": text})
    JSON.write_text(json.dumps(llista, ensure_ascii=False, indent=2) + "\n")
    print(f"fotos.json: {len(llista)} fotos")

    Path(os.environ.get("FITXER_NOVES", "/tmp/fotos_noves.json")).write_text(
        json.dumps([x for x in llista if ARREL / x["fitxer"] in noves], ensure_ascii=False))
    return 0


def envia() -> int:
    noves = json.loads(Path(os.environ.get("FITXER_NOVES", "/tmp/fotos_noves.json")).read_text())
    repo = os.environ.get("GITHUB_REPOSITORY")  # usuari/repositori
    branca = os.environ.get("GITHUB_REF_NAME", "main")
    url_web = os.environ.get("URL_WEB", "")
    if not url_web and repo:
        usuari, nom = repo.split("/")
        url_web = f"https://{usuari}.github.io/{nom}/"

    errors = 0
    for foto in noves:
        url_imatge = (f"https://raw.githubusercontent.com/{repo}/{branca}/{foto['fitxer']}"
                      if repo else f"{url_web}{foto['fitxer']}")
        try:
            envia_correu(foto, url_imatge, url_web)
        except Exception as e:
            errors += 1
            print(f"  ⚠️  No s'ha pogut enviar el correu: {e}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(envia() if sys.argv[1:] == ["envia"] else main())
