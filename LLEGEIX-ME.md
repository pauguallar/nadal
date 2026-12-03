# 🎄 Compte enrere per Nadal

Una web amb compte enrere fins a Nadal, una foto cada dia (calendari d'advent) i un butlletí que envia cada foto nova per correu als subscriptors.

**Tot és gratuït:** la web va a GitHub Pages i els correus a Buttondown (gratis fins a 100 subscriptors).

---

## Posada en marxa (uns 15 minuts, només un cop)

### 1. Puja la web a GitHub
1. Crea un compte a [github.com](https://github.com) si no en tens.
2. **New repository** → nom, per exemple `nadal` → **Public** → *Create repository*.
3. A la pàgina del repositori: **uploading an existing file** → arrossega-hi **tot el contingut** d'aquesta carpeta (inclosa la carpeta oculta `.github`) → *Commit changes*.
   - Si l'explorador no et deixa arrossegar `.github`, crea'l a mà: **Add file → Create new file**, nom `.github/workflows/publica-foto.yml`, i enganxa-hi el contingut del fitxer.

### 2. Activa la web
1. **Settings → Pages** → *Source*: **Deploy from a branch** → branca `main`, carpeta `/ (root)` → *Save*.
2. En un minut la web serà a `https://EL-TEU-USUARI.github.io/nadal/`.

### 3. Dona permís al robot per desar les fotos
**Settings → Actions → General → Workflow permissions** → marca **Read and write permissions** → *Save*.

### 4. Configura el butlletí (Buttondown)
1. Crea un compte gratuït a [buttondown.com](https://buttondown.com). El teu usuari és el que surt a `buttondown.com/USUARI`.
2. A Buttondown, **Settings → API** → copia la clau (API key).
3. A GitHub: **Settings → Secrets and variables → Actions → New repository secret**
   - Nom: `BUTTONDOWN_API_KEY`
   - Valor: la clau que has copiat.
4. Edita `config.js` a GitHub (icona del llapis) i posa-hi el teu usuari:
   ```js
   buttondownUsuari: "el-teu-usuari",
   ```
   Pots canviar també el `nom` que surt a la capçalera.

Llestos! ✅

---

## Penjar la foto del dia (des del mòbil o l'ordinador)

1. Obre el repositori a GitHub i entra a la carpeta **`fotos`**.
2. **Add file → Upload files** → tria la foto.
3. *(Opcional)* A la casella del missatge escriu un peu de foto, per exemple «Primera nevada a casa». Sortirà a la web i al correu.
4. **Commit changes**.

En 1–2 minuts, automàticament:
- la foto es redueix i es renombra amb la data d'avui,
- surt a la web (foto d'avui + calendari),
- s'envia per correu a tots els subscriptors.

> **Truc:** si vols penjar una foto d'un altre dia, posa-li com a nom la data: `2026-12-05.jpg`.
> **Truc 2:** des del mòbil, l'app de GitHub o el navegador en mode escriptori funcionen bé.

---

## Coses a saber
- Els subscriptors reben primer un correu per **confirmar** la subscripció (normativa antispam). Es poden donar de baixa des de qualsevol correu.
- Pots veure els subscriptors i els correus enviats al tauler de Buttondown.
- Si un enviament falla, ho veuràs a la pestanya **Actions** de GitHub amb una creu vermella; la foto igualment queda publicada a la web.
- El repositori és públic: no hi pugis fotos que no vulguis que es puguin veure.

## Fitxers
| Fitxer | Per a què serveix |
|---|---|
| `index.html` | La web |
| `config.js` | El teu nom i l'usuari de Buttondown |
| `fotos/` | Aquí van les fotos |
| `fotos.json` | Llista de fotos (s'actualitza sola, no cal tocar-la) |
| `scripts/processa_fotos.py` | Redueix les fotos i envia el correu |
| `.github/workflows/publica-foto.yml` | Executa l'script cada cop que puges una foto |
