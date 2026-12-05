"""Lê as fichas de lançamentos publicadas em murraylancamentos.com.br e grava
dados/lancamentos.json + fotos/<slug>/NN.jpg.

Uso: python scripts/extrair.py
Depende só de Pillow (para reduzir as fotos).
"""
import html
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from PIL import Image, ImageOps

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIGEM = "https://murraylancamentos.com.br"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 Chrome/131 Safari/537.36"}
LARGURA_MAX = 1600

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro"]


def baixar(url, binario=False):
    partes = urllib.parse.urlsplit(url)
    url = urllib.parse.urlunsplit(partes._replace(path=urllib.parse.quote(partes.path)))
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        dados = r.read()
    return dados if binario else dados.decode("utf-8", "replace")


def linhas_de_texto(pagina):
    corpo = re.search(r"<body.*", pagina, re.S).group(0)
    corpo = re.sub(r"<script.*?</script>|<style.*?</style>|<svg.*?</svg>", "", corpo, flags=re.S)
    texto = html.unescape(re.sub(r"<[^>]+>", "\n", corpo))
    return [l.strip() for l in texto.split("\n") if l.strip()]


def numero(txt):
    """'R$ 33.300' -> 33300; '25 × R$ 634' -> (25, 634)."""
    if txt is None:
        return None
    m = re.match(r"(\d+)\s*×\s*R\$\s*([\d.]+)", txt)
    if m:
        return {"qtd": int(m.group(1)), "valor": int(m.group(2).replace(".", ""))}
    m = re.search(r"R\$\s*([\d.]+)", txt)
    return int(m.group(1).replace(".", "")) if m else None


def secao(L, inicio, fim):
    try:
        i = L.index(inicio)
    except ValueError:
        return []
    try:
        j = L.index(fim, i + 1)
    except ValueError:
        j = len(L)
    return L[i + 1:j]


CAMPOS_FICHA = ["Dormitórios", "Área privativa", "Vagas", "Entrega prevista", "Distância do mar",
                "Registro de incorporação"]
CAMPOS_VALOR = ["Entrada", "Mensais", "Anuais", "Semestrais", "Intermediárias", "Chaves",
                "Saldo bancário", "Preço total anunciado", "Renda familiar necessária"]


def extrair(slug, pagina):
    L = linhas_de_texto(pagina)
    ld = {}
    for bloco in re.findall(r'<script type="application/ld\+json" class="rank-math-schema">(.*?)</script>', pagina, re.S):
        for n in json.loads(bloco).get("@graph", []):
            t = n.get("@type")
            ld[t if isinstance(t, str) else ",".join(t)] = n
    emp = ld.get("ApartmentComplex", {})
    oferta = ld.get("Offer", {})
    listing = ld.get("RealEstateListing", {})

    i = L.index("›")
    j = L.index("Tenho interesse", i)
    topo = L[i + 1:j]
    d = {"slug": slug, "url_origem": f"{ORIGEM}/imoveis/{slug}/"}
    d["fase"] = topo[0]
    d["chamada"] = topo[1]               # "Aviação · 50 m do mar"
    d["nome"] = topo[2]
    d["subtitulo"] = topo[3]
    d["local"] = topo[4]                 # "Aviação, Praia Grande - SP · CEP ..."
    d["bairro"] = (emp.get("containedInPlace") or {}).get("name") or topo[1].split("·")[0].strip()
    ficha, valores = {}, {}
    k = 5
    while k < len(topo) - 1:
        rot, val = topo[k], topo[k + 1]
        if rot in CAMPOS_FICHA:
            ficha[rot] = val; k += 2
        elif rot in CAMPOS_VALOR:
            valores[rot] = val; k += 2
        elif rot.startswith("Valores atualizados em"):
            d["valores_atualizados_em"] = rot.replace("Valores atualizados em", "").strip(); k += 1
        else:
            k += 1
    d["ficha"] = ficha
    d["valores_texto"] = valores
    d["valores"] = {k2: numero(v) for k2, v in valores.items()}

    end = emp.get("address", {})
    d["endereco"] = end.get("streetAddress")
    d["cep"] = end.get("postalCode")
    geo = emp.get("geo") or {}
    d["geo"] = {"lat": float(geo["latitude"]), "lng": float(geo["longitude"])} if geo.get("latitude") else None
    d["preco_total"] = int(oferta["price"]) if oferta.get("price") else None
    d["publicado_em"] = listing.get("datePosted")
    for p in emp.get("additionalProperty", []):
        if p.get("name") == "Previsão de entrega":
            d["entrega_iso"] = p.get("value")

    # Tipologias
    tip = secao(L, "Tipologias disponíveis", "CONDIÇÕES DE PAGAMENTO")
    linhas = []
    if tip[:3] == ["Tipologia", "Área privativa", "Vagas"]:
        resto = tip[3:]
        while len(resto) >= 3 and not resto[0].startswith("As plantas") and not resto[0].startswith("Receber"):
            linhas.append({"tipologia": resto[0], "area": resto[1], "vagas": resto[2]})
            resto = resto[3:]
    d["tipologias"] = linhas

    # Fluxo de pagamento (etapas numeradas)
    fl = secao(L, "Como o pagamento é dividido", "LAZER E DIFERENCIAIS")
    etapas, notas = [], []
    k = 1 if fl and fl[0].startswith("Fluxo publicado") else 0
    while k < len(fl):
        if fl[k].isdigit() and k + 3 < len(fl):
            et = {"quando": fl[k + 1], "titulo": fl[k + 2], "valor": fl[k + 3]}
            if k + 4 < len(fl) and not fl[k + 4].isdigit() and not fl[k + 4].startswith("A soma"):
                et["detalhe"] = fl[k + 4]; k += 5
            else:
                k += 4
            etapas.append(et)
        else:
            if not fl[k].startswith("A soma das parcelas"):
                notas.append(fl[k])
            k += 1
    # nota solta logo após a última etapa (ex.: "Financiamento direto com a construtora.")
    d["fluxo"] = etapas
    d["fluxo_notas"] = notas
    d["financiamento_direto"] = any("Financiamento direto" in x for x in notas)

    # Diferenciais (pares título/descrição)
    dif = secao(L, "O que o empreendimento oferece", "SIMULADOR")
    d["diferenciais"] = [{"titulo": dif[x], "texto": dif[x + 1]} for x in range(0, len(dif) - 1, 2)]

    # Localização
    loc = secao(L, "LOCALIZAÇÃO E ENTORNO", "Explorar a partir de")
    d["entorno"] = [x for x in loc[1:] if not x.startswith("No bairro")] if loc else []

    # Perguntas frequentes (do JSON-LD), sem citar a imobiliária de origem
    faq = []
    for bloco in re.findall(r'<script type="application/ld\+json">(.*?)</script>', pagina, re.S):
        try:
            j2 = json.loads(bloco)
        except Exception:
            continue
        if j2.get("@type") == "FAQPage":
            for q in j2["mainEntity"]:
                pergunta, resp = q["name"], q["acceptedAnswer"]["text"]
                if "Quem vende" in pergunta:
                    continue
                resp = re.sub(r"\s*(peça a tabela atualizada|Peça as plantas de cada tipologia|confirme com um especialista)[^.]*\.", "", resp)
                resp = resp.replace(" à Murray", "").replace(" com a Murray", " com o Carlos").strip()
                resp = re.sub(r"\bMurray\b", "o Carlos", resp)
                faq.append({"pergunta": pergunta, "resposta": resp})
    d["faq"] = faq

    # Fotos: capa do topo + galeria do JSON-LD
    fotos = []
    capa = re.search(r'<img src="([^"]+)" alt="[^"]*" loading="eager">', pagina)
    if capa:
        fotos.append(capa.group(1))
    for u in emp.get("image", []):
        if u not in fotos:
            fotos.append(u)
    sem_tamanho = lambda u: re.sub(r"-\d+x\d+(?=\.\w+$)", "", u)
    vistos, unicas = set(), []
    for u in fotos:
        chave = sem_tamanho(u).replace("-scaled", "")
        if chave not in vistos:
            vistos.add(chave); unicas.append(sem_tamanho(u))
    d["fotos_origem"] = unicas
    return d


def salvar_foto(url, destino):
    if os.path.exists(destino):
        return destino
    try:
        bruto = baixar(url, binario=True)
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(bruto))).convert("RGB")
        if im.width > LARGURA_MAX:
            im = im.resize((LARGURA_MAX, round(im.height * LARGURA_MAX / im.width)), Image.LANCZOS)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        im.save(destino, "JPEG", quality=80, optimize=True, progressive=True)
        return destino
    except Exception as e:
        print(f"  foto falhou {url}: {e}", file=sys.stderr)
        return None


def main():
    mapa = baixar(f"{ORIGEM}/imoveis-sitemap.xml")
    slugs = re.findall(r"<loc>https://murraylancamentos\.com\.br/imoveis/([^/<]+)/</loc>", mapa)
    print(f"{len(slugs)} lançamentos no sitemap")

    def um(slug):
        try:
            return extrair(slug, baixar(f"{ORIGEM}/imoveis/{slug}/"))
        except Exception as e:
            print(f"  {slug}: falhou ({e})", file=sys.stderr)
            return None

    with ThreadPoolExecutor(8) as ex:
        itens = [x for x in ex.map(um, slugs) if x]

    # Vitrine: ordem de destaque e selo "Financiamento direto" vêm da lista /imoveis/
    vitrine = baixar(f"{ORIGEM}/imoveis/")
    ordem = []
    for m in re.finditer(r'href="https://murraylancamentos\.com\.br/imoveis/([^/"]+)/"', vitrine):
        if m.group(1) in slugs and m.group(1) not in ordem:
            ordem.append(m.group(1))
    L = linhas_de_texto(vitrine)
    cartoes, atual = [], []
    for l in L[L.index("Escolha seu empreendimento"):]:
        atual.append(l)
        if l == "Ver detalhes":
            cartoes.append(atual); atual = []
    for it in itens:
        it["ordem"] = ordem.index(it["slug"]) if it["slug"] in ordem else 999
        if it["slug"] in ordem and len(cartoes) == len(ordem):
            c = cartoes[ordem.index(it["slug"])]
            it["financiamento_direto"] = "Financiamento direto" in c
        it["financiamento_direto"] = it.get("financiamento_direto") or any(
            "inanciamento direto" in x["titulo"] for x in it["diferenciais"])
    if len(itens) < max(5, len(slugs) * 0.8):
        sys.exit("Poucas fichas lidas; não vou sobrescrever os dados.")

    tarefas = []
    for it in itens:
        it["fotos"] = []
        for n, u in enumerate(it["fotos_origem"], 1):
            rel = f"fotos/{it['slug']}/{n:02d}.jpg"
            it["fotos"].append(rel)
            tarefas.append((u, os.path.join(RAIZ, rel)))
    # fotos que mudaram de endereço: refaz a pasta se a lista de origem mudou
    antigo = {}
    arq = os.path.join(RAIZ, "dados", "lancamentos.json")
    if os.path.exists(arq):
        antigo = {x["slug"]: x.get("fotos_origem") for x in json.load(open(arq))["lancamentos"]}
    for it in itens:
        if antigo.get(it["slug"]) not in (None, it["fotos_origem"]):
            pasta = os.path.join(RAIZ, "fotos", it["slug"])
            for f in os.listdir(pasta) if os.path.isdir(pasta) else []:
                os.remove(os.path.join(pasta, f))
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda t: salvar_foto(*t), tarefas))
    ok = {os.path.relpath(r, RAIZ) for r in res if r}
    for it in itens:
        it["fotos"] = [f for f in it["fotos"] if f in ok]
    # apaga pastas de lançamentos que saíram do site
    pasta_fotos = os.path.join(RAIZ, "fotos")
    ativos = {it["slug"] for it in itens}
    for p in os.listdir(pasta_fotos) if os.path.isdir(pasta_fotos) else []:
        if p not in ativos and p not in ("painel", "construtoras", "onedrive"):
            for f in os.listdir(os.path.join(pasta_fotos, p)):
                os.remove(os.path.join(pasta_fotos, p, f))
            os.rmdir(os.path.join(pasta_fotos, p))

    saida = {"conferido_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "lancamentos": sorted(itens, key=lambda x: x["nome"])}
    os.makedirs(os.path.dirname(arq), exist_ok=True)
    with open(arq, "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, indent=1)
    print(f"{len(itens)} lançamentos gravados, {len(ok)} fotos")


if __name__ == "__main__":
    main()
