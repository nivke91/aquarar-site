"""Construit le site Aquarar dans le dossier public/.

Lit le contenu modifiable (dossier contenu/, rempli via Pages CMS), les gabarits
(dossier source/) et les photos (images/), puis produit toutes les pages.
Lancé automatiquement par Netlify à chaque modification (voir netlify.toml).
En local :  python outils/generer_site.py
"""
import glob
import io
import json
import os
import re
import shutil
import sys
import unicodedata
from datetime import date
from html import escape
from urllib.parse import quote

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "outils"))
from textes_services import SERVICES  # noqa: E402

SORTIE = os.path.join(RACINE, "public")
DOMAINE = os.environ.get("URL", "https://aquarar.netlify.app").rstrip("/")
NOMS_CATEGORIES = {s["slug"]: s["nom"] for s in SERVICES}


def lire_json(chemin):
    with io.open(chemin, encoding="utf-8") as f:
        return json.load(f)


def slugifier(texte):
    t = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")


THEMES = [("eau", "Eau & orange", "#0a3d62", "#f28c28"), ("ardoise", "Ardoise & cuivre", "#26313a", "#c4702f"),
          ("vert", "Vert d'eau", "#0f4a4f", "#f2b705"), ("rouge", "Marine & rouge", "#14213d", "#e63946"),
          ("royal", "Bleu royal & jaune", "#1b2f7a", "#ffc300")]


def selecteur_themes():
    """Petit sélecteur pour comparer les thèmes, affiché seulement en mode « en construction »."""
    boutons = "".join(f'<button type="button" data-t="{t}" title="{n}" style="background:linear-gradient(135deg,{c1} 50%,{c2} 50%)"></button>'
                      for t, n, c1, c2 in THEMES)
    noms = json.dumps({t: n for t, n, _, _ in THEMES}, ensure_ascii=False)
    return f"""<div class="choix-theme" aria-label="Aperçu des thèmes">Thème :{boutons}<span class="nom"></span></div>
<script>(() => {{
  const noms = {noms}, html = document.documentElement, defaut = html.dataset.theme;
  const z = document.querySelector('.choix-theme');
  const appliquer = t => {{ html.dataset.theme = t; z.querySelectorAll('button').forEach(b => b.classList.toggle('actif', b.dataset.t === t));
    z.querySelector('.nom').textContent = noms[t] + (t === defaut ? ' (actuel)' : ''); sessionStorage.setItem('theme', t); }};
  z.addEventListener('click', e => e.target.dataset.t && appliquer(e.target.dataset.t));
  appliquer(new URLSearchParams(location.search).get('theme') || sessionStorage.getItem('theme') || defaut);
}})();</script>
"""


def habiller(html):
    """Ajoute le thème choisi à chaque page (et le sélecteur d'aperçu en mode construction)."""
    theme = R.get("theme") if R.get("theme") in {t for t, *_ in THEMES} else "eau"
    html = html.replace('<html lang="fr">', f'<html lang="fr" data-theme="{theme}">', 1)
    html = html.replace('<link rel="stylesheet" href="css/site.css">',
                        '<link rel="stylesheet" href="css/site.css">\n<link rel="stylesheet" href="css/themes.css">', 1)
    if MAQUETTE:
        html = html.replace("</body>", selecteur_themes() + "</body>", 1)
    return html


def ecrire(nom, html):
    if nom.endswith(".html"):
        html = habiller(html)
    with io.open(os.path.join(SORTIE, nom), "w", encoding="utf-8", newline="\n") as f:
        f.write(html)


# ---------------------------------------------------------------- contenu
R = lire_json(os.path.join(RACINE, "contenu", "reglages.json"))
TEL_AFFICHE = R.get("telephone", "").strip()
TEL_LIEN = "+33" + re.sub(r"\D", "", TEL_AFFICHE)[1:] if TEL_AFFICHE.startswith("0") else re.sub(r"[^\d+]", "", TEL_AFFICHE)
HORAIRES = R.get("horaires", "")
MAQUETTE = bool(R.get("site_en_construction", True))

VILLES_TOUTES = []
for f in glob.glob(os.path.join(RACINE, "contenu", "villes", "*.json")):
    v = lire_json(f)
    if not v.get("nom"):
        continue
    v["slug"] = "plombier-" + slugifier(v["nom"])
    VILLES_TOUTES.append(v)
VILLES_TOUTES.sort(key=lambda v: (v.get("ordre") or 999, v["nom"]))
VILLES = [v for v in VILLES_TOUTES if v.get("page_dediee")]

C = lire_json(os.path.join(RACINE, "contenu", "confiance.json"))
A_COMPLETER = re.compile(r"^\s*\[.*\]\s*$", re.S)


def rempli(valeur):
    """Vrai si le champ contient une vraie valeur (ni vide, ni « [à compléter] »)."""
    return bool(str(valeur or "").strip()) and not A_COMPLETER.match(str(valeur))


REALISATIONS = []
for f in glob.glob(os.path.join(RACINE, "contenu", "realisations", "*.json")):
    r = lire_json(f)
    if r.get("publie", True) and r.get("titre"):
        REALISATIONS.append(r)
REALISATIONS.sort(key=lambda r: str(r.get("date") or ""), reverse=True)


# ---------------------------------------------------------------- photos
def preparer_images():
    """Copie les photos en les redimensionnant (1600 px max) si Pillow est disponible."""
    src = os.path.join(RACINE, "images")
    dst = os.path.join(SORTIE, "images")
    try:
        from PIL import Image, ImageOps
    except ImportError:
        Image = None
    for chemin in glob.glob(os.path.join(src, "**", "*"), recursive=True):
        if os.path.isdir(chemin) or os.path.basename(chemin).startswith("."):
            continue
        cible = os.path.join(dst, os.path.relpath(chemin, src))
        os.makedirs(os.path.dirname(cible), exist_ok=True)
        if Image and chemin.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            try:
                with Image.open(chemin) as im:
                    im = ImageOps.exif_transpose(im)
                    im.thumbnail((1600, 1600))
                    if cible.lower().endswith((".jpg", ".jpeg")):
                        im.convert("RGB").save(cible, quality=80, optimize=True, progressive=True)
                    else:
                        im.save(cible, optimize=True)
                continue
            except Exception as e:  # image illisible : on copie telle quelle
                print("Image non optimisée :", chemin, e)
        shutil.copy2(chemin, cible)


def url_image(chemin):
    """Chemin relatif utilisable depuis les pages (images/chantiers/x.jpg)."""
    return (chemin or "").lstrip("/")


# ---------------------------------------------------------------- gabarits communs
IC_TEL = '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M6.6 10.8a15.1 15.1 0 0 0 6.6 6.6l2.2-2.2a1 1 0 0 1 1-.25 11.4 11.4 0 0 0 3.6.57 1 1 0 0 1 1 1V20a1 1 0 0 1-1 1A17 17 0 0 1 3 4a1 1 0 0 1 1-1h3.5a1 1 0 0 1 1 1c0 1.25.2 2.45.57 3.6a1 1 0 0 1-.25 1z"/></svg>'
ROBOTS = '<meta name="robots" content="noindex">\n' if MAQUETTE else ""
MENTIONS_PIED = (f"© {date.today().year} Aquarar · Entreprise individuelle · SIRET : {escape(R.get('siret', ''))} · "
                 f"Assurance décennale : {escape(R.get('assureur_decennale', ''))} · TVA non applicable, art. 293 B du CGI")


def entete(titre, meta, chemin, schema=""):
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(titre)} | Aquarar</title>
<meta name="description" content="{escape(meta)}">
<link rel="canonical" href="{DOMAINE}/{chemin}">
{ROBOTS}<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'><path d='M16 3C16 3 6 14 6 20a10 10 0 0 0 20 0C26 14 16 3 16 3z' fill='%230a6fd6'/></svg>">
<link rel="stylesheet" href="css/site.css">
{schema}</head>
<body>
<div class="bandeau-urgence">
  <div class="conteneur">
    <span>💧 Fuite, canalisation bouchée, plus d'eau chaude ? <a href="tel:{TEL_LIEN}">Appelez le {TEL_AFFICHE}</a></span>
    <span class="horaires">{escape(HORAIRES)}</span>
  </div>
</div>
<header>
  <div class="conteneur nav">
    <a href="index.html" class="logo" aria-label="Aquarar, accueil">
      <svg viewBox="0 0 32 32" aria-hidden="true"><path d="M16 3C16 3 6 14 6 20a10 10 0 0 0 20 0C26 14 16 3 16 3z" fill="var(--secondaire)"/><path d="M11 20a5 5 0 0 0 5 5" stroke="#fff" stroke-width="2" fill="none" stroke-linecap="round"/></svg>
      <span>AQUARAR<small>Plomberie · Leudeville</small></span>
    </a>
    <ul class="menu" id="menu">
      <li><a href="index.html#services">Services</a></li>
      <li><a href="index.html#realisations">Réalisations</a></li>
      <li><a href="index.html#zone">Zone d'intervention</a></li>
      <li><a href="tarifs.html">Tarifs</a></li>
      <li><a href="index.html#contact">Contact</a></li>
    </ul>
    <a href="index.html#contact" class="btn btn-accent">Devis gratuit</a>
    <button class="burger" aria-label="Ouvrir le menu" onclick="document.getElementById('menu').classList.toggle('ouvert')">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 6h18M3 12h18M3 18h18"/></svg>
    </button>
  </div>
</header>
<main>
"""


def liste_pied_villes():
    return "".join(f'<li><a href="{v["slug"]}.html">Plombier {escape(v["nom"])}</a></li>' for v in VILLES) + \
        '<li><a href="mentions-legales.html">Mentions légales</a></li>'


def pied():
    services = "".join(f'<li><a href="{s["slug"]}.html">{s["nom"]}</a></li>' for s in SERVICES)
    return f"""</main>
<footer>
  <div class="conteneur">
    <div>
      <h4>AQUARAR</h4>
      <p>Artisan plombier à Leudeville (91630). Dépannage, chauffe-eau, salle de bain et sanitaires dans le sud de l'Essonne.</p>
    </div>
    <div><h4>Services</h4><ul>{services}</ul></div>
    <div><h4>Zone d'intervention</h4><ul>{liste_pied_villes()}</ul></div>
    <p class="legal">{MENTIONS_PIED}</p>
  </div>
</footer>
<div class="appel-fixe">
  <a href="tel:{TEL_LIEN}" class="btn btn-accent">📞 Appeler</a>
  <a href="index.html#contact" class="btn btn-sec">Devis gratuit</a>
</div>
</body>
</html>
"""


def hero(fil, h1, accroche):
    return f"""<section class="page-hero">
  <div class="conteneur">
    <nav class="fil" aria-label="Fil d'Ariane">{fil}</nav>
    <h1>{h1}</h1>
    <p>{accroche}</p>
    <div class="actions">
      <a href="tel:{TEL_LIEN}" class="btn btn-accent">{IC_TEL} Appeler le {TEL_AFFICHE}</a>
      <a href="index.html#contact" class="btn btn-contour">Demander un devis gratuit</a>
    </div>
  </div>
</section>
"""


def encadre(titre="Besoin d'un plombier ?"):
    return f"""<aside class="encadre">
  <h3>{escape(titre)}</h3>
  <p>Appelez directement l'artisan, pas une plateforme.</p>
  <a href="tel:{TEL_LIEN}" class="tel-geant">{TEL_AFFICHE}</a>
  <a href="tel:{TEL_LIEN}" class="btn btn-accent">Appeler</a>
  <a href="index.html#contact" class="btn btn-plein">Devis gratuit en ligne</a>
  <ul><li>Prix annoncé avant travaux</li><li>Assurance décennale</li><li>Artisan basé à Leudeville</li></ul>
</aside>
"""


def faq_html(faq):
    items = "".join(f"<details><summary>{escape(q)}</summary><p>{escape(r)}</p></details>" for q, r in faq)
    return f'<h2>Questions fréquentes</h2><div class="faq">{items}</div>'


def fil_schema(etapes):
    data = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": f"{DOMAINE}/{u}"} for i, (n, u) in enumerate(etapes)]}
    return f'<script type="application/ld+json">{json.dumps(data, ensure_ascii=False)}</script>\n'


def bande_cta(texte):
    return f"""<section class="bande-cta">
  <div class="conteneur">
    <h2>{escape(texte)}</h2>
    <p>Devis gratuit et sans engagement. Réponse dans la journée.</p>
    <div class="actions">
      <a href="tel:{TEL_LIEN}" class="btn btn-accent">{IC_TEL} {TEL_AFFICHE}</a>
      <a href="index.html#contact" class="btn btn-plein">Demander un devis</a>
    </div>
  </div>
</section>
"""


def liens_villes(sauf=None):
    pages = "".join(f'<li><a href="{v["slug"]}.html">{escape(v["nom"])}</a></li>' for v in VILLES if v is not sauf)
    autres = "".join(f'<li><a href="index.html#zone">{escape(v["nom"])}</a></li>' for v in VILLES_TOUTES if not v.get("page_dediee"))
    return f'<ul class="liens-grille">{pages}{autres}</ul>'


def liens_services(sauf=None):
    return '<ul class="liens-grille">' + "".join(
        f'<li><a href="{s["slug"]}.html">{s["nom"]}</a></li>' for s in SERVICES if s["slug"] != sauf) + "</ul>"


# ---------------------------------------------------------------- réalisations
def photo_principale(r):
    return r.get("photo_apres") or (r.get("autres_photos") or [None])[0] or r.get("photo_avant")


def mini_realisations(liste, vide):
    if not liste:
        return f'<div class="a-completer">{vide}</div>'
    cartes = []
    for r in liste[:6]:
        img = photo_principale(r)
        visuel = (f'<img src="{escape(url_image(img))}" alt="{escape(r["titre"])} à {escape(r.get("ville", ""))}" loading="lazy">'
                  if img else '<div class="photo p2" style="aspect-ratio:4/3"></div>')
        cartes.append(f'<figure>{visuel}<figcaption><strong>{escape(r["titre"])}</strong>'
                      f'{escape(r.get("ville", ""))} · {escape(r.get("description", ""))}</figcaption></figure>')
    return '<div class="mini-real">' + "".join(cartes) + "</div>"


PLACEHOLDER_SVG = ('<div class="photo-placeholder"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6">'
                   '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M21 16l-5-5-8 8"/></svg>Photo du chantier</div>')


def bloc_realisations_accueil():
    cats = []
    for r in REALISATIONS:
        if r.get("categorie") in NOMS_CATEGORIES and r["categorie"] not in cats:
            cats.append(r["categorie"])
    filtres = '<button class="actif" data-filtre="tout">Tout</button>' + "".join(
        f'<button data-filtre="{c}">{NOMS_CATEGORIES[c]}</button>' for c in cats)
    cartes = []
    for i, r in enumerate(REALISATIONS):
        img = photo_principale(r)
        avant_apres = bool(r.get("photo_avant") and r.get("photo_apres"))
        badge = '<span class="badge">Avant / Après</span>' if avant_apres or not img else ""
        visuel = f'<img src="{escape(url_image(img))}" alt="{escape(r["titre"])}" loading="lazy">' if img else PLACEHOLDER_SVG
        exemple = '<span class="exemple">Exemple</span>' if r.get("exemple") else ""
        attrs = (f'data-cat="{escape(r.get("categorie", ""))}" data-titre="{escape(r["titre"])}" '
                 f'data-desc="{escape(r.get("description", ""))}" data-lieu="{escape(r.get("ville", ""))}" '
                 f'data-avant="{escape(url_image(r.get("photo_avant")) if avant_apres else "")}" '
                 f'data-apres="{escape(url_image(img) if img else "")}"')
        cartes.append(f"""      <article class="real" {attrs}>
        <div class="photo p{i % 6 + 1}">{visuel}{badge}{exemple}</div>
        <div class="infos"><h3>{escape(r["titre"])}</h3><p class="meta">{escape(r.get("ville", ""))} · {NOMS_CATEGORIES.get(r.get("categorie"), "")}</p></div>
      </article>""")
    note = ('<p class="note-maquette">Les chantiers marqués « Exemple » sont à remplacer par de vrais chantiers</p>'
            if any(r.get("exemple") for r in REALISATIONS) else "")
    if not cartes:
        cartes = ['<p class="sous-titre">Nos premiers chantiers arrivent bientôt.</p>']
    return f"""    <div class="filtres" role="group" aria-label="Filtrer les réalisations">{filtres}</div>
    <div class="grille-real" style="text-align:left">
{chr(10).join(cartes)}
    </div>
    {note}"""


# ---------------------------------------------------------------- confiance
ICONES = [
    '<path d="M12 2l8 4v6c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
    '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
    '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    '<circle cx="12" cy="10" r="3"/><path d="M12 21s-7-6.5-7-11a7 7 0 0 1 14 0c0 4.5-7 11-7 11z"/>',
]


def bloc_engagements():
    items = [e for e in (C.get("engagements") or []) if e.get("titre")][:4]
    cases = "".join(
        f'<div><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">{ICONES[i % 4]}</svg>'
        f'<p><strong>{escape(e["titre"])}</strong><span>{escape(e.get("texte", ""))}</span></p></div>'
        for i, e in enumerate(items))
    return f'<div class="confiance">\n  <div class="conteneur">{cases}</div>\n</div>' if cases else ""


def paragraphes(texte):
    return "".join(f"<p>{escape(l.strip())}</p>" for l in str(texte or "").split("\n") if l.strip())


def bloc_apropos():
    prenom = C.get("prenom", "")
    photo = C.get("photo")
    if photo:
        portrait = f'<img src="{escape(url_image(photo))}" alt="{escape(prenom)}, plombier Aquarar à Leudeville" loading="lazy">'
    else:
        portrait = ('<div class="vide"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="12" cy="8" r="4"/>'
                    '<path d="M4 21c0-4 3.6-7 8-7s8 3 8 7"/></svg>Photo de l\'artisan<br>(en tenue ou devant le camion)</div>')
    annees = C.get("annees_experience")
    badge = f'<div class="annees">{escape(str(annees))} ans<small>d\'expérience</small></div>' if rempli(annees) else ""
    infos = []
    if rempli(R.get("assureur_decennale")):
        infos.append(f'<li><strong>Assurance décennale :</strong> {escape(R["assureur_decennale"])}</li>')
    if rempli(C.get("delai_devis")):
        infos.append(f'<li><strong>Devis gratuit</strong> envoyé sous {escape(C["delai_devis"])}</li>')
    if rempli(C.get("deplacement")):
        infos.append(f'<li><strong>Déplacement :</strong> {escape(C["deplacement"])}</li>')
    if rempli(R.get("moyens_paiement")):
        infos.append(f'<li><strong>Paiement :</strong> {escape(R["moyens_paiement"])}</li>')
    if rempli(HORAIRES):
        infos.append(f'<li><strong>Horaires :</strong> {escape(HORAIRES)}</li>')
    manque = ""
    if MAQUETTE:
        trous = [n for n, v in [("photo", photo), ("prénom", prenom), ("années d'expérience", annees),
                                ("présentation", C.get("presentation")), ("assureur décennale", R.get("assureur_decennale")),
                                ("déplacement", C.get("deplacement")), ("moyens de paiement", R.get("moyens_paiement"))] if not rempli(v)]
        if trous:
            manque = f'<div class="a-completer">À compléter dans Pages CMS : {", ".join(trous)}.</div>'
    titre = f"Je m'appelle {escape(prenom)}, votre plombier à Leudeville" if rempli(prenom) else "Votre plombier à Leudeville"
    return f"""<section class="apropos" id="apropos">
  <div class="conteneur">
    <div class="portrait">{portrait}{badge}</div>
    <div class="texte">
      <span class="etiquette">Qui suis-je ?</span>
      <h2>{titre}</h2>
      {paragraphes(C.get("presentation")) if MAQUETTE or rempli(C.get("presentation")) else ""}
      <ul class="infos-pratiques">{"".join(infos)}</ul>
      {manque}
      <a href="tarifs.html" class="btn btn-plein">Voir les tarifs indicatifs</a>
    </div>
  </div>
</section>"""


def bloc_avis():
    avis = [a for a in (C.get("avis") or []) if a.get("texte")]
    lien = C.get("lien_avis_google") if rempli(C.get("lien_avis_google")) else ""
    note, nb = C.get("note_google"), C.get("nombre_avis_google")
    if not avis and not lien:
        if not MAQUETTE:
            return ""
        corps = ('<div class="a-completer" style="text-align:left">Cette section s\'affichera dès qu\'un avis ou le lien de la fiche Google '
                 'sera ajouté dans Pages CMS (rubrique « Présentation, avis et tarifs »). Uniquement de vrais avis clients, jamais inventés.</div>')
        resume = ""
    else:
        cartes = "".join(
            f'<div class="avis vrai"><div class="etoiles" aria-label="{int(a.get("note") or 5)} sur 5">{"★" * int(a.get("note") or 5)}</div>'
            f'<p>« {escape(a["texte"])} »</p><strong>{escape(a.get("nom", ""))}'
            f'{" · " + escape(a["ville"]) if a.get("ville") else ""}</strong></div>' for a in avis[:6])
        corps = f'<div class="avis-grille" style="text-align:left">{cartes}</div>' if cartes else ""
        resume = (f'<div class="resume-avis"><span class="etoiles">★★★★★</span> {escape(str(note))}/5 sur Google'
                  f'{" · " + escape(str(nb)) + " avis" if rempli(nb) else ""}</div>') if rempli(note) else ""
        if lien:
            corps += (f'<p style="margin-top:30px"><a href="{escape(lien)}" class="btn btn-plein" target="_blank" rel="noopener">'
                      f'Voir tous les avis sur Google ↗</a></p>')
    return f"""<section style="background:var(--clair)" id="avis">
  <div class="conteneur centre">
    <span class="etiquette">Avis clients</span>
    <h2>Ils nous ont fait confiance</h2>
    {resume}
    {corps}
  </div>
</section>"""


def page_tarifs():
    chemin = "tarifs.html"
    lignes = []
    for t in C.get("tarifs") or []:
        if not t.get("prestation"):
            continue
        if rempli(t.get("prix")):
            prix = escape(str(t["prix"]))
            prix = prix if any(c.isalpha() for c in prix) else f"à partir de {prix} €"
        elif MAQUETTE:
            prix = '<span class="manque">prix à compléter</span>'
        else:
            prix = "sur devis"
        detail = f'<small>{escape(t["detail"])}</small>' if t.get("detail") else ""
        lignes.append(f'<tr><td><strong>{escape(t["prestation"])}</strong>{detail}</td><td class="prix">{prix}</td></tr>')
    tableau = (f'<table class="tableau-tarifs"><thead><tr><th>Prestation</th><th style="text-align:right">Prix</th></tr></thead>'
               f'<tbody>{"".join(lignes)}</tbody></table>') if lignes else '<p>Tous nos prix sont établis sur devis gratuit.</p>'
    pratique = []
    if rempli(C.get("deplacement")):
        pratique.append(f"<li><strong>Déplacement :</strong> {escape(C['deplacement'])}</li>")
    if rempli(C.get("delai_devis")):
        pratique.append(f"<li><strong>Devis gratuit</strong> envoyé sous {escape(C['delai_devis'])}.</li>")
    if rempli(R.get("moyens_paiement")):
        pratique.append(f"<li><strong>Paiement :</strong> {escape(R['moyens_paiement'])}</li>")
    pratique.append("<li>TVA non applicable, art. 293 B du CGI : les prix affichés sont les prix que vous payez.</li>")
    html = entete("Tarifs plombier à Leudeville et dans le sud de l'Essonne",
                  "Tarifs indicatifs d'un plombier à Leudeville (91) : déplacement, recherche de fuite, chasse d'eau, chauffe-eau… "
                  "Prix annoncé avant travaux, devis gratuit.", chemin, fil_schema([("Accueil", ""), ("Tarifs", chemin)]))
    html += hero('<a href="index.html">Accueil</a> › Tarifs', "Tarifs indicatifs",
                 "Pas de mauvaise surprise : voici nos prix de base. Le prix exact est confirmé par écrit avant toute intervention.")
    html += f"""<section>
  <div class="conteneur contenu">
    <div class="texte">
      <h2>Prix des interventions courantes</h2>
      <p>{escape(C.get("tarifs_intro", ""))}</p>
      {tableau}
      <h2>Bon à savoir</h2>
      <ul>{"".join(pratique)}</ul>
      <h2>Pourquoi un prix « à partir de » ?</h2>
      <p>Chaque logement est différent : accès, état des canalisations, matériel choisi. Après un diagnostic sur place ou sur photo,
      vous recevez un devis détaillé et gratuit. Rien n'est facturé sans votre accord.</p>
      <h2>Nos services</h2>
      {liens_services()}
    </div>
    {encadre("Un devis précis ?")}
  </div>
</section>
"""
    html += bande_cta("Envoyez une photo, recevez un prix") + pied()
    ecrire(chemin, html)
    return chemin


# ---------------------------------------------------------------- pages
def page_accueil():
    s = io.open(os.path.join(RACINE, "source", "index.html"), encoding="utf-8").read()
    villes = "".join(
        f'<li><a href="{v["slug"]}.html">{escape(v["nom"])}</a></li>' if v.get("page_dediee") else f'<li>{escape(v["nom"])}</li>'
        for v in VILLES_TOUTES)
    s = (s.replace("{{REALISATIONS}}", bloc_realisations_accueil())
          .replace("{{CONFIANCE}}", bloc_engagements())
          .replace("{{APROPOS}}", bloc_apropos())
          .replace("{{AVIS}}", bloc_avis())
          .replace("{{VILLES}}", villes)
          .replace("{{PIED_VILLES}}", liste_pied_villes())
          .replace("{{MENTIONS_PIED}}", MENTIONS_PIED)
          .replace("{{ROBOTS}}", ROBOTS)
          .replace("{{ADRESSE_URL}}", quote(R.get("adresse", "Leudeville")))
          .replace("{{ADRESSE}}", escape(R.get("adresse", "Leudeville")))
          .replace("06 00 00 00 00", TEL_AFFICHE)
          .replace("+33600000000", TEL_LIEN)
          .replace("contact@aquarar.fr", escape(R.get("email", "")))
          .replace("Lun – Sam · 8h – 19h", escape(HORAIRES))
          .replace("https://aquarar.netlify.app/", DOMAINE + "/"))
    s = s.replace('"telephone": "+33600000000"', f'"telephone": "{TEL_LIEN}"')
    ecrire("index.html", s)


def page_mentions():
    s = io.open(os.path.join(RACINE, "source", "mentions-legales.html"), encoding="utf-8").read()
    for cle, val in R.items():
        s = s.replace("{{" + cle + "}}", escape(str(val)))
    ecrire("mentions-legales.html", s)


def page_service(s):
    chemin = f'{s["slug"]}.html'
    corps = "".join(f"<h2>{h}</h2>" + "".join(blocs) for h, blocs in s["sections"])
    chantiers = [r for r in REALISATIONS if r.get("categorie") == s["slug"] and not r.get("exemple")]
    html = entete(s["titre"], s["meta"], chemin, fil_schema([("Accueil", ""), (s["nom"], chemin)]))
    html += hero(f'<a href="index.html">Accueil</a> › {s["nom"]}', s["titre"], s["accroche"])
    html += f"""<section>
  <div class="conteneur contenu">
    <div class="texte">
      {corps}
      <h2>Nos réalisations</h2>
      {mini_realisations(chantiers, "Les chantiers de ce type apparaîtront ici automatiquement dès qu'ils seront ajoutés.")}
      {faq_html(s["faq"])}
      <h2>Où intervenons-nous ?</h2>
      <p>Basés à Leudeville, nous intervenons dans un rayon d'environ 20 km, notamment à :</p>
      {liens_villes()}
      <h2>Nos autres services</h2>
      {liens_services(s["slug"])}
    </div>
    {encadre()}
  </div>
</section>
"""
    html += bande_cta(f'{s["nom"]} : parlons de votre besoin') + pied()
    ecrire(chemin, html)
    return chemin


def page_ville(v):
    chemin = f'{v["slug"]}.html'
    nom = escape(v["nom"])
    titre = f'Plombier à {v["nom"]}'
    meta = (f'Plombier à {v["nom"]} : dépannage, recherche de fuite, chauffe-eau, salle de bain. '
            f'Artisan local basé à Leudeville, devis gratuit, prix annoncé avant travaux.')
    intro = escape(v.get("introduction") or f"Aquarar, artisan plombier basé à Leudeville, intervient à {v['nom']} pour vos dépannages et travaux de plomberie.")
    texte = "".join(f"<p>{escape(p)}</p>" for p in (v.get("texte") or "").split("\n") if p.strip())
    services = "".join(
        f'<li><a href="{s["slug"]}.html"><strong>{s["nom"]}</strong></a> : {escape(s["accroche"].split(":")[0].rstrip())}</li>' for s in SERVICES)
    chantiers = [r for r in REALISATIONS if slugifier(r.get("ville", "")) == slugifier(v["nom"]) and not r.get("exemple")]
    html = entete(f"{titre} – Dépannage et travaux", meta, chemin,
                  fil_schema([("Accueil", ""), ("Zone d'intervention", "index.html#zone"), (titre, chemin)]))
    html += hero(f'<a href="index.html">Accueil</a> › <a href="index.html#zone">Zone d\'intervention</a> › {nom}',
                 f"Votre plombier à {nom}", intro)
    html += f"""<section>
  <div class="conteneur contenu">
    <div class="texte">
      <h2>Un artisan local pour {nom}</h2>
      {texte}
      <h2>Nos services à {nom}</h2>
      <ul>{services}</ul>
      <h2>Nos chantiers à {nom}</h2>
      {mini_realisations(chantiers, f"Les chantiers réalisés à {nom} apparaîtront ici automatiquement dès qu'ils seront ajoutés.")}
      <h2>Questions fréquentes</h2>
      <div class="faq">
        <details><summary>Intervenez-vous rapidement à {nom} ?</summary><p>Oui, {nom} fait partie de notre zone d'intervention habituelle depuis Leudeville. Appelez-nous pour connaître la disponibilité du jour.</p></details>
        <details><summary>Le devis est-il gratuit ?</summary><p>Oui, le devis est gratuit et sans engagement. Le prix est annoncé avant toute intervention.</p></details>
        <details><summary>Quels moyens de paiement acceptez-vous ?</summary><p>{escape(R.get("moyens_paiement", ""))}</p></details>
      </div>
      <h2>Nous intervenons aussi à</h2>
      {liens_villes(sauf=v)}
    </div>
    {encadre(f"Plombier à {v['nom']}")}
  </div>
</section>
"""
    html += bande_cta(f"Un problème de plomberie à {v['nom']} ?") + pied()
    ecrire(chemin, html)
    return chemin


def main():
    if os.path.isdir(SORTIE):
        shutil.rmtree(SORTIE)
    shutil.copytree(os.path.join(RACINE, "source"), SORTIE,
                    ignore=shutil.ignore_patterns("index.html", "mentions-legales.html"))
    preparer_images()
    page_accueil()
    page_mentions()
    pages = [page_tarifs()] + [page_service(s) for s in SERVICES] + [page_ville(v) for v in VILLES]
    urls = [""] + pages + ["mentions-legales.html"]
    sitemap = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    sitemap += "".join(f"  <url><loc>{DOMAINE}/{u}</loc><lastmod>{date.today().isoformat()}</lastmod></url>\n" for u in urls)
    ecrire("sitemap.xml", sitemap + "</urlset>\n")
    ecrire("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {DOMAINE}/sitemap.xml\n")
    print(f"Site construit : {len(pages) + 2} pages, {len(REALISATIONS)} réalisations, {len(VILLES_TOUTES)} communes.")


if __name__ == "__main__":
    main()
