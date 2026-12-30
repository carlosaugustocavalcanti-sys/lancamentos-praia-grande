"""Traz para o site os lançamentos do painel imobiliário (aba Lançamentos: tabelas das
construtoras) que não estão entre os lançamentos da Murray.

Lê o estoque publicado do painel (GitHub Pages) e grava dados/painel.json no mesmo formato
de dados/lancamentos.json, com uma unidade de referência por prédio (a de menor entrada).
Fotos do painel vão para fotos/painel/<id>/NN.jpg.

Só entram dados de vitrine: nada de observações internas das tabelas (comissão, contato,
conta bancária).
"""
import io
import json
import os
import re
import sys
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from PIL import Image, ImageOps

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAINEL = "https://carlosaugustocavalcanti-sys.github.io/painel-imobiliaria/"
LOCAL = os.path.expanduser("~/ProjetosClaude/PainelImobiliaria/public/")
UA = {"User-Agent": "Mozilla/5.0"}

BAIRROS = {"Mirim": "Vila Mirim", "Real": "Jardim Real", "Imperador": "Jardim Imperador"}
# Nomes parecidos que são prédios diferentes dos da Murray (não casar)
NUNCA_CASAR = {"palazzo-di-mare"}
# Mesmo prédio com grafia diferente: id do painel -> slug da Murray
SEMPRE_CASAR = {"villaggio-di-fiore": "villaggiodifiori"}
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
MESES_LONGOS = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto",
                "Setembro", "Outubro", "Novembro", "Dezembro"]
# Linhas que são da negociação entre corretor e construtora, não do cliente
INTERNO = re.compile(r"comiss|corretor|imobili[aá]ria|cnpj|\bpix\b|ag\.|c/c|conta |proposta|pdf|drive|link|planilha|tabela|confirmar|legenda|http|\bapto\.? ?\d|apartamento \d|marcadas com|fluxo muito bom|muito baixos|revenda", re.I)
FASES = {"pronto": "Pronto para morar", "obra": "Em obras", "lancamento": "Lançamento"}


def ler(caminho, binario=False):
    """Do painel publicado; se não der (ex.: sem internet), da pasta local do painel."""
    try:
        req = urllib.request.Request(PAINEL + caminho, headers=UA)
        with urllib.request.urlopen(req, timeout=60) as r:
            dados = r.read()
    except Exception:
        with open(LOCAL + caminho, "rb") as f:
            dados = f.read()
    return dados if binario else json.loads(dados.decode("utf-8"))


def norm(s):
    s = unicodedata.normalize("NFD", s.lower()).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]", "", s).replace("residence", "")
    for t in ("edificioresidencial", "edificio", "residencial", "res"):
        if s.startswith(t):
            s = s[len(t):]
    return s


def reais(v):
    return "R$ " + f"{v:,.0f}".replace(",", ".")


def faixa(nums, suf=""):
    nums = sorted({round(n) for n in nums if n})
    if not nums:
        return None
    return f"{nums[0]}{suf}" if nums[0] == nums[-1] else f"{nums[0]} a {nums[-1]}{suf}"


def lista_ou(itens):
    itens = [str(i) for i in itens]
    return itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + " ou " + itens[-1]


def entrega(p):
    txt = (p.get("entrega") or "").strip()
    if p.get("fase") == "pronto" or txt.lower().startswith("entregue"):
        return "Pronto", None
    m = re.match(r"(\w{3})\w*/(\d{4})", txt)
    if m and m.group(1).lower() in MESES:
        i = MESES.index(m.group(1).lower())
        return f"{MESES_LONGOS[i]} / {m.group(2)}", f"{m.group(2)}-{i + 1:02d}-01"
    m = re.match(r"(\d{2})/(\d{4})", txt)
    if m:
        i = int(m.group(1)) - 1
        return f"{MESES_LONGOS[i]} / {m.group(2)}", f"{m.group(2)}-{i + 1:02d}-01"
    s = p.get("entregaSort")
    if s and re.match(r"\d{4}-\d{2}", s) and txt:
        return txt, f"{s[:7]}-01"
    return txt or "A confirmar", None


def soma_fluxo(f):
    t = f.get("entrada", 0) + f.get("parcQtd", 0) * f.get("parcVal", 0)
    t += (f.get("anualQtd") or 0) * (f.get("anualVal") or 0) + (f.get("chaves") or 0) + (f.get("unica") or 0)
    return t


# mesma regra do painel (ehCobertura em busca.ts): o nome ou a tipologia diz, ou a observação começa a frase com "Cobertura";
# "lazer na cobertura" fala do prédio
COB_NOME = re.compile(r"\bcob(ertura)?\b", re.I)
COB_OBS = re.compile(r"(^|[.·|;]\s*)cobertura\b(?! com (lazer|[aá]rea de lazer))|toda a cobertura", re.I)


def eh_cobertura(u):
    if u.get("categoria") not in (None, "", "apartamento"):
        return False
    return any(COB_NOME.search(f"{r.get('unidade') or ''} {r.get('tipologia') or ''}")
               or any(COB_OBS.search(str(r.get(k) or "").strip()) for k in ("obs", "det", "vista", "promo"))
               for r in [u] + (u.get("outras") or []))


def unidades_publicas(p, rotulo_predio=None):
    """Unidades disponíveis da tabela da construtora, só com dados de vitrine (sem obs/fonte/contato)."""
    vistas, saida = set(), []
    for u in p.get("unidades", []):
        if u.get("mercado") != "construtora" or u.get("status") != "disponivel" or not u.get("valor"):
            continue
        chave = (str(u.get("unidade") or ""), round(u["valor"]))
        if chave in vistas:
            continue
        vistas.add(chave)
        f = u.get("fluxo") or {}
        r = {"unidade": u.get("unidade"), "andar": u.get("andar") if isinstance(u.get("andar"), int) else None,
             "tipologia": re.sub(r"\s*\([^)]*m²\)", "", u.get("tipologia") or ""),
             "dm": u.get("dm"), "area": u.get("area"), "valor": round(u["valor"])}
        m = re.match(r"\d", str(u.get("vagas") or ""))
        if m:
            r["vagas"] = int(m.group(0))
        if u.get("vista") and "mar" in str(u["vista"]).lower():
            r["vista"] = "Vista mar"
        if eh_cobertura(u):
            r["cobertura"] = True
        if rotulo_predio:
            r["predio"] = rotulo_predio
        # dados crus para o card da unidade (mesmas regras do card do painel)
        c = {k: u[k] for k in ("unidade", "dm", "dorm", "suites", "tipologia", "det", "area", "vagas", "valor", "entrada",
                               "chaves", "financ", "parcela", "renda", "valorDireto", "vista", "vistaMar", "fase",
                               "entregaUnidade", "tabela", "posicao") if u.get(k) not in (None, "", [])}
        if f:
            c["fluxo"] = {k: v for k, v in f.items() if k in ("entrada", "entradaQtd", "entradaPrazos", "chaves", "anualQtd",
                                                              "anualVal", "periodo", "parcQtd", "parcVal", "unica", "financiamento")}
        if "frente-mar" in (u.get("origens") or []):
            c["frenteMarOrigem"] = True
        r["card"] = c
        if f.get("entrada"):
            r["entrada"] = round(f["entrada"])
            if (f.get("entradaQtd") or 0) > 1:
                r["entrada_qtd"] = f["entradaQtd"]
            if f.get("parcQtd") and f.get("parcVal"):
                r["mensais"] = [f["parcQtd"], round(f["parcVal"])]
            if f.get("anualQtd") and f.get("anualVal"):
                r["periodicas"] = [f["anualQtd"], round(f["anualVal"]), "semestrais" if f.get("periodo") == "semestral" else "anuais"]
            if f.get("chaves"):
                r["chaves"] = round(f["chaves"])
            if f.get("unica"):
                r["unica"] = round(f["unica"])
            saldo = f.get("financiamento")
            if not saldo:
                resto = u["valor"] - soma_fluxo(f)
                saldo = resto if resto > u["valor"] * 0.05 else None
            if saldo:
                r["saldo"] = round(saldo)
        elif u.get("entrada"):
            r["entrada"] = round(u["entrada"])
        saida.append(r)
    return sorted(saida, key=lambda r: (r["valor"]))


def card_predio(p):
    """Dados do prédio que o card usa: local, entrega, lazer e diferenciais (sem nada interno)."""
    lanc = p.get("lanc") or {}
    lazer = [re.sub(r"\s*\(.*?\)\s*", " ", x).strip() for x in ((lanc.get("book") or {}).get("lazer") or p.get("lazer") or [])][:8]
    difs = [d for d in (lanc.get("diferenciais") or p.get("diferenciais") or [])
            if not INTERNO.search(d) and not re.match(r"^pronto para morar$", d, re.I)][:3]
    tabs = {t.get("origem"): t.get("atualizadoEm") for t in p.get("tabelas", []) if t.get("atualizadoEm")}
    return {"bairro": BAIRROS.get(p["bairro"], p["bairro"]), "cidade": p.get("cidade") or "Praia Grande",
            "entrega": p.get("entrega") or "", "endereco": p.get("endereco") or "", "nome": p["nome"],
            "lazer": lazer, "diferenciais": difs, "modalidade": lanc.get("modalidade") or "", "tabelas": tabs}


def montar(p, fotos_painel):
    lanc = p.get("lanc") or {}
    us = [u for u in p["unidades"] if u.get("mercado") == "construtora" and u.get("status") == "disponivel"
          and u.get("valor")]
    if not us:
        return None
    com_fluxo = [u for u in us if u.get("fluxo") and u["fluxo"].get("entrada")]
    ref = min(com_fluxo, key=lambda u: (u["fluxo"]["entrada"], u["valor"])) if com_fluxo else min(us, key=lambda u: u["valor"])
    f = ref.get("fluxo") or {}
    valor = ref["valor"]
    modal = lanc.get("modalidade") or ""
    direto = modal.startswith("direto") or "direto" in modal.lower() and "banc" not in modal.lower()
    if modal in ("ambos", "direto_e_bancario"):
        direto = True

    bairro = BAIRROS.get(p["bairro"], p["bairro"])
    ent_txt, ent_iso = entrega(p)
    dms = sorted({u["dm"] for u in us if u.get("dm")}, key=lambda x: (x != "k", x))
    dorm_txt = []
    if "k" in dms:
        dorm_txt.append("kitnet")
    nums = [int(x) for x in dms if x.isdigit()]
    if nums:
        dorm_txt.append(f"{lista_ou(nums)} {'dormitório' if nums == [1] else 'dormitórios'}")
    vagas = sorted({int(m.group(0)) for u in us for m in [re.match(r"\d", str(u.get("vagas") or ""))] if m})
    ficha = {"Dormitórios": " e ".join(dorm_txt) or "Sob consulta",
             "Área privativa": faixa([u.get("area") for u in us], " m²") or "Sob consulta"}
    if vagas:
        ficha["Vagas"] = f"{lista_ou(vagas)} {'vaga' if vagas == [1] else 'vagas'}"
    ficha["Entrega prevista"] = ent_txt
    if p.get("construtora"):
        ficha["Construtora"] = p["construtora"]
    ficha["Unidades disponíveis"] = str(len(us))

    # Fluxo da unidade de referência
    vt, vv, etapas, notas = {}, {}, [], []
    tem_fluxo = bool(f)
    if tem_fluxo:
        ent = f["entrada"]
        vt["Entrada"], vv["Entrada"] = reais(ent), round(ent)
        det = "Pagamento inicial para reservar a unidade."
        if (f.get("entradaQtd") or 0) > 1:
            det = f"Pode ser dividida em {f['entradaQtd']} vezes" + (f" ({f['entradaPrazos']})." if f.get("entradaPrazos") else ".")
        etapas.append({"quando": "Na assinatura", "titulo": "Entrada", "valor": reais(ent), "detalhe": det})
        if f.get("parcQtd") and f.get("parcVal"):
            vt["Mensais"] = f"{f['parcQtd']} × {reais(f['parcVal'])}"
            vv["Mensais"] = {"qtd": f["parcQtd"], "valor": round(f["parcVal"])}
            det = f"{reais(f['parcQtd'] * f['parcVal'])} no total"
            if f.get("anualQtd") and f.get("anualVal"):
                nome_p = "semestrais" if f.get("periodo") == "semestral" else "anuais"
                det += f", mais {f['anualQtd']} parcelas {nome_p} de {reais(f['anualVal'])}"
            etapas.append({"quando": "Durante a obra" if p["fase"] != "pronto" else "Parcelas",
                           "titulo": f"{f['parcQtd']} parcelas mensais", "valor": reais(f["parcVal"]), "detalhe": det + "."})
        if f.get("anualQtd") and f.get("anualVal"):
            rot = "Semestrais" if f.get("periodo") == "semestral" else "Anuais"
            vt[rot] = f"{f['anualQtd']} × {reais(f['anualVal'])}"
            vv[rot] = {"qtd": f["anualQtd"], "valor": round(f["anualVal"])}
        if f.get("unica"):
            etapas.append({"quando": "Durante a obra", "titulo": "Parcela única", "valor": reais(f["unica"])})
            vt["Intermediárias"] = reais(f["unica"])
        if f.get("chaves"):
            vt["Chaves"], vv["Chaves"] = reais(f["chaves"]), round(f["chaves"])
            etapas.append({"quando": "Na entrega das chaves", "titulo": "Parcela das chaves", "valor": reais(f["chaves"]),
                           "detalhe": f"Prevista para {ent_txt.lower().replace(' / ', ' de ')}." if ent_iso else ""})
        saldo = f.get("financiamento")
        if not saldo and not direto:
            resto = valor - soma_fluxo(f)
            saldo = resto if resto > valor * 0.05 else None
        if saldo:
            vt["Saldo bancário"], vv["Saldo bancário"] = reais(saldo), round(saldo)
            etapas.append({"quando": "Após a entrega", "titulo": "Saldo bancário", "valor": reais(saldo),
                           "detalhe": "Financiamento bancário, sujeito à aprovação de crédito."})
        elif direto:
            notas.append("Financiamento direto com a construtora.")
    else:
        notas.append("Pagamento à vista ou com financiamento bancário. Peça a simulação.")
    vt["Preço total anunciado"], vv["Preço total anunciado"] = reais(valor), round(valor)
    if ref.get("renda"):
        vv["Renda familiar necessária"] = round(ref["renda"])
        vt["Renda familiar necessária"] = reais(ref["renda"]) + " por mês"

    # Tipologias
    grupos = {}
    for u in us:
        grupos.setdefault(u.get("dm") or "?", []).append(u)
    tip = []
    for dm in sorted(grupos, key=lambda x: (x == "?", x != "k", x)):
        g = grupos[dm]
        nome_t = "Kitnet" if dm == "k" else ("Sob consulta" if dm == "?" else f"{dm} {'dormitório' if dm == '1' else 'dormitórios'}")
        vg = sorted({int(m.group(0)) for u in g for m in [re.match(r"\d", str(u.get("vagas") or ""))] if m})
        tip.append({"tipologia": nome_t, "area": faixa([u.get("area") for u in g], " m²") or "Sob consulta",
                    "vagas": (f"{lista_ou(vg)} {'vaga' if vg == [1] else 'vagas'}" if vg else "Sob consulta"),
                    "a_partir": reais(min(u["valor"] for u in g)), "qtd": len(g)})

    book = lanc.get("book") or {}
    difs = [{"titulo": x, "texto": ""} for x in (lanc.get("diferenciais") or []) if not INTERNO.search(x)]
    lazer = book.get("lazer") or []
    if lazer:
        difs.append({"titulo": "Lazer", "texto": ", ".join(lazer)})

    atual = None
    for t in p.get("tabelas", []):
        if t.get("origem") == ref.get("origem") and t.get("atualizadoEm"):
            atual = t["atualizadoEm"]
    nome = p["nome"]
    fase = FASES.get(p["fase"], "Em obras")
    faq = [
        {"pergunta": f"Onde fica o {nome}?", "resposta": f"O {nome} fica {('no ' if bairro in ('Canto do Forte', 'Caiçara', 'Ocian', 'Solemar', 'Jardim Real', 'Jardim Imperador', 'Boqueirão', 'Tupi', 'Maracanã', 'Centro') else 'na ')}{bairro}, em Praia Grande (SP)" + (f", {p['endereco']}." if p.get("endereco") else ".")},
        {"pergunta": f"Quanto custa um apartamento no {nome}?", "resposta": f"A unidade de referência custa {reais(valor)}. Há {len(us)} {'unidade disponível' if len(us) == 1 else 'unidades disponíveis'}; o valor muda conforme a unidade, o andar e a tabela vigente."},
    ]
    if tem_fluxo:
        partes = [f"entrada de {vt['Entrada']}"]
        if vt.get("Mensais"):
            partes.append(f"{vt['Mensais'].replace(' × ', ' parcelas mensais de ')}")
        for rot in ("Anuais", "Semestrais"):
            if vt.get(rot):
                partes.append(vt[rot].replace(" × ", f" parcelas {rot.lower()} de "))
        if vt.get("Chaves"):
            partes.append(f"{vt['Chaves']} nas chaves")
        if vt.get("Saldo bancário"):
            partes.append(f"saldo de {vt['Saldo bancário']} por financiamento bancário")
        elif direto:
            partes.append("saldo direto com a construtora")
        faq.append({"pergunta": f"Qual a entrada do {nome} e como fica o parcelamento?",
                    "resposta": "No fluxo da unidade de referência: " + ", ".join(partes) + ". As condições podem mudar."})
    faq.append({"pergunta": f"Quando é a entrega do {nome}?",
                "resposta": "O prédio está pronto para morar." if p["fase"] == "pronto" else f"A entrega está prevista para {ent_txt.lower().replace(' / ', ' de ')}. Fase atual: {fase.lower()}."})
    faq.append({"pergunta": f"Quantos dormitórios e qual a metragem do {nome}?",
                "resposta": f"{ficha['Dormitórios'].capitalize()}, área privativa de {ficha['Área privativa']}."})

    fotos = [x["arquivo"] for x in (fotos_painel.get(p["id"]) or {}).get("fotos", [])]
    return {
        "slug": "p-" + p["id"], "origem": "painel", "id_painel": p["id"],
        "fase": fase, "chamada": bairro, "nome": nome, "subtitulo": f"{fase} {('no ' if bairro in ('Canto do Forte','Caiçara','Ocian','Solemar','Jardim Real','Jardim Imperador','Boqueirão','Tupi','Maracanã','Centro') else 'na ')}{bairro}, Praia Grande",
        "local": f"{bairro}, Praia Grande - SP", "bairro": bairro,
        "valores_atualizados_em": atual, "ficha": ficha, "valores_texto": vt, "valores": vv,
        "endereco": p.get("endereco"), "cep": None, "geo": None, "preco_total": round(valor),
        "entrega_iso": ent_iso, "tipologias": tip, "fluxo": etapas, "fluxo_notas": notas,
        "financiamento_direto": direto and tem_fluxo, "diferenciais": difs, "entorno": [], "faq": faq,
        "unidades": unidades_publicas(p), "unidades_tabela": atual, "card_predio": card_predio(p),
        "fotos_origem": fotos, "ordem": 500 + {"lancamento": 0, "obra": 100}.get(p["fase"], 200) + (lanc.get("ordem") or 99), "distancia_mar": None,
    }


def salvar_foto(rel_painel, destino):
    if os.path.exists(destino):
        return True
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(ler(rel_painel, binario=True)))).convert("RGB")
        if im.width > 1600:
            im = im.resize((1600, round(im.height * 1600 / im.width)), Image.LANCZOS)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        im.save(destino, "JPEG", quality=80, optimize=True, progressive=True)
        return True
    except Exception as e:
        print(f"  foto falhou {rel_painel}: {e}", file=sys.stderr)
        return False


def main():
    estoque = ler("dados/estoque.json")["predios"]
    try:
        fotos_painel = ler("dados/fotos.json")["predios"]
    except Exception:
        fotos_painel = {}
    murray = json.load(open(os.path.join(RAIZ, "dados", "lancamentos.json"), encoding="utf-8"))["lancamentos"]
    chaves_m = [(norm(x["nome"]), x["bairro"]) for x in murray]

    def na_murray(p):
        """Slug da Murray que é o mesmo prédio, ou None."""
        if p["id"] in NUNCA_CASAR:
            return None
        if SEMPRE_CASAR.get(p["id"]) in {x["slug"] for x in murray}:
            return SEMPRE_CASAR[p["id"]]
        n, b = norm(p["nome"]), BAIRROS.get(p["bairro"], p["bairro"])
        for x in murray:
            k = norm(x["nome"])
            if k and (k == n or k in n or n in k) and x["bairro"] == b:
                return x["slug"]
        return None

    itens, casados, unid_murray, tab_murray, card_murray = [], [], {}, {}, {}
    for p in estoque:
        if not any(u.get("mercado") == "construtora" for u in p.get("unidades", [])):
            continue
        slug_m = na_murray(p)
        if slug_m:
            casados.append(p["nome"])
            torre = re.search(r"torre\s+\w+", p["nome"], re.I)
            unid_murray.setdefault(slug_m, []).extend(unidades_publicas(p, torre.group(0).title() if torre else None))
            card_murray.setdefault(slug_m, card_predio(p))
            for t in p.get("tabelas", []):
                if t.get("atualizadoEm") and t.get("origem") in ("lancamentos", "lanc-drive"):
                    tab_murray[slug_m] = t["atualizadoEm"]
            continue
        it = montar(p, fotos_painel)
        if it:
            itens.append(it)

    pasta = os.path.join(RAIZ, "fotos", "painel")
    tarefas = []
    for it in itens:
        it["fotos"] = []
        for n, rel in enumerate(it["fotos_origem"], 1):
            destino = f"fotos/painel/{it['id_painel']}/{n:02d}.jpg"
            it["fotos"].append(destino)
            tarefas.append((rel, os.path.join(RAIZ, destino)))
    with ThreadPoolExecutor(8) as ex:
        ok = list(ex.map(lambda t: salvar_foto(*t), tarefas))
    falhas = {os.path.relpath(t[1], RAIZ) for t, o in zip(tarefas, ok) if not o}
    for it in itens:
        it["fotos"] = [f for f in it["fotos"] if f not in falhas]
    ativos = {it["id_painel"] for it in itens}
    if os.path.isdir(pasta):
        for d in os.listdir(pasta):
            if d not in ativos:
                for f in os.listdir(os.path.join(pasta, d)):
                    os.remove(os.path.join(pasta, d, f))
                os.rmdir(os.path.join(pasta, d))

    with open(os.path.join(RAIZ, "dados", "painel.json"), "w", encoding="utf-8") as f:
        json.dump({"conferido_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "ja_na_murray": sorted(casados),
                   "unidades_murray": {k: sorted(v, key=lambda r: r["valor"]) for k, v in unid_murray.items()},
                   "tabela_murray": tab_murray, "card_murray": card_murray, "lancamentos": itens}, f, ensure_ascii=False, indent=1)
    print(f"painel: {len(itens)} prédios novos no site, {len(casados)} já estavam pela Murray, "
          f"{sum(len(i['fotos']) for i in itens)} fotos")


if __name__ == "__main__":
    main()
