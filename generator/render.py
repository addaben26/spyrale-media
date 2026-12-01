#!/usr/bin/env python3
"""Générateur du post Instagram quotidien SPYRALE (lundi à vendredi).

Commandes :
  render.py verify                      vérifie par le calcul toute la banque
  render.py next [--date YYYY-MM-DD]    choisit le prochain défi, le vérifie, génère l'image et la légende
  render.py mark ID MEDIA_ID [--date D] enregistre la publication dans posted.json
  render.py preview                     génère un exemple de chaque design dans build/
"""
import argparse, datetime, html, json, re, subprocess, sys
from pathlib import Path

import sympy as sp
from sympy import Rational as R, symbols, solve, expand, sqrt
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
BANK = ROOT / "generator" / "challenges.json"
POSTED = ROOT / "generator" / "posted.json"
BUILD = ROOT / "build"
OUT = ROOT / "instagram"
FONTS = ROOT / "node_modules" / "@fontsource"
CHLOE = ROOT / "assets" / "chloe.jpg"
RAW = "https://raw.githubusercontent.com/addaben26/spyrale-media/main/instagram/{}"
SITE = "www.spyrale.com"
W, H = 1080, 1350

BLUE, ORANGE, CREAM, NAVY, LIGHT = "#2F4BFF", "#FF5B3A", "#F4EFE6", "#0B1020", "#8FB0FF"

# lundi=0 ... vendredi=4 : (type, design)
PLAN = {0: ("erreur", "cream"), 1: ("astuce", "card"), 2: ("qcm", "blue"),
        3: ("probleme", "orange"), 4: ("erreur", "night")}

CLOSERS = [
    "Tu peux maintenant discuter avec ton propre professeur particulier de maths (une IA, Alex ou Chloé), disponible quand tu veux et où tu veux. Le test est gratuit sur " + SITE,
    "Avec SPYRALE, tu as ton propre professeur particulier de maths dans ta poche : il t'explique à voix haute, quand tu veux et où tu veux. Essaie gratuitement sur " + SITE,
    "Bloqué sur un exercice un soir de semaine ? Tu peux désormais discuter avec ton propre professeur particulier de maths, disponible à toute heure. Test gratuit : " + SITE,
    "SPYRALE, c'est un professeur particulier de maths (une IA) qui regarde ton exercice, repère ton erreur et te guide pour que tu trouves seul. Test gratuit sur " + SITE,
    "Ton propre professeur particulier de maths, disponible quand tu veux, où tu veux, pour la 6e comme pour la 3e. Tu peux l'essayer gratuitement ici : " + SITE,
]

# ------------------------------------------------------------------ vérification
NS = {**{k: getattr(sp, k) for k in ("solve", "expand", "sqrt", "simplify")}, "R": R, "x": symbols("x")}


def ev(expr, ns):
    return eval(expr, {"__builtins__": {"max": max, "min": min, "range": range, "sorted": sorted}}, ns)


def verify(e):
    """Retourne None si tout est cohérent, sinon un message d'erreur."""
    ns = dict(NS)
    if e.get("setup"):
        exec(e["setup"], {"__builtins__": {"max": max, "min": min}}, ns)
    t = e["type"]
    try:
        if t == "erreur":
            res = [bool(ev(c, ns)) for c in e["checks"]]
            want = [i != e["wrong"] - 1 for i in range(len(e["lines"]))]
            if len(e["checks"]) != len(e["lines"]) or res != want:
                return f"lignes {res} != attendu {want}"
        elif t == "qcm":
            res = [bool(ev(c, ns)) for c in e["truth"]]
            want = [i == e["correct"] for i in range(len(e["options"]))]
            if len(e["options"]) != 4 or res != want:
                return f"options {res} != attendu {want}"
        elif t == "probleme":
            a, b = ev(e["calc"], ns), ev(e["expected"], ns)
            if a != b:
                return f"calcul {a} != attendu {b}"
        elif t == "astuce":
            res = [bool(ev(c, ns)) for c in e["checks"]]
            if not all(res):
                return f"vérifications astuce {res}"
        else:
            return "type inconnu"
    except Exception as exc:  # noqa
        return f"exception {exc!r}"
    return None


# ------------------------------------------------------------------ rendu HTML
def m(s):
    """Texte -> HTML : échappe, convertit ^n en exposant."""
    s = html.escape(s, quote=False)
    return re.sub(r"\^([−-]?\d+)", r"<sup>\1</sup>", s)


def font_css():
    def ff(fam, pkg, f, w, style="normal"):
        p = FONTS / pkg / "files" / f
        return f"@font-face{{font-family:'{fam}';src:url('file://{p}') format('woff2');font-weight:{w};font-style:{style}}}"
    return "".join([
        ff("Bricolage Grotesque", "bricolage-grotesque", "bricolage-grotesque-latin-400-normal.woff2", 400),
        ff("Bricolage Grotesque", "bricolage-grotesque", "bricolage-grotesque-latin-600-normal.woff2", 600),
        ff("Bricolage Grotesque", "bricolage-grotesque", "bricolage-grotesque-latin-800-normal.woff2", 800),
        ff("Caveat", "caveat", "caveat-latin-700-normal.woff2", 700),
        ff("Instrument Serif", "instrument-serif", "instrument-serif-latin-400-italic.woff2", 400, "italic"),
    ])


BASE = font_css() + """
*{box-sizing:border-box}html,body{margin:0;padding:0}
body{width:1080px;height:1350px;overflow:hidden;font-family:'Bricolage Grotesque','DejaVu Sans',sans-serif;color:#0B1020}
.page{position:relative;width:1080px;height:1350px;overflow:hidden;display:flex;flex-direction:column;justify-content:space-between}
.logo{font-size:40px;font-weight:800;letter-spacing:-.5px}
.tag{font-size:22px;font-weight:800;letter-spacing:2px;text-transform:uppercase;padding:8px 16px;border-radius:8px;transform:rotate(-2deg);white-space:nowrap}
.hand{font-family:'Caveat',cursive;font-weight:700;line-height:1}
.ser{font-family:'Instrument Serif',serif;font-style:italic;font-weight:400}
.cta{font-size:28px;font-weight:800;padding:16px 30px;border-radius:999px;white-space:nowrap}
.top{display:flex;align-items:center;justify-content:space-between}
.bot{display:flex;align-items:center;justify-content:space-between;gap:24px}
.site{font-size:20px;font-weight:600;opacity:.65;letter-spacing:.5px}
sup{font-size:.6em;line-height:0;vertical-align:.5em}
.paper{background-color:#FBF8F1;background-image:linear-gradient(to right,transparent 58px,rgba(255,91,58,.55) 58px,rgba(255,91,58,.55) 60px,transparent 60px),repeating-linear-gradient(to bottom,transparent 0,transparent 39px,rgba(47,75,255,.16) 39px,rgba(47,75,255,.16) 40px)}
"""


def page(body_class, style, inner):
    return f"<!doctype html><html lang='fr'><head><meta charset='utf-8'><style>{BASE}{style}</style></head><body><div class='page {body_class}'>{inner}</div></body></html>"


def fit(lines, lo, hi, width, k=0.46):
    n = max(len(re.sub(r"\^", "", s)) for s in lines)
    return max(lo, min(hi, int(width / (k * n))))


def tpl_erreur(e, design):
    n = len(e["lines"])
    fs = fit(e["lines"], 44, 82, 720)
    night = design == "night"
    titre = e.get("titre") or ("Une seule ligne est fausse." if True else "")
    enonce = f"<div style='font-size:30px;font-weight:600;opacity:.8'>{m(e['enonce'])}</div>" if e.get("enonce") else ""
    cards = ""
    for i, l in enumerate(e["lines"], 1):
        cards += f"<div class='card'><span class='badge'>{i}</span><span class='eq' style='font-size:{fs}px'>{m(l)}</span></div>"
    ask = f"Ligne 1, 2 ou 3 ?" if n == 3 else "Laquelle ?"
    if night:
        style = f"""
        .page{{padding:56px 72px 52px;background:{NAVY};color:#fff;
          background-image:radial-gradient(rgba(143,176,255,.22) 2px,transparent 2.5px);background-size:44px 44px}}
        .tag{{background:{ORANGE};color:#fff}}
        h1{{margin:6px 0 0;font-size:88px;line-height:.98;font-weight:800;letter-spacing:-3px}}
        h1 span{{color:#FF8A70;letter-spacing:-1px}}
        .card{{display:flex;align-items:center;gap:30px;background:rgba(255,255,255,.07);border:3px solid {LIGHT};border-radius:22px;padding:26px 34px;margin-top:22px}}
        .badge{{flex:none;width:76px;height:76px;border-radius:50%;background:{ORANGE};color:#fff;display:flex;align-items:center;justify-content:center;font-size:44px;font-weight:800}}
        .eq{{font-weight:800;letter-spacing:-1px;white-space:nowrap}}
        .cta{{background:#fff;color:{NAVY}}}
        """
        inner = f"""
        <div class='top'><span class='logo'>SPYRALE</span><span class='tag'>Maths · {e['niveau']}</span></div>
        <div><span class='hand' style='font-size:54px;color:{LIGHT}'>{m(e['chapitre'])}</span>
          <h1>{m(titre)} <span class='ser'>{ask}</span></h1>{enonce}</div>
        <div>{cards}</div>
        <div class='bot'><span class='hand' style='font-size:46px;color:{LIGHT}'>réponse en commentaire</span><span class='cta'>Teste gratuitement →</span></div>
        <div class='site'>{SITE}</div>"""
    else:
        style = f"""
        .page{{padding:52px 64px 44px 96px;color:{NAVY}}}
        .tag{{background:{BLUE};color:#fff}}
        h1{{margin:4px 0 0;font-size:84px;line-height:.98;font-weight:800;letter-spacing:-3px}}
        h1 span{{color:{BLUE};letter-spacing:-1px}}
        .card{{display:flex;align-items:center;gap:28px;background:#fff;border:3px solid {NAVY};border-radius:20px;box-shadow:9px 9px 0 {NAVY};padding:24px 32px;margin:0 10px 26px 0}}
        .badge{{flex:none;width:72px;height:72px;border-radius:50%;background:{BLUE};color:#fff;border:3px solid {NAVY};display:flex;align-items:center;justify-content:center;font-size:42px;font-weight:800}}
        .eq{{font-weight:800;letter-spacing:-1px;white-space:nowrap}}
        .cta{{background:{BLUE};color:#fff;border:2px solid {NAVY};box-shadow:0 6px 0 {NAVY}}}
        """
        inner = f"""
        <div class='top'><span class='logo'>SPYRALE</span><span class='tag'>Maths · {e['niveau']}</span></div>
        <div><span class='hand' style='font-size:54px;color:{ORANGE}'>{m(e['chapitre'])}</span>
          <h1>{m(titre)} <span class='ser'>{ask}</span></h1>{enonce}</div>
        <div style='padding-top:10px'>{cards}</div>
        <div class='bot'><span class='hand' style='font-size:46px;color:{ORANGE}'>réponse en commentaire</span><span class='cta'>Teste gratuitement →</span></div>
        <div class='site'>{SITE}</div>"""
    return page("" if night else "paper", style, inner)


def tpl_qcm(e, design):
    q = e["question"]
    qfs = 64 if len(q) <= 50 else 56 if len(q) <= 90 else 48
    ofs = fit(e["options"], 40, 58, 640)
    opts = "".join(
        f"<div class='opt'><span class='let'>{'ABCD'[i]}</span><span style='font-size:{ofs}px;font-weight:800;letter-spacing:-1px'>{m(o)}</span></div>"
        for i, o in enumerate(e["options"]))
    style = f"""
    .page{{padding:56px 72px 52px;background:{BLUE};color:#fff}}
    .page:before{{content:'';position:absolute;right:-220px;top:-220px;width:620px;height:620px;border-radius:50%;background:rgba(255,255,255,.09)}}
    .page:after{{content:'';position:absolute;left:-160px;bottom:140px;width:380px;height:380px;border-radius:50%;background:rgba(255,91,58,.9);opacity:.0}}
    .page>*{{position:relative}}
    .tag{{background:{ORANGE};color:#fff}}
    h1{{margin:10px 0 0;font-size:{qfs}px;line-height:1.04;font-weight:800;letter-spacing:-2px}}
    .opt{{display:flex;align-items:center;gap:28px;background:{CREAM};color:{NAVY};border:3px solid {NAVY};border-radius:22px;box-shadow:0 8px 0 {NAVY};padding:20px 30px;margin-bottom:28px}}
    .let{{flex:none;width:76px;height:76px;border-radius:50%;background:{NAVY};color:#fff;display:flex;align-items:center;justify-content:center;font-size:44px;font-weight:800}}
    .cta{{background:{ORANGE};color:#fff;border:3px solid #fff}}
    """
    inner = f"""
    <div class='top'><span class='logo'>SPYRALE</span><span class='tag'>QCM · {e['niveau']}</span></div>
    <div><span class='hand' style='font-size:56px;color:#CFDBFF'>{m(e['chapitre'])}</span><h1>{m(q)}</h1></div>
    <div style='padding-top:6px'>{opts}</div>
    <div class='bot'><span class='hand' style='font-size:46px;color:#CFDBFF'>A, B, C ou D en commentaire</span><span class='cta'>Teste gratuitement →</span></div>
    <div class='site'>{SITE}</div>"""
    return page("", style, inner)


def tpl_probleme(e, design):
    q = e["question"]
    qfs = 74 if len(q) <= 70 else 64 if len(q) <= 110 else 56
    style = f"""
    .page{{padding:56px 72px 52px;background-color:{ORANGE};color:{NAVY};
      background-image:repeating-linear-gradient(to bottom,transparent 0,transparent 53px,rgba(11,16,32,.12) 53px,rgba(11,16,32,.12) 54px)}}
    .tag{{background:{NAVY};color:#fff}}
    .sticker{{background:{CREAM};border:4px solid {NAVY};border-radius:30px;box-shadow:12px 12px 0 {NAVY};padding:48px 48px 52px;transform:rotate(-1.4deg)}}
    .sticker p{{margin:0;font-size:{qfs}px;line-height:1.08;font-weight:800;letter-spacing:-2px}}
    .cta{{background:{NAVY};color:#fff}}
    """
    inner = f"""
    <div class='top'><span class='logo'>SPYRALE</span><span class='tag'>Défi · {e['niveau']}</span></div>
    <div><span class='hand' style='font-size:60px;color:{NAVY}'>{m(e['chapitre'])}</span></div>
    <div class='sticker'><p>{m(q)}</p></div>
    <div><span class='hand' style='font-size:66px'>Ta réponse en commentaire.</span>
      <div style='font-size:28px;font-weight:600;margin-top:8px'>On te dit si c'est bon.</div></div>
    <div class='bot'><span class='site' style='opacity:.8;color:{NAVY}'>{SITE}</span><span class='cta'>Teste gratuitement →</span></div>"""
    return page("", style, inner)


def tpl_astuce(e, design):
    rfs = 52 if len(e["regle"]) <= 90 else 44
    ex = "".join(f"<div>{m(l)}</div>" for l in e["exemple"])
    avatar = f"<img src='file://{CHLOE}' style='width:120px;height:120px;border-radius:50%;object-fit:cover;object-position:50% 20%;border:3px solid {NAVY}'>" if CHLOE.exists() else ""
    style = f"""
    .page{{padding:52px 64px 44px 96px;color:{NAVY}}}
    .tag{{background:{ORANGE};color:#fff}}
    h1{{margin:4px 0 0;font-size:70px;line-height:1;font-weight:800;letter-spacing:-2.5px}}
    .rule{{font-size:{rfs}px;line-height:1.1;color:{BLUE};margin:0}}
    .board{{background:{NAVY};color:#fff;border-radius:24px;border:4px solid {NAVY};box-shadow:10px 10px 0 {ORANGE};padding:30px 38px;font-family:'Caveat',cursive;font-weight:700;font-size:50px;line-height:1.25}}
    .board small{{display:block;font-family:'Bricolage Grotesque',sans-serif;font-size:20px;letter-spacing:3px;text-transform:uppercase;color:{LIGHT};margin-bottom:6px;font-weight:800}}
    .note{{background:#FFE9E3;border:3px solid {ORANGE};border-radius:18px;padding:20px 28px;font-size:30px;line-height:1.2;font-weight:600;transform:rotate(-.8deg)}}
    .note b{{color:{ORANGE};font-weight:800;text-transform:uppercase;letter-spacing:2px;font-size:22px;display:block;margin-bottom:4px}}
    .cta{{background:{BLUE};color:#fff;border:2px solid {NAVY};box-shadow:0 6px 0 {NAVY}}}
    """
    inner = f"""
    <div class='top'><span class='logo'>SPYRALE</span><span class='tag'>À retenir · {e['niveau']}</span></div>
    <div><span class='hand' style='font-size:54px;color:{ORANGE}'>{m(e['chapitre'])}</span><h1>{m(e['titre'])}</h1></div>
    <p class='rule ser'>{m(e['regle'])}</p>
    <div class='board'><small>Exemple</small>{ex}</div>
    <div class='note'><b>Le piège</b>{m(e['piege'])}</div>
    <div class='bot'><div style='display:flex;align-items:center;gap:18px'>{avatar}<span class='hand' style='font-size:40px;color:{ORANGE};max-width:330px'>Chloé t'explique à voix haute</span></div><span class='cta'>Teste gratuitement →</span></div>
    <div class='site'>{SITE}</div>"""
    return page("paper", style, inner)


TEMPLATES = {"erreur": tpl_erreur, "qcm": tpl_qcm, "probleme": tpl_probleme, "astuce": tpl_astuce}


def render(e, design, out_jpg):
    BUILD.mkdir(exist_ok=True)
    html_path = BUILD / f"{e['id']}-{design}.html"
    png = BUILD / f"{e['id']}-{design}.png"
    html_path.write_text(TEMPLATES[e["type"]](e, design), encoding="utf-8")
    subprocess.run(["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                    "--force-device-scale-factor=1", f"--window-size={W},{H}", "--allow-file-access-from-files",
                    "--virtual-time-budget=4000", f"--screenshot={png}", f"file://{html_path}"],
                   check=True, capture_output=True, timeout=120)
    im = Image.open(png).convert("RGB").crop((0, 0, W, H))
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_jpg, "JPEG", quality=90, optimize=True)
    assert out_jpg.stat().st_size < 8_000_000
    return out_jpg


# ------------------------------------------------------------------ légende
def caption(e, idx):
    t = e["type"]
    closer = CLOSERS[idx % len(CLOSERS)]
    if t == "erreur":
        unit = "lignes" if not e.get("enonce") else "lignes"
        body = (f"{e['intro']}\n\nSur les {len(e['lines'])} {unit} de l'image, une seule est fausse. Laquelle ?\n"
                f"Écris ta réponse en commentaire, on te dit si c'est bon.\n\nPetit indice : {e['indice']}")
    elif t == "qcm":
        body = (f"{e['intro']}\n\nA, B, C ou D ? Écris ta réponse en commentaire, on te dit si c'est bon.\n\n"
                f"Petit indice : {e['indice']}")
    elif t == "probleme":
        body = (f"{e['intro']}\n\nEssaie de le résoudre, puis écris ta réponse en commentaire. On te dit si c'est bon.\n\n"
                f"Petit coup de pouce : {e['indice']}")
    else:
        body = (f"{e['intro']}\n\n{e['regle']}\n\nL'exemple et le piège à éviter sont dans l'image. "
                f"Enregistre le post pour le retrouver avant ton prochain contrôle, et pose ta question en commentaire si quelque chose n'est pas clair.")
    return f"{body}\n\n{closer}"


def alt_text(e):
    base = {"erreur": "Défi : une seule ligne est fausse parmi " + " ; ".join(e.get("lines", [])),
            "qcm": "QCM : " + e.get("question", "") + " " + " ; ".join(e.get("options", [])),
            "probleme": "Défi : " + e.get("question", ""),
            "astuce": "À retenir : " + e.get("titre", "") + ". " + e.get("regle", "")}[e["type"]]
    return f"SPYRALE, maths {e['niveau']}. {base}"


# ------------------------------------------------------------------ journal
def load_posted():
    return json.loads(POSTED.read_text()) if POSTED.exists() else []


def save_posted(p):
    POSTED.write_text(json.dumps(p, ensure_ascii=False, indent=2) + "\n")


def cmd_verify(_):
    bank = json.loads(BANK.read_text())
    bad = 0
    ids = set()
    for e in bank:
        assert e["id"] not in ids, f"id dupliqué {e['id']}"
        ids.add(e["id"])
        err = verify(e)
        print(("OK   " if not err else "ECHEC"), e["id"], err or "")
        bad += bool(err)
    print(f"{len(bank)} entrées, {bad} échec(s)")
    return 1 if bad else 0


def cmd_next(a):
    d = datetime.date.fromisoformat(a.date) if a.date else datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=1))).date()
    if d.weekday() > 4:
        print("WEEKEND: pas de publication", file=sys.stderr)
        return 4
    typ, design = PLAN[d.weekday()]
    bank = json.loads(BANK.read_text())
    posted = load_posted()
    done = {p["id"] for p in posted}
    # privilégie le type du jour ; à défaut, un autre type pour ne jamais sauter un jour
    order = [typ] + [t for t in ("erreur", "astuce", "qcm", "probleme") if t != typ]
    for t in order:
        pool = [e for e in bank if e["type"] == t and e["id"] not in done]
        for e in pool:
            err = verify(e)
            if err:
                print(f"SKIP {e['id']} (vérification échouée : {err})", file=sys.stderr)
                continue
            dsg = design if t == typ else {"erreur": "cream", "astuce": "card", "qcm": "blue", "probleme": "orange"}[t]
            fname = f"{d.isoformat()}-{e['id']}.jpg"
            render(e, dsg, OUT / fname)
            info = {"id": e["id"], "type": t, "design": dsg, "date": d.isoformat(), "niveau": e["niveau"],
                    "file": f"instagram/{fname}", "image_url": RAW.format(fname),
                    "caption": caption(e, len(posted)), "alt_text": alt_text(e),
                    "correction": e.get("correction") or e.get("reponse"),
                    "fallback_type": t != typ}
            (BUILD / "next.json").write_text(json.dumps(info, ensure_ascii=False, indent=2))
            print(json.dumps(info, ensure_ascii=False, indent=2))
            return 0
    print("BANK_EMPTY: plus aucun défi vérifié disponible", file=sys.stderr)
    return 3


def cmd_mark(a):
    info = json.loads((BUILD / "next.json").read_text()) if (BUILD / "next.json").exists() else {}
    p = load_posted()
    p.append({"id": a.id, "date": a.date or info.get("date") or datetime.date.today().isoformat(),
              "media_id": a.media_id, "niveau": info.get("niveau"), "type": info.get("type"),
              "correction": info.get("correction")})
    save_posted(p)
    print(f"{len(p)} publication(s) enregistrée(s)")
    return 0


def cmd_preview(_):
    bank = {e["id"]: e for e in json.loads(BANK.read_text())}
    samples = [("e-racines-3e", "cream"), ("e-developper-4e", "night"), ("q-puissances10-3e", "blue"),
               ("p-cube-3e", "orange"), ("a-pythagore-3e", "card"), ("q-proba-3e", "blue")]
    for i, d in samples:
        p = render(bank[i], d, BUILD / f"preview-{i}-{d}.jpg")
        print(p)
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verify").set_defaults(f=cmd_verify)
    n = sub.add_parser("next"); n.add_argument("--date"); n.set_defaults(f=cmd_next)
    mk = sub.add_parser("mark"); mk.add_argument("id"); mk.add_argument("media_id"); mk.add_argument("--date"); mk.set_defaults(f=cmd_mark)
    sub.add_parser("preview").set_defaults(f=cmd_preview)
    a = ap.parse_args()
    sys.exit(a.f(a))


if __name__ == "__main__":
    main()
