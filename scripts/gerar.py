"""Gera o site estático a partir de dados/lancamentos.json e config.json.

Saída: index.html, imoveis/<slug>/index.html, sitemap.xml
"""
import html
import json
import os
import re
import shutil
import urllib.parse
from datetime import datetime, timezone

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(RAIZ, "config.json"), encoding="utf-8"))
DADOS = json.load(open(os.path.join(RAIZ, "dados", "lancamentos.json"), encoding="utf-8"))
_painel = os.path.join(RAIZ, "dados", "painel.json")
_PJ = json.load(open(_painel, encoding="utf-8")) if os.path.exists(_painel) else {}
EXTRA = _PJ.get("lancamentos", [])
_od = os.path.join(RAIZ, "dados", "onedrive.json")
_OD = json.load(open(_od, encoding="utf-8")) if os.path.exists(_od) else {}
EXTRA = EXTRA + _OD.get("lancamentos", [])
for _it in DADOS["lancamentos"]:
    _it["unidades"] = _PJ.get("unidades_murray", {}).get(_it["slug"], [])
    _it["unidades_tabela"] = _PJ.get("tabela_murray", {}).get(_it["slug"])

import unicodedata


def norm(t):
    t = unicodedata.normalize("NFD", t.lower()).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-z0-9]", "", t).replace("residence", "")
    for pre in ("edificioresidencial", "edificio", "residencial", "res"):
        if t.startswith(pre):
            t = t[len(pre):]
    return t


def juntar_construtoras(itens):
    """Completa os prédios com os dados do site da construtora e cria os que faltam."""
    arq = os.path.join(RAIZ, "dados", "construtoras.json")
    if not os.path.exists(arq):
        return itens
    for c in json.load(open(arq, encoding="utf-8"))["lancamentos"]:
        n = norm(c["nome"])
        par = [x for x in itens if norm(x["nome"]) and (norm(x["nome"]) == n or norm(x["nome"]) in n or n in norm(x["nome"]))]
        if len(par) > 1:
            par = [x for x in par if x["bairro"] == c["bairro"]] or par[:1]
        if par:
            x = par[0]
            if not x["fotos"] and c["fotos"]:
                x["fotos"] = c["fotos"]
            x["sobre"], x["titulo_sobre"] = c["descricao"], c["titulo_sobre"]
            x["ficha"].setdefault("Construtora", c["construtora"])
            if not x.get("endereco") and c.get("endereco"):
                x["endereco"] = c["endereco"]
            continue
        dorm = re.search(r"(\d)\s*dormit", c["descricao"] or "")
        ficha = {"Dormitórios": f"{dorm.group(1)} dormitórios" if dorm else "Sob consulta",
                 "Área privativa": (c["area"] or "Sob consulta").replace(" m² a ", " a "),
                 "Suítes": c["suites"], "Vagas": (c["vagas"] + (" vaga" if c["vagas"] == "1" else " vagas")) if c["vagas"] else None,
                 "Entrega prevista": (c["entrega_txt"] or "Pronto").capitalize().replace(" de ", " / "),
                 "Construtora": c["construtora"], "Unidades disponíveis": (c["disponiveis"] or "").replace(" unidades", "").replace(" unidade", "")}
        ficha = {k: v for k, v in ficha.items() if v}
        vt = {"Preço total anunciado": reais(c["a_partir"])} if c["a_partir"] else {}
        itens.append({
            "slug": c["slug"], "origem": "construtora", "fase": c["fase"], "chamada": c["bairro"], "nome": c["nome"],
            "subtitulo": c["titulo_sobre"], "local": f"{c['bairro']}, Praia Grande - SP", "bairro": c["bairro"],
            "valores_atualizados_em": None, "ficha": ficha, "valores_texto": vt,
            "valores": {"Preço total anunciado": c["a_partir"]} if c["a_partir"] else {},
            "endereco": c["endereco"], "cep": None, "geo": None, "preco_total": c["a_partir"],
            "entrega_iso": c["entrega_iso"], "tipologias": [{"tipologia": ficha["Dormitórios"], "area": ficha["Área privativa"],
                                                             "vagas": ficha.get("Vagas", "Sob consulta")}],
            "fluxo": [], "fluxo_notas": ["Peça a tabela com o fluxo de pagamento de cada unidade."],
            "financiamento_direto": "direto com a construtora" in (c["descricao"] or "").lower(),
            "diferenciais": [], "entorno": [], "faq": [], "fotos": c["fotos"], "ordem": 450,
            "sobre": c["descricao"], "titulo_sobre": c["titulo_sobre"],
        })
    return itens


MESES_CURTOS = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
         "outubro", "novembro", "dezembro"]
e = lambda s: html.escape(str(s)) if s is not None else ""


def na(b):
    return ("no " if b in ("Canto do Forte", "Caiçara", "Ocian", "Solemar", "Jardim Real", "Jardim Imperador",
                          "Boqueirão", "Tupi", "Maracanã", "Centro") else "na ") + b


def reais(v):
    return "R$ " + f"{v:,.0f}".replace(",", ".") if isinstance(v, (int, float)) else ""


ITENS = sorted(juntar_construtoras(DADOS["lancamentos"] + EXTRA), key=lambda x: (x.get("ordem", 999), x["nome"]))


def pagamento(it):
    """Modalidades que o prédio aceita: {"direto", "banco"} (um, outro ou os dois)."""
    mod = str((it.get("card_predio") or {}).get("modalidade") or "").lower()
    notas = " ".join(it.get("fluxo_notas") or []).lower()
    vt, vv = it.get("valores_texto") or {}, it.get("valores") or {}
    m = set()
    if it.get("financiamento_direto") or "direto" in mod or "ambos" in mod:
        m.add("direto")
    if "banc" in mod or "ambos" in mod or "Saldo bancário" in vt or "banc" in notas or vv.get("Renda familiar necessária"):
        m.add("banco")
    if not m:
        # sem modalidade escrita: se as parcelas pagam quase todo o preço, o saldo é direto com a construtora
        mens, anu = vv.get("Mensais") or {}, vv.get("Anuais") or {}
        pago = (vv.get("Entrada") or 0) + (vv.get("Chaves") or 0) + mens.get("qtd", 0) * mens.get("valor", 0) + anu.get("qtd", 0) * anu.get("valor", 0)
        if it.get("preco_total") and pago >= 0.85 * it["preco_total"]:
            m.add("direto")
    return m


for _it in ITENS:
    _it["pagamento"] = pagamento(_it)
    _it["frente_mar"] = bool(re.search(r"castelo\s+branco", _it.get("endereco") or "", re.I))
    _dm = _it["ficha"].get("Distância do mar", "")
    if _it["frente_mar"]:
        _it["ficha"]["Distância do mar"] = "Frente mar (Av. Pres. Castelo Branco)"
    elif "frente" in _dm.lower():
        del _it["ficha"]["Distância do mar"]

    # coberturas à venda: marcadas pelo painel.py, ou pelo nome da unidade nas outras origens
    _us = _it.get("unidades") or []
    for _u in _us:
        if re.search(r"\bcob(ertura)?\b", f"{_u.get('unidade') or ''} {_u.get('tipologia') or ''}", re.I):
            _u["cobertura"] = True
    _it["coberturas"] = [_u for _u in _us if _u.get("cobertura")]

# books e fotos da pasta de lançamentos do OneDrive (scripts/onedrive.py)
for _it in ITENS:
    _o = _OD.get("predios", {}).get(_it["slug"])
    if not _o:
        continue
    _it["fotos"] = list(_it.get("fotos") or []) + [f for f in _o.get("fotos", []) if f not in (_it.get("fotos") or [])]
    if _o.get("book") and os.path.exists(os.path.join(RAIZ, _o["book"])):
        _it["book"] = _o["book"]
        _it["book_mb"] = max(1, round(os.path.getsize(os.path.join(RAIZ, _o["book"])) / 1e6))


def nome_curto(it):
    return re.sub(r"^Residencial\s+", "", it["nome"])


def dorms(it):
    return sorted({int(n) for n in re.findall(r"\d", it["ficha"].get("Dormitórios", ""))})


FRENTE_MAR = re.compile(r"castelo\s+branco", re.I)


def frente_mar(it):
    """Frente mar = endereço na Av. Presidente Castelo Branco ou em esquina com ela (regra do Carlos)."""
    return bool(FRENTE_MAR.search(it.get("endereco") or ""))


def distancia(it):
    if frente_mar(it):
        return 0
    t = it["ficha"].get("Distância do mar", "")
    if "frente" in t.lower():  # a origem chama de frente mar, mas não fica na Castelo Branco
        return 9999
    m = re.search(r"(\d[\d.]*)", t)
    return int(m.group(1).replace(".", "")) if m else 9999


def area_max(it):
    nums = [int(n) for n in re.findall(r"\d+", it["ficha"].get("Área privativa", ""))]
    return max(nums) if nums else 0


def entrega(it):
    iso = it.get("entrega_iso")
    if iso:
        a, m = iso[:4], int(iso[5:7])
        return f"{a}-{m:02d}", f"{MESES_CURTOS[m-1]} / {a}", f"{MESES[m-1]} de {a}"
    if it["fase"].startswith("Pronto"):
        return "2000-01", "Pronto", "pronto para morar"
    return "9999-12", it["ficha"].get("Entrega prevista", "A definir"), "a definir"


def mensal(it):
    v = it["valores"].get("Mensais")
    return v if isinstance(v, dict) else None


def wa(texto):
    num = re.sub(r"\D", "", CFG.get("whatsapp", ""))
    if num:
        if not num.startswith("55"):
            num = "55" + num
        return f"https://wa.me/{num}?text={urllib.parse.quote(texto)}"
    return f"https://ig.me/m/{CFG['instagram']}"


def telefone():
    n = re.sub(r"\D", "", CFG.get("whatsapp", ""))
    if len(n) == 11:
        return f"({n[:2]}) {n[2:7]}-{n[7:]}"
    if len(n) == 10:
        return f"({n[:2]}) {n[2:6]}-{n[6:]}"
    return n


def dist_txt(it):
    d = distancia(it)
    return "Frente mar" if d == 0 else (f"{d} m do mar" if d < 9999 else "")


def data_br(iso):
    dt = datetime.fromisoformat(iso).astimezone()
    return dt.strftime("%d/%m/%Y")


CONFERIDO = data_br(DADOS["conferido_em"])
BAIRROS = sorted({it["bairro"] for it in ITENS}, key=lambda b: (-sum(1 for x in ITENS if x["bairro"] == b), b))
ENTRADA_MIN = min(it["valores"].get("Entrada") or 10**9 for it in ITENS)
ANOS = sorted({entrega(it)[0][:4] for it in ITENS if entrega(it)[0] not in ("9999-12", "2000-01")})
FASES = [f for f in ("Lançamento", "Em obras", "Pronto para morar") if any(it["fase"] == f for it in ITENS)]


def local_txt(it):
    return " · ".join(x for x in (it["bairro"], dist_txt(it)) if x)


def cabeca(titulo, descricao, prefixo, canonical, imagem=None, extra=""):
    og_img = f'<meta property="og:image" content="{e(CFG["url_site"] + imagem)}">' if imagem else ""
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(titulo)}</title>
<meta name="description" content="{e(descricao)}">
<link rel="canonical" href="{e(CFG['url_site'] + canonical)}">
<meta property="og:title" content="{e(titulo)}">
<meta property="og:description" content="{e(descricao)}">
<meta property="og:type" content="website">
{og_img}
<link rel="icon" href="{prefixo}assets/icone.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@400;500;600;700;800;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{prefixo}assets/site.css">
{extra}
</head>
<body>
<a class="pular" href="#conteudo">Ir para o conteúdo</a>
<header class="topo">
  <div class="topo__in">
    <a class="assinatura" href="{prefixo}index.html">
      <strong>Carlos Cavalcanti</strong>
      <span>Lançamentos · {e(CFG['creci'])}</span>
    </a>
    <nav class="menu" aria-label="Principal">
      <a href="{prefixo}index.html#lancamentos">Lançamentos</a>
      <a href="{prefixo}index.html#bairros">Bairros</a>
      <a href="{prefixo}index.html#ideal">Imóvel ideal</a>
    </nav>
    <a class="botao botao--pequeno" href="{e(wa('Olá, Carlos! Quero ajuda para escolher um lançamento em Praia Grande.'))}" target="_blank" rel="noopener">Falar com o Carlos</a>
  </div>
</header>
<main id="conteudo">
"""


def rodape(prefixo):
    return f"""</main>
<footer class="rodape">
  <div class="rodape__in">
    <div>
      <p class="rodape__nome">Carlos Cavalcanti</p>
      <p class="rodape__linha">{e(CFG['creci'])} · @{e(CFG['instagram'])}{' · ' + e(telefone()) if telefone() else ''}</p>
      <p class="rodape__texto">Corretor em Praia Grande. Atendimento para lançamentos na planta, em obras e prontos, do primeiro contato à entrega das chaves.</p>
    </div>
    <div class="rodape__links">
      <a class="botao" href="{e(wa('Olá, Carlos! Quero ajuda para escolher um lançamento em Praia Grande.'))}" target="_blank" rel="noopener">Falar com o Carlos</a>
      <a href="https://www.instagram.com/{e(CFG['instagram'])}/" target="_blank" rel="noopener">Instagram @{e(CFG['instagram'])}</a>
      {f'<a href="{e(wa("Olá, Carlos! Vi o site de lançamentos e quero falar com você."))}" target="_blank" rel="noopener">WhatsApp {e(telefone())}</a>' if telefone() else ''}
    </div>
  </div>
  <p class="rodape__nota">Valores e condições conferidos em {CONFERIDO}, conforme tabelas publicadas. Sujeitos a alteração e à disponibilidade das unidades. Imagens ilustrativas: divulgação das construtoras.</p>
</footer>
{'<script src="' + prefixo + 'assets/card.js"></script>' if prefixo else ''}
<script src="{prefixo}assets/site.js"></script>
</body>
</html>
"""


def selo_pagamento(it):
    m = it.get("pagamento") or set()
    if m == {"direto", "banco"}:
        return '<span class="selo selo--amarelo">Direto ou bancário</span>'
    if "direto" in m:
        return '<span class="selo selo--amarelo">Financiamento direto</span>'
    if "banco" in m:
        return '<span class="selo selo--claro">Financiamento bancário</span>'
    return ""


def cartao(it, prefixo):
    ent = it["valores"].get("Entrada")
    m = mensal(it)
    chave, ent_curta, _ = entrega(it)
    foto = it["fotos"][0] if it["fotos"] else None
    selos = '<span class="selo">Em obras</span>' if it["fase"] == "Em obras" else f'<span class="selo">{e(it["fase"])}</span>'
    selos += selo_pagamento(it)
    specs = [it["ficha"].get("Dormitórios", "").replace("dormitórios", "dorms.").replace("dormitório", "dorm.")]
    if it["ficha"].get("Área privativa") and it["ficha"]["Área privativa"] != "Sob consulta":
        specs.append(it["ficha"]["Área privativa"])
    if it["ficha"].get("Vagas"):
        specs.append(it["ficha"]["Vagas"])
    attrs = {
        "bairro": it["bairro"], "dorms": ",".join(map(str, dorms(it))), "entrada": ent or it.get("preco_total") or 0,
        "mensal": m["valor"] if m else 0, "entrega": chave, "mar": distancia(it), "area": area_max(it),
        "pagamento": " ".join(sorted(it["pagamento"])), "frente": "1" if it["frente_mar"] else "0", "coberturas": len(it["coberturas"]), "ordem": it.get("ordem", 999),
        "renda": it["valores"].get("Renda familiar necessária") or 0, "nome": re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFD", it["nome"].lower()).encode("ascii", "ignore").decode()) + " " + norm(it["nome"]), "fase": it["fase"],
    }
    data = " ".join(f'data-{k}="{e(v)}"' for k, v in attrs.items())
    img = (f'<img src="{prefixo}{e(foto)}" alt="Fachada do {e(it["nome"])}" loading="lazy" width="800" height="600">'
           if foto else f'<div class="cartao__vazio"><span>{e(nome_curto(it))}</span></div>')
    selo = f'<span class="selo selo--escuro">{e(it["fase"])}</span>' + selo_pagamento(it)
    mens = f'<p class="cartao__mensal">+ {m["qtd"]} mensais de {reais(m["valor"])}</p>' if m else ""
    vt = it["valores_texto"]
    linhas = []
    for rot, nome_l in [("Entrada", "Entrada"), ("Mensais", "Mensais"), ("Anuais", "Anuais"), ("Semestrais", "Semestrais"),
                        ("Intermediárias", "Intermediárias"), ("Chaves", "Chaves"), ("Saldo bancário", "Saldo pelo banco")]:
        if vt.get(rot):
            linhas.append(f"<div><dt>{nome_l}</dt><dd>{e(vt[rot])}</dd></div>")
    if it["financiamento_direto"] and not vt.get("Saldo bancário"):
        linhas.append('<div><dt>Saldo</dt><dd>Direto com a construtora</dd></div>')
    total = f'<div class="cartao__total"><dt>Total</dt><dd>{e(vt["Preço total anunciado"])}</dd></div>' if vt.get("Preço total anunciado") else ""
    nc = len(it["coberturas"])
    cobs = f'<span>{nc} {"cobertura" if nc == 1 else "coberturas"} {"por" if nc == 1 else "a partir de"} {reais(min(u["valor"] for u in it["coberturas"]))}</span>' if nc else ""
    specs_html = "".join(f"<li>{e(s_)}</li>" for s_ in specs if s_)
    return f"""<article class="cartao" {data}>
  <a class="cartao__link" href="{prefixo}imoveis/{e(it['slug'])}/index.html">
    <div class="cartao__foto">{img}<div class="cartao__selos">{selo}</div></div>
    <div class="cartao__corpo">
      <p class="cartao__local">{e(local_txt(it))}</p>
      <h3 class="cartao__nome">{e(it['nome'])}</h3>
      <ul class="cartao__specs">{specs_html}</ul>
      <div class="cartao__preco">
        <div><p class="cartao__rot">{'Entrada' if ent else 'A partir de'}</p><p class="cartao__entrada">{reais(ent) if ent else reais(it.get('preco_total'))}</p>{mens}</div>
        <div class="cartao__entrega"><p class="cartao__rot">Entrega prevista</p><p>{e(ent_curta)}</p></div>
      </div>
      <dl class="cartao__fluxo" aria-label="Fluxo de pagamento">{''.join(linhas)}{total}</dl>
      {f'<p class="cartao__unid">{len(it["unidades"])} {"unidade disponível" if len(it["unidades"]) == 1 else "unidades disponíveis"}{cobs}</p>' if it.get("unidades") else ''}
      <span class="botao botao--largo cartao__ver">Ver detalhes</span>
    </div>
  </a>
</article>"""


def pagina_inicial():
    n = len(ITENS)
    n_direto = sum(1 for x in ITENS if "direto" in x["pagamento"])
    n_banco = sum(1 for x in ITENS if "banco" in x["pagamento"])
    frente = sum(1 for it in ITENS if distancia(it) == 0)
    n_cob = sum(1 for it in ITENS if it["coberturas"])
    op_bairro = "".join(f'<option value="{e(b)}">{e(b)}</option>' for b in sorted(BAIRROS))
    op_ano = "".join(f'<option value="{a}-12">{a}</option>' for a in ANOS)
    cartoes = "\n".join(cartao(it, "") for it in ITENS)
    op_nomes = "".join(f'<option value="{e(x)}">' for x in sorted({it["nome"] for it in ITENS}))
    op_fase = "".join(f'<option value="{e(f)}">{e(f)}</option>' for f in FASES)

    bairros_html = []
    for b in BAIRROS:
        grupo = [x for x in ITENS if x["bairro"] == b]
        emin = min(x["valores"].get("Entrada") or 10**9 for x in grupo)
        dmin = min(distancia(x) for x in grupo)
        dtxt = "Frente mar" if dmin == 0 else f"A partir de {dmin} m do mar"
        bairros_html.append(f"""<a class="bairro" href="#lancamentos" data-filtro-bairro="{e(b)}">
  <span class="etiqueta">{len(grupo)} {'lançamento' if len(grupo) == 1 else 'lançamentos'}</span>
  <h3>{e(b)}</h3>
  <dl><div><dt>Entrada a partir de</dt><dd>{reais(emin)}</dd></div><div><dt>Distância do mar</dt><dd>{e(dtxt)}</dd></div></dl>
  <span class="bairro__ver">Ver lançamentos do bairro →</span>
</a>""")

    ld = {"@context": "https://schema.org", "@type": "ItemList", "name": "Lançamentos em Praia Grande",
          "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": it["nome"],
                               "url": CFG["url_site"] + f"imoveis/{it['slug']}/"} for i, it in enumerate(ITENS)]}
    corpo = f"""
<section class="hero">
  <div class="hero__in">
    <p class="etiqueta etiqueta--clara">{n} lançamentos · {len(BAIRROS)} bairros · conferido em {CONFERIDO}</p>
    <h1>Lançamentos na planta em <mark>Praia Grande</mark></h1>
    <p class="hero__sub">Na planta, em obras e prontos para morar, com fluxo de pagamento completo e entrada a partir de {reais(ENTRADA_MIN)}. Filtre pelo que cabe no seu bolso.</p>
    <form class="busca" id="busca" role="search" aria-label="Filtrar lançamentos">
      <label class="busca__nome">Nome do empreendimento<input type="search" name="nome" list="nomes-emp" placeholder="Digite o nome, ex.: Vertis" autocomplete="off"></label>
      <label>Bairro<select name="bairro"><option value="">Todos</option>{op_bairro}</select></label>
      <label>Dormitórios<select name="dorms"><option value="">Qualquer</option><option value="1">1 dormitório</option><option value="2">2 dormitórios</option><option value="3">3 dormitórios</option></select></label>
      <label>Entrada até<select name="entrada"><option value="">Qualquer</option><option value="35000">R$ 35 mil</option><option value="50000">R$ 50 mil</option><option value="75000">R$ 75 mil</option><option value="100000">R$ 100 mil</option><option value="150000">R$ 150 mil</option></select></label>
      <label>Entrega até<select name="entrega"><option value="">Qualquer</option>{op_ano}</select></label>
      <button class="botao" type="submit">Ver lançamentos</button>
    </form>
    <datalist id="nomes-emp">{op_nomes}</datalist>
  </div>
</section>

<section class="numeros" aria-label="Resumo">
  <div><strong>{n}</strong><span>lançamentos à venda</span></div>
  <div><strong>{len(BAIRROS)}</strong><span>bairros de Praia Grande</span></div>
  <div><strong>{reais(ENTRADA_MIN)}</strong><span>entrada a partir de</span></div>
  <div><strong>{frente}</strong><span>opções frente mar</span></div>
</section>

<section class="secao" id="lancamentos">
  <div class="secao__cab">
    <p class="etiqueta">Todos os lançamentos</p>
    <h2>Escolha seu <mark>empreendimento</mark></h2>
  </div>
  <div class="filtros" id="filtros">
    <label class="filtros__nome">Nome do empreendimento<input type="search" name="nome" list="nomes-emp" placeholder="Digite o nome, ex.: Vertis" autocomplete="off"></label>
    <fieldset class="filtros__pagamento">
      <legend>Forma de pagamento</legend>
      <label class="pag"><input type="radio" name="pagamento" value="" checked><span>Todos <small>{n}</small></span></label>
      <label class="pag"><input type="radio" name="pagamento" value="direto"><span>Financiamento direto <small>{n_direto}</small></span></label>
      <label class="pag"><input type="radio" name="pagamento" value="banco"><span>Financiamento bancário <small>{n_banco}</small></span></label>
      <p class="filtros__ajuda">Direto: você paga as parcelas à construtora, sem banco. Bancário: entrada e parcelas na obra, e o saldo financiado pelo banco depois das chaves.</p>
    </fieldset>
    <fieldset class="filtros__pagamento">
      <legend>Localização</legend>
      <label class="pag"><input type="radio" name="mar" value="" checked><span>Qualquer lugar <small>{n}</small></span></label>
      <label class="pag"><input type="radio" name="mar" value="frente"><span>Frente mar <small>{frente}</small></span></label>
      <p class="filtros__ajuda">Frente mar: prédios na Av. Presidente Castelo Branco ou em esquina com ela.</p>
    </fieldset>
    <fieldset class="filtros__pagamento">
      <legend>Tipo de imóvel</legend>
      <label class="pag"><input type="radio" name="tipo" value="" checked><span>Todos <small>{n}</small></span></label>
      <label class="pag"><input type="radio" name="tipo" value="cobertura"><span>Cobertura <small>{n_cob}</small></span></label>
      <p class="filtros__ajuda">Cobertura: prédios com pelo menos uma cobertura à venda na tabela.</p>
    </fieldset>
    <label>Bairro<select name="bairro"><option value="">Todos</option>{op_bairro}</select></label>
    <label>Dormitórios<select name="dorms"><option value="">Qualquer</option><option value="1">1</option><option value="2">2</option><option value="3">3</option></select></label>
    <label>Entrada até<select name="entrada"><option value="">Qualquer</option><option value="35000">R$ 35 mil</option><option value="50000">R$ 50 mil</option><option value="75000">R$ 75 mil</option><option value="100000">R$ 100 mil</option><option value="150000">R$ 150 mil</option></select></label>
    <label>Entrega até<select name="entrega"><option value="">Qualquer</option>{op_ano}</select></label>
    <label>Fase<select name="fase"><option value="">Todas</option>{op_fase}</select></label>
    <label>Ordenar<select name="ordem"><option value="ordem">Destaques</option><option value="entrada">Menor entrada</option><option value="entrega">Entrega mais próxima</option><option value="mar">Mais perto do mar</option><option value="area">Maior área</option></select></label>
    <button type="button" class="limpar" id="limpar">Limpar filtros</button>
  </div>
  <p class="contagem" id="contagem" aria-live="polite">{n} empreendimentos</p>
  <div class="grade" id="grade">
{cartoes}
  </div>
  <div class="vazio" id="vazio" hidden>
    <p>Nenhum lançamento com esses filtros.</p>
    <button type="button" class="botao" id="limpar2">Limpar filtros</button>
  </div>
</section>

<section class="secao secao--gelo" id="bairros">
  <div class="secao__cab">
    <p class="etiqueta">Bairros</p>
    <h2>Escolha pelo <mark>bairro</mark></h2>
    <p class="secao__sub">Cada trecho da orla tem um perfil de preço e de distância do mar.</p>
  </div>
  <div class="bairros">
{''.join(bairros_html)}
  </div>
</section>

<section class="secao secao--preta" id="ideal">
  <div class="secao__cab">
    <p class="etiqueta etiqueta--amarela">Imóvel ideal</p>
    <h2>Qual lançamento <span class="amarelo">cabe no seu bolso?</span></h2>
    <p class="secao__sub">Conte quanto tem hoje e quanto pode pagar por mês. A conta usa os valores mínimos publicados de cada empreendimento.</p>
  </div>
  <form class="ideal" id="ideal-form">
    <label>Valor disponível para a entrada<span class="campo-r">R$<input name="entrada" inputmode="numeric" placeholder="50.000"></span></label>
    <label>Quanto pode pagar por mês<span class="campo-r">R$<input name="mensal" inputmode="numeric" placeholder="2.500"></span></label>
    <label>Renda familiar<span class="campo-r">R$<input name="renda" inputmode="numeric" placeholder="10.000"></span><small>Pode somar mais de uma pessoa</small></label>
    <fieldset><legend>Dormitórios</legend>
      <label class="opcao"><input type="radio" name="dorms" value="1">1</label>
      <label class="opcao"><input type="radio" name="dorms" value="2">2</label>
      <label class="opcao"><input type="radio" name="dorms" value="3">3</label>
      <label class="opcao"><input type="radio" name="dorms" value="" checked>Tanto faz</label>
    </fieldset>
    <fieldset><legend>O que pesa mais</legend>
      <label class="opcao"><input type="radio" name="prioridade" value="mar" checked>Perto do mar</label>
      <label class="opcao"><input type="radio" name="prioridade" value="entrada">Menor entrada</label>
      <label class="opcao"><input type="radio" name="prioridade" value="entrega">Entrega rápida</label>
      <label class="opcao"><input type="radio" name="prioridade" value="area">Mais espaço</label>
    </fieldset>
    <fieldset><legend>Financiamento</legend>
      <label class="opcao"><input type="radio" name="pagamento" value="" checked>Tanto faz</label>
      <label class="opcao"><input type="radio" name="pagamento" value="direto">Direto com a construtora</label>
      <label class="opcao"><input type="radio" name="pagamento" value="banco">Bancário</label>
    </fieldset>
    <button class="botao" type="submit">Mostrar os indicados</button>
  </form>
  <div class="ideal__res" id="ideal-res" aria-live="polite"></div>
  <p class="nota-clara">Indicação com base nos valores mínimos publicados. Condições podem ser negociadas com a construtora; o financiamento bancário depende de análise de crédito.</p>
</section>

<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
"""
    titulo = f"Lançamentos em Praia Grande: {n} empreendimentos com fluxo de pagamento | Carlos Cavalcanti"
    desc = f"{n} lançamentos na planta em Praia Grande, em {len(BAIRROS)} bairros, com fotos, fluxo de pagamento e entrada a partir de {reais(ENTRADA_MIN)}."
    foto = next((it["fotos"][0] for it in ITENS if it["fotos"]), None)
    return cabeca(titulo, desc, "", "", foto) + corpo + rodape("")


def secao_unidades(it):
    us = it.get("unidades") or []
    nome = it["nome"]
    if not us:
        if it.get("origem") == "construtora" and not it.get("ficha", {}).get("Unidades disponíveis"):
            return ""
        qtd = it.get("ficha", {}).get("Unidades disponíveis")
        txt = f"{qtd} unidades disponíveis. " if qtd else ""
        return f"""<section class="secao" id="unidades">
  <div class="secao__cab"><p class="etiqueta">Unidades disponíveis</p><h2>Escolha a <mark>unidade</mark></h2>
  <p class="secao__sub">{e(txt)}A tabela com andar, metragem e valor de cada unidade é enviada na hora pelo WhatsApp.</p></div>
  <a class="botao" href="{e(wa(f'Olá, Carlos! Quero a tabela de unidades disponíveis do {nome}.'))}" target="_blank" rel="noopener">Receber a tabela de unidades</a>
</section>"""
    tem = lambda k: any(u.get(k) for u in us)
    per = next((u["periodicas"][2] for u in us if u.get("periodicas")), "anuais")
    cols = [("predio", "Torre")] if tem("predio") else []
    cols += [("unidade", "Unidade")] + ([("andar", "Andar")] if tem("andar") else []) + [("tipologia", "Tipologia"), ("area", "Área")]
    cols += ([("vagas", "Vagas")] if tem("vagas") else []) + [("valor", "Valor")]
    cols += [("entrada", "Entrada")] if tem("entrada") else []
    cols += [("mensais", "Mensais")] if tem("mensais") else []
    cols += [("periodicas", per.capitalize())] if tem("periodicas") else []
    cols += [("unica", "Parcela única")] if tem("unica") else []
    cols += [("chaves", "Chaves")] if tem("chaves") else []
    cols += [("saldo", "Saldo")] if tem("saldo") else []

    def cel(u, k):
        v = u.get(k)
        if v in (None, "", []):
            return "–"
        if k == "area":
            return f"{v:.2f}".replace(".", ",") + " m²"
        if k in ("valor", "chaves", "saldo", "unica"):
            return reais(v)
        if k == "entrada":
            return reais(v) + (f" <small>em {u['entrada_qtd']}x</small>" if u.get("entrada_qtd") else "")
        if k in ("mensais", "periodicas"):
            return f"{v[0]} × {reais(v[1])}"
        if k == "andar":
            return f"{v}º"
        if k == "tipologia" and u.get("vista"):
            return f"{e(v)} <small>· {e(u['vista'])}</small>"
        return e(v)

    dms = sorted({u.get("dm") for u in us if u.get("dm")}, key=lambda x: (x != "k", x))
    rot_dm = lambda d: "Kitnet" if d == "k" else (f"{d} dorm." if d == "1" else f"{d} dorms.")
    chips = ""
    ncob = len(it["coberturas"])
    if len(dms) > 1 or 0 < ncob < len(us):
        chips = '<div class="unid__chips" role="group" aria-label="Filtrar unidades"><button type="button" class="chip ativo" data-dm="">Todas</button>' + "".join(
            f'<button type="button" class="chip" data-dm="{e(d)}">{rot_dm(d)} <span>{sum(1 for u in us if u.get("dm") == d)}</span></button>' for d in dms if len(dms) > 1) + (
            f'<button type="button" class="chip" data-dm="cobertura">Cobertura <span>{ncob}</span></button>' if ncob else "") + "</div>"
    linhas = []
    for i, u in enumerate(us):
        ref = f"unidade {u['unidade']}" if u.get("unidade") else u.get("tipologia", "")
        link = wa(f"Olá, Carlos! Tenho interesse na {ref} do {nome}" + (f" ({u['predio']})" if u.get("predio") else "") + f", de {reais(u['valor'])}.")
        tds = "".join(f'<td data-rot="{e(r)}"><span>{cel(u, k)}</span></td>' for k, r in cols)
        extra = ' class="extra"' if i >= 15 else ""
        linhas.append(f'<tr data-dm="{e(u.get("dm") or "")}"{" data-cobertura" if u.get("cobertura") else ""} data-valor="{u["valor"]}" data-entrada="{u.get("entrada") or u["valor"]}" data-andar="{u.get("andar") or 0}"{extra}>{tds}'
                      f'<td class="unid__acao"><button type="button" class="unid__card" data-i="{i}" data-wa="{e(link)}">Quero esta</button></td></tr>')
    cab = "".join(f"<th>{e(r)}</th>" for _, r in cols) + '<th><span class="sr">Ação</span></th>'
    mais = f'<button type="button" class="botao botao--claro unid__mais">Ver todas as {len(us)} unidades</button>' if len(us) > 15 else ""
    tab = f"Tabela de {it['unidades_tabela']}. " if it.get("unidades_tabela") else ""
    pc = dict(it.get("card_predio") or _PJ.get("card_murray", {}).get(it["slug"]) or {})
    pc.setdefault("bairro", it["bairro"])
    pc.setdefault("cidade", "Praia Grande")
    pc.setdefault("nome", it["nome"])
    if not pc.get("entrega") and it.get("entrega_iso"):
        pc["entrega"] = entrega(it)[1].replace(" / ", "/")
    if distancia(it) == 0:
        pc["frenteMar"] = True
    dados_card = {"predio": pc, "fotos": ["../../" + f for f in it["fotos"]], "unidades": [u.get("card") or {} for u in us],
                  "arquivo": re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFD", it["nome"].lower()).encode("ascii", "ignore").decode()).strip("-") or it["slug"]}
    json_card = json.dumps(dados_card, ensure_ascii=False).replace("</", "<\\/")
    return f"""<section class="secao" id="unidades">
  <div class="secao__cab"><p class="etiqueta">Unidades disponíveis</p><h2>{len(us)} {'unidade' if len(us) == 1 else 'unidades'} <mark>à venda</mark></h2>
  <p class="secao__sub">{e(tab)}Valores e fluxo de cada unidade conforme a tabela da construtora. Clique em “Quero esta” para montar o card da unidade com o fluxo de pagamento.</p></div>
  <div class="unid" data-total="{len(us)}">
    <div class="unid__barra">{chips}<label class="unid__ordem">Ordenar<select><option value="valor">Menor valor</option><option value="entrada">Menor entrada</option><option value="andar">Andar mais alto</option></select></label></div>
    <p class="unid__cont" aria-live="polite"></p>
    <div class="unid__rolagem"><table class="tabela tabela--unid"><thead><tr>{cab}</tr></thead><tbody>{''.join(linhas)}</tbody></table></div>
    {mais}
  </div>
  <p class="nota">Disponibilidade muda a cada venda; confirme a unidade antes de fechar. Saldo indicado como financiamento bancário, salvo quando o pagamento é direto com a construtora.</p>
</section>
<script type="application/json" id="dados-card">{json_card}</script>
<dialog class="card-dlg" id="card-dlg" aria-label="Card da unidade">
  <div class="card-dlg__in">
    <button type="button" class="card-dlg__fechar" aria-label="Fechar">×</button>
    <div class="card-dlg__previa"><p class="card-dlg__carregando">Montando o card…</p><img alt="Card da unidade com o fluxo de pagamento" hidden></div>
    <div class="card-dlg__lado">
      <p class="etiqueta">Card da unidade</p>
      <h2 class="card-dlg__tit"></h2>
      <p class="card-dlg__txt">Imagem no formato de story (1080 × 1920), com o fluxo de pagamento da unidade, para enviar ao cliente.</p>
      <button type="button" class="botao botao--largo card-dlg__compartilhar" hidden>Compartilhar card</button>
      <a class="botao botao--largo card-dlg__baixar" download>Baixar card (PNG)</a>
      <a class="botao botao--largo botao--claro card-dlg__wa" target="_blank" rel="noopener">Falar com o Carlos sobre esta unidade</a>
    </div>
  </div>
</dialog>"""


def pagina_imovel(it):
    p = "../../"
    nome, curto = it["nome"], nome_curto(it)
    chave, ent_curta, ent_longa = entrega(it)
    v, vt = it["valores"], it["valores_texto"]
    m = mensal(it)
    fotos = it["fotos"]

    galeria = ""
    if fotos:
        miniaturas = "".join(
            f'<button type="button" class="galeria__mini" data-i="{i}" aria-label="Ver foto {i+1} de {len(fotos)}"><img src="{p}{e(f)}" alt="" loading="lazy"></button>'
            for i, f in enumerate(fotos))
        galeria = f"""<div class="galeria" data-fotos='{e(json.dumps([p + f for f in fotos]))}'>
  <button type="button" class="galeria__principal" data-i="0" aria-label="Abrir fotos em tela cheia">
    <img src="{p}{e(fotos[0])}" alt="Fachada do {e(nome)}" width="1600" height="1000">
    <span class="galeria__qtd">Ver as {len(fotos)} fotos</span>
  </button>
  <div class="galeria__minis">{miniaturas}</div>
  <p class="credito">Imagens ilustrativas · divulgação da construtora</p>
</div>"""

    else:
        galeria = f'<div class="galeria galeria--vazia"><span>{e(nome_curto(it))}</span><p>Fotos e plantas sob pedido</p></div>'

    ficha = "".join(f"<div><dt>{e(k)}</dt><dd>{e(val)}</dd></div>" for k, val in it["ficha"].items())

    resumo_linhas = []
    for rot in ["Entrada", "Mensais", "Anuais", "Semestrais", "Intermediárias", "Chaves", "Saldo bancário"]:
        if rot in vt:
            resumo_linhas.append(f"<div><dt>{e(rot)}</dt><dd>{e(vt[rot])}</dd></div>")
    total = f'<div class="resumo__total"><dt>Preço total anunciado</dt><dd>{e(vt.get("Preço total anunciado", ""))}</dd></div>' if vt.get("Preço total anunciado") else ""
    renda = f'<p class="resumo__renda">Renda familiar indicada: <strong>{e(vt["Renda familiar necessária"])}</strong></p>' if vt.get("Renda familiar necessária") else ""
    msg = f"Olá, Carlos! Quero a tabela e as plantas do {nome} (Praia Grande)."

    com_preco = any(t.get("a_partir") for t in it["tipologias"])
    tip = "".join(f"<tr><td>{e(t['tipologia'])}</td><td>{e(t['area'])}</td><td>{e(t['vagas'])}</td>"
                  + (f"<td>{e(t.get('qtd', ''))}</td><td>{e(t.get('a_partir', ''))}</td>" if com_preco else "") + "</tr>"
                  for t in it["tipologias"])
    tip_cab = "<th>Tipologia</th><th>Área privativa</th><th>Vagas</th>" + ("<th>Disponíveis</th><th>A partir de</th>" if com_preco else "")

    etapas = []
    for n, et in enumerate(it["fluxo"], 1):
        etapas.append(f"""<li class="etapa">
  <span class="etapa__n">{n}</span>
  <div><p class="etapa__quando">{e(et['quando'])}</p><h3>{e(et['titulo'])}</h3><p class="etapa__valor">{e(et['valor'])}</p>{f'<p class="etapa__det">{e(et.get("detalhe"))}</p>' if et.get('detalhe') else ''}</div>
</li>""")
    notas = "".join(f'<p class="fluxo__nota">{e(x)}</p>' for x in it["fluxo_notas"])
    if it["financiamento_direto"] and not any("direto" in x for x in it["fluxo_notas"]):
        notas += '<p class="fluxo__nota">Financiamento direto com a construtora.</p>'

    dif = "".join(f'<li><h3>{e(d["titulo"])}</h3><p>{e(d["texto"])}</p></li>' for d in it["diferenciais"])
    entorno = "".join(f"<li>{e(x)}</li>" for x in it["entorno"])

    mapa = ""
    if it.get("geo"):
        lat, lng = it["geo"]["lat"], it["geo"]["lng"]
        bbox = f"{lng-0.006},{lat-0.004},{lng+0.006},{lat+0.004}"
        mapa = f"""<div class="mapa"><iframe title="Mapa do {e(nome)}" loading="lazy" src="https://www.openstreetmap.org/export/embed.html?bbox={bbox}&amp;layer=mapnik&amp;marker={lat},{lng}"></iframe></div>
<a class="link" href="https://www.google.com/maps/search/?api=1&amp;query={lat}%2C{lng}" target="_blank" rel="noopener">Abrir no Google Maps →</a>"""

    if not mapa and it.get("endereco"):
        q = urllib.parse.quote(f"{it['endereco']}, Praia Grande, SP")
        mapa = f"""<div class="mapa"><iframe title="Mapa do {e(nome)}" loading="lazy" src="https://maps.google.com/maps?q={q}&amp;output=embed"></iframe></div>
<a class="link" href="https://www.google.com/maps/search/?api=1&amp;query={q}" target="_blank" rel="noopener">Abrir no Google Maps →</a>"""

    outros = [x for x in ITENS if x["bairro"] == it["bairro"] and x["slug"] != it["slug"]][:3]
    if len(outros) < 3:
        outros += [x for x in ITENS if x["slug"] != it["slug"] and x not in outros][:3 - len(outros)]
    outros_html = "\n".join(cartao(x, p) for x in outros)

    faq = "".join(f'<details><summary>{e(q["pergunta"])}</summary><p>{e(q["resposta"])}</p></details>' for q in it["faq"])

    sim = {
        "entrada": v.get("Entrada") or 0,
        "mensal": m["valor"] if m else 0, "mensal_qtd": m["qtd"] if m else 0,
        "anual": (v.get("Anuais") or {}).get("valor", 0) if isinstance(v.get("Anuais"), dict) else 0,
        "anual_qtd": (v.get("Anuais") or {}).get("qtd", 0) if isinstance(v.get("Anuais"), dict) else 0,
        "chaves": v.get("Chaves") or 0, "saldo": v.get("Saldo bancário") or 0,
        "renda": v.get("Renda familiar necessária") or 0, "entrega": chave,
        "direto": it["financiamento_direto"],
    }

    ld = {"@context": "https://schema.org", "@type": "ApartmentComplex", "name": nome,
          "address": {"@type": "PostalAddress", "streetAddress": it.get("endereco"), "postalCode": it.get("cep"),
                      "addressLocality": "Praia Grande", "addressRegion": "SP", "addressCountry": "BR"},
          "image": [CFG["url_site"] + f for f in fotos]}
    if it.get("geo"):
        ld["geo"] = {"@type": "GeoCoordinates", "latitude": it["geo"]["lat"], "longitude": it["geo"]["lng"]}
    faq_ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q["pergunta"], "acceptedAnswer": {"@type": "Answer", "text": q["resposta"]}} for q in it["faq"]]}

    atual = f"Valores atualizados em {it['valores_atualizados_em']}" if it.get("valores_atualizados_em") else f"Conferido em {CONFERIDO}"
    unidades_html = secao_unidades(it)
    if it.get("book"):
        plantas_html = (f'<p class="nota">As plantas de cada final estão no book do prédio.</p>'
                        f'<a class="botao" href="{p}{e(it["book"])}" target="_blank" rel="noopener">Ver as plantas no book</a>')
    else:
        msg_pl = wa(f"Olá, Carlos! Quero as plantas do {nome}.")
        plantas_html = (f'<p class="nota">As plantas de cada unidade são enviadas junto com a tabela.</p>'
                        f'<a class="botao" href="{e(msg_pl)}" target="_blank" rel="noopener">Receber as plantas</a>')
    book_html = (f'<a class="botao botao--largo botao--claro" href="{p}{e(it["book"])}" target="_blank" rel="noopener">'
                 f'Ver o book do prédio <small>(PDF, {it["book_mb"]} MB)</small></a>') if it.get("book") else ""
    sobre = ""
    if it.get("sobre"):
        sobre = f"""<section class="secao secao--sobre"><div class="secao__cab"><p class="etiqueta">Sobre o empreendimento</p><h2>{e(it.get('titulo_sobre') or curto)}</h2></div><p class="sobre__texto">{e(it['sobre'])}</p></section>"""
    corpo = f"""
<nav class="trilha" aria-label="Você está em"><a href="{p}index.html">Lançamentos</a> / <a href="{p}index.html?bairro={urllib.parse.quote(it['bairro'])}#lancamentos">{e(it['bairro'])}</a> / <span>{e(curto)}</span></nav>

<section class="imovel">
  <div class="imovel__esq">
    {galeria}
  </div>
  <aside class="imovel__dir">
    <div class="selos-linha"><span class="selo selo--escuro">{e(it['fase'])}</span>{selo_pagamento(it)}</div>
    <p class="imovel__local">{e(local_txt(it))}</p>
    <h1>{e(nome)}</h1>
    <p class="imovel__end">{e(it.get('endereco') or '')}{' · ' if it.get('endereco') else ''}{e(it['local'])}</p>
    <dl class="ficha">{ficha}</dl>
    <div class="resumo">
      <p class="resumo__data">{e(atual)}</p>
      <dl>{''.join(resumo_linhas)}{total}</dl>
      {renda}
      <a class="botao botao--largo" href="{e(wa(msg))}" target="_blank" rel="noopener">Receber tabela e plantas</a>
      {book_html}
      {f'<a class="link" href="#unidades">Ver as {len(it["unidades"])} unidades disponíveis →</a><br>' if len(it.get("unidades") or []) > 1 else ''}
      <a class="link" href="#simulador">Simular se cabe no meu bolso →</a>
      <p class="nota">Valores da unidade de referência. Sujeitos a alteração e à disponibilidade.</p>
    </div>
  </aside>
</section>

{sobre}
{unidades_html}
<section class="secao" id="fluxo">
  <div class="secao__cab"><p class="etiqueta">Condições de pagamento</p><h2>Como o pagamento é <mark>dividido</mark></h2><p class="secao__sub">Da assinatura até depois da entrega das chaves.</p></div>
  <ol class="fluxo">{''.join(etapas)}</ol>
  {notas}
  <p class="nota">A soma das parcelas pode diferir do preço total por critérios comerciais, correção monetária (INCC) e arredondamentos. Confirme unidade, valores e disponibilidade antes de contratar.</p>
</section>

<section class="secao secao--gelo">
  <div class="duas">
    <div>
      <div class="secao__cab"><p class="etiqueta">Plantas</p><h2>Tipologias <mark>disponíveis</mark></h2></div>
      <table class="tabela"><thead><tr>{tip_cab}</tr></thead><tbody>{tip}</tbody></table>
      {plantas_html}
    </div>
    <div>
      <div class="secao__cab"><p class="etiqueta">Lazer e diferenciais</p><h2>O que o prédio <mark>oferece</mark></h2></div>
      <ul class="difs">{dif}</ul>
    </div>
  </div>
</section>

<section class="secao secao--preta" id="simulador">
  <div class="secao__cab"><p class="etiqueta etiqueta--amarela">Simulador</p><h2>Monte seu plano para o <span class="amarelo">{e(curto)}</span></h2><p class="secao__sub">Coloque seu orçamento e veja, etapa por etapa, o que já cabe e o que falta.</p></div>
  <div class="sim" data-sim='{e(json.dumps(sim))}'>
    <form class="sim__form">
      <label>Valor disponível hoje<span class="campo-r">R$<input name="hoje" inputmode="numeric" placeholder="0"></span><small>Vai para a entrada</small></label>
      <label>Quanto paga por mês<span class="campo-r">R$<input name="mes" inputmode="numeric" placeholder="0"></span><small>Durante a obra</small></label>
      <label>Renda familiar<span class="campo-r">R$<input name="renda" inputmode="numeric" placeholder="0"></span><small>Pode somar mais de uma pessoa</small></label>
      <label>FGTS disponível<span class="campo-r">R$<input name="fgts" inputmode="numeric" placeholder="0"></span><small>Opcional, ajuda nas chaves</small></label>
    </form>
    <ol class="sim__etapas"></ol>
    <div class="sim__fim"></div>
  </div>
  <a class="botao" href="{e(wa(f'Olá, Carlos! Simulei o {nome} e quero uma condição para o meu orçamento.'))}" target="_blank" rel="noopener">Quero uma condição para o meu orçamento</a>
  <p class="nota-clara">Valores mínimos publicados, sem correção pelo INCC e sem juros. As condições podem ser negociadas com a construtora; o financiamento depende da análise do banco.</p>
</section>

<section class="secao">
  <div class="duas">
    <div>
      <div class="secao__cab"><p class="etiqueta">Localização</p><h2>{e(na(it['bairro'])[0].upper() + na(it['bairro'])[1:])}, em <mark>Praia Grande</mark></h2></div>
      <ul class="entorno">{entorno}</ul>
      <p class="imovel__end">{e(it.get('endereco') or '')} · CEP {e(it.get('cep') or '')}</p>
    </div>
    <div>{mapa}</div>
  </div>
</section>

<section class="secao secao--gelo">
  <div class="secao__cab"><p class="etiqueta">Compare antes de decidir</p><h2>Outros lançamentos {na(it['bairro'])[:2]} <mark>{e(it['bairro'])}</mark></h2></div>
  <div class="grade">{outros_html}</div>
</section>

<section class="secao">
  <div class="secao__cab"><p class="etiqueta">Perguntas frequentes</p><h2>Dúvidas sobre o <mark>{e(curto)}</mark></h2></div>
  <div class="faq">{faq}</div>
</section>

<section class="cta">
  <h2>Quer conhecer o <mark>{e(curto)}</mark>?</h2>
  <p>Confirmo as unidades disponíveis, as plantas e a melhor condição de pagamento para você.</p>
  <a class="botao" href="{e(wa(f'Olá, Carlos! Quero conhecer o {nome}.'))}" target="_blank" rel="noopener">Falar com o Carlos</a>
</section>

<div class="visor" id="visor" hidden role="dialog" aria-modal="true" aria-label="Fotos">
  <button type="button" class="visor__fechar" aria-label="Fechar">×</button>
  <button type="button" class="visor__ant" aria-label="Foto anterior">‹</button>
  <img alt="">
  <button type="button" class="visor__prox" aria-label="Próxima foto">›</button>
  <p class="visor__cont"></p>
</div>
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<script type="application/ld+json">{json.dumps(faq_ld, ensure_ascii=False)}</script>
"""
    ent_txt = reais(v.get("Entrada"))
    titulo = f"{nome}: {('lançamento' if not it['fase'].startswith('Pronto') else 'pronto para morar')} {dist_txt(it).lower()} {na(it['bairro'])}, Praia Grande | " + (f"entrada {ent_txt}" if v.get("Entrada") else f"a partir de {reais(it.get('preco_total'))}")
    desc = f"{nome}, {it['ficha'].get('Dormitórios','')}, {it['ficha'].get('Área privativa','')}, entrega {ent_longa}. Entrada de {ent_txt} e fluxo de pagamento completo."
    return cabeca(titulo, desc, p, f"imoveis/{it['slug']}/", fotos[0] if fotos else None) + corpo + rodape(p)


def main():
    pasta_im = os.path.join(RAIZ, "imoveis")
    if os.path.isdir(pasta_im):
        shutil.rmtree(pasta_im)
    with open(os.path.join(RAIZ, "index.html"), "w", encoding="utf-8") as f:
        f.write(pagina_inicial())
    for it in ITENS:
        d = os.path.join(pasta_im, it["slug"])
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
            f.write(pagina_imovel(it))
    urls = [""] + [f"imoveis/{it['slug']}/" for it in ITENS]
    hoje = datetime.now(timezone.utc).date().isoformat()
    sm = "".join(f"<url><loc>{CFG['url_site']}{u}</loc><lastmod>{hoje}</lastmod></url>" for u in urls)
    with open(os.path.join(RAIZ, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{sm}</urlset>')
    print(f"site gerado: {len(ITENS)} fichas")


if __name__ == "__main__":
    main()
