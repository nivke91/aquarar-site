# Site Aquarar

- **Modifier le contenu** (chantiers, photos, communes, coordonnées) : https://app.pagescms.org
- **Le site se met à jour tout seul** quelques minutes après chaque enregistrement (Netlify).

Structure :
- `contenu/` : textes et fiches modifiables (via Pages CMS)
- `images/chantiers/` : photos envoyées depuis Pages CMS
- `source/` : gabarits HTML et CSS (couleurs en haut de `source/css/site.css`)
- `outils/` : générateur du site (`python outils/generer_site.py` produit `public/`)
