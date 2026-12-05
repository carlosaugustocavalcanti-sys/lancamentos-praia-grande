"""Lê os empreendimentos publicados nos sites das construtoras e grava dados/construtoras.json.

Hoje: Arco-Íris-Mar (arcoirismar.com.br). O gerar.py usa estes dados para completar fotos e
descrição de prédios que já estão no site e para criar o card dos que ainda não estão.
"""
import html
import io
import json
import os
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from PIL import Image, ImageOps

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/537.36 Chrome/131 Safari/537.36"}
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
         "outubro", "novembro", "dezembro"]


def baixar(url, binario=False):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        d = r.read()
    return d if binario else d.decode("utf-8", "replace")


def linhas(pagina):
    b = re.sub(r"<script.*?</script>|<style.*?</style>|<svg.*?</svg>", "", pagina, flags=re.S)
    return [l.strip() for l in html.unescape(re.sub(r"<[^>]+>", "\n", b)).split("\n") if l.strip()]


def preco(txt):
    m = re.search(r"R\$\s*([\d.,]+)\s*(mil|mi)?", txt or "")
    if not m:
        return None
    n = float(m.group(1).replace(".", "").replace(",", "."))
    return round(n * (1000 if m.group(2) == "mil" else 1_000_000 if m.group(2) == "mi" else 1))


def arco_iris():
    base = "https://arcoirismar.com.br"
    mapa = baixar(base + "/sitemap.xml")
    urls = re.findall(r"<loc>(https://arcoirismar\.com\.br/empreendimentos/[^<]+)</loc>", mapa)
    itens = []
    for url in urls:
        try:
            pg = baixar(url)
        except Exception as e:
            print(f"  {url}: {e}", file=sys.stderr)
            continue
        L = linhas(pg)
        i = L.index("Sobre o empreendimento")
        topo = L[:i]
        nome = topo[-2]
        bairro = topo[-1].split(",")[0].strip()
        bloco = L[i + 1:L.index("Para clientes: fale com a gente", i)] if "Para clientes: fale com a gente" in L else L[i + 1:i + 30]
        campos = {}
        k = bloco.index("Situação") if "Situação" in bloco else len(bloco)
        textos = bloco[:k]
        for x in range(k, len(bloco) - 1, 2):
            campos[bloco[x]] = bloco[x + 1]
        endereco = next((t for t in textos if re.search(r",\s*\d", t) and "Praia Grande" in t), None)
        descricao = max(textos, key=len) if textos else ""
        fotos = []
        for u in re.findall(r"https://[a-z0-9]+\.supabase\.co/storage/v1/object/public/empreendimentos/[^\"\\ &]+?\.(?:jpe?g|png|webp)", pg):
            if u not in fotos:
                fotos.append(u)
        slug = url.rstrip("/").rsplit("/", 1)[-1]
        ent = campos.get("Entrega prevista")
        ent_iso = None
        if ent:
            m = re.match(r"(\w+) de (\d{4})", ent)
            if m and m.group(1).lower() in MESES:
                ent_iso = f"{m.group(2)}-{MESES.index(m.group(1).lower()) + 1:02d}-01"
        itens.append({
            "fonte": "Arco-Íris-Mar", "construtora": "Arco-Íris-Mar", "slug": "a-" + slug, "url_origem": url,
            "nome": nome, "bairro": bairro, "fase": campos.get("Situação", "Em obras"),
            "entrega_txt": ent, "entrega_iso": ent_iso, "area": campos.get("Área privativa"),
            "suites": campos.get("Suítes"), "vagas": campos.get("Vagas"),
            "disponiveis": campos.get("Disponíveis"), "a_partir": preco(campos.get("a partir de")),
            "endereco": endereco.replace(", Praia Grande", "") if endereco else None,
            "titulo_sobre": textos[0] if textos else None, "descricao": descricao, "fotos_origem": fotos,
        })
    return itens


def salvar_foto(url, destino):
    if os.path.exists(destino):
        return True
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(baixar(url, binario=True)))).convert("RGB")
        if im.width > 1600:
            im = im.resize((1600, round(im.height * 1600 / im.width)), Image.LANCZOS)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        im.save(destino, "JPEG", quality=80, optimize=True, progressive=True)
        return True
    except Exception as e:
        print(f"  foto falhou {url}: {e}", file=sys.stderr)
        return False


def main():
    arq = os.path.join(RAIZ, "dados", "construtoras.json")
    try:
        itens = arco_iris()
    except Exception as e:
        print(f"Arco-Íris-Mar fora do ar ({e}); mantenho os dados anteriores.", file=sys.stderr)
        return
    if not itens:
        print("Nenhum empreendimento lido; mantenho os dados anteriores.", file=sys.stderr)
        return
    tarefas = []
    for it in itens:
        it["fotos"] = [f"fotos/construtoras/{it['slug']}/{n:02d}.jpg" for n in range(1, len(it["fotos_origem"]) + 1)]
        tarefas += list(zip(it["fotos_origem"], [os.path.join(RAIZ, f) for f in it["fotos"]]))
    with ThreadPoolExecutor(8) as ex:
        ok = list(ex.map(lambda t: salvar_foto(*t), tarefas))
    falhas = {os.path.relpath(t[1], RAIZ) for t, o in zip(tarefas, ok) if not o}
    for it in itens:
        it["fotos"] = [f for f in it["fotos"] if f not in falhas]
    with open(arq, "w", encoding="utf-8") as f:
        json.dump({"conferido_em": datetime.now(timezone.utc).isoformat(timespec="seconds"), "lancamentos": itens},
                  f, ensure_ascii=False, indent=1)
    print(f"construtoras: {len(itens)} empreendimentos da Arco-Íris-Mar, {len(tarefas) - len(falhas)} fotos")


if __name__ == "__main__":
    main()
