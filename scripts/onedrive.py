"""Importa books e fotos da pasta de lançamentos do OneDrive do Carlos (Outros/Lesan/Lançamentos).

Roda só no Mac dele (o GitHub Actions não enxerga o OneDrive): o resultado fica no repositório.
  - books/<slug>.pdf            book comprimido, sem telefone/site da construtora
  - fotos/onedrive/<slug>/NN.jpg fotos que o prédio ainda não tinha no site
  - dados/onedrive.json          {predios: {slug: {fotos, book}}, lancamentos: [prédios novos]}

Prédio novo (que não está nem na Murray nem no painel) é montado pela tabela da construtora e passa
pelas mesmas funções do painel.py, para sair no mesmo formato e com o card da unidade.
Para incluir outro prédio: acrescente nas listas BOOKS / FOTOS_PASTA / FOTOS_BOOK abaixo e rode de novo.
"""
import io
import json
import os
import re
import sys
from datetime import datetime, timezone

import fitz
from PIL import Image, ImageOps, ImageStat

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import painel  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIGEM = os.path.expanduser("~/Library/CloudStorage/OneDrive-Pessoal/Outros/Lesan/Lançamentos")

# slug no site -> book (de preferência a versão da Lesan, que vem sem contato da construtora).
# Fora de propósito: Torres (marca da Oliveira Imóveis em todas as páginas) e Paolo Veronese (marca da Credlar).
BOOKS = {
    "p-alabama": "ALABAMA - LEO/Book Alabama.pdf",
    "residencial-azure": "AZURE/Catálogo_Digital_Azure_Lesan.pdf",
    "p-bela-colina": "BELLA COLLINA/BOOK BELLA COLLINA RESIDENCE.pdf",
    "p-fatima": "FATIMA II/BOOK_COMPLETO_LESAN_IMOVEIS.pdf",
    "p-harmony-residence": "HARMONY/BOOK HARMONY RESIDENCE.pdf",
    "max-10": "MAX 10/Book Max10_Guilhermina.pdf",
    "oasis-camboriu": "OASIS CAMBORIU - LEO/BOOK OASIS CAMBURIU_LESAN.pdf",
    "palazzo": "PALAZZO/Palazzo - Book_Lesan.pdf",
    "p-pettra-itarare": "PETTRA ITARARÉ - DIRETO/BOOK PETTRA ITARARÉ - Bairro Guilhermina.pdf",
    "p-porto-marina": "PORTO MARINA/Book porto marina.pdf",
    "p-praia-mar": "PRAIA MAR - LEO/CATALOGO PRAIA MAR FLAT.pdf",
    "p-seven-guilhermina": "SEVEN - GUILHERMINA/Book Seven_Lesan.pdf",
}

# slug -> pasta com fotos soltas
FOTOS_PASTA = {
    "p-raimundo-gomes": "RAIMUNDO GOMES- AVIAÇÃO/drive-download-20261110T095229Z-1-001",
    "p-ed-francisco-camargo-m2": "FRANCISCO CAMARGO",
    "placido-carvalho": "PLACIDO CARVALHO - LEO/Fotos site MEC",
    "p-natalia-maia": "NATALIA MAIA - LEO/Fotos",
}

# slug -> (book, números das imagens escolhidas na ordem em que extrair_imagens(book, mínimo) as encontra, mínimo em px)
# A escolha foi feita olhando as imagens: só perspectivas, sem plantas, mapas ou modelos recortados.
FOTOS_BOOK = {
    "max-10": ("MAX 10/Book Max10_Guilhermina.pdf", [2, 3, 4, 5, 6, 7, 9, 11, 12, 13, 16, 17, 18, 19, 21, 25, 26, 27], 600),
    "oasis-camboriu": ("OASIS CAMBORIU - LEO/BOOK OASIS CAMBURIU_LESAN.pdf", [1, 2, 3, 4, 8, 9, 10, 11], 600),
    "residencial-azure": ("AZURE/Catálogo_Digital_Azure_ArtCons.pdf", [9, 10, 3, 4, 5, 6], 500),
    "palazzo": ("PALAZZO/Palazzo - Book.pdf", [3], 500),
}

IGNORAR_FOTO = re.compile(r"captura de tela|screenshot", re.I)
CONTATO = re.compile(r"(\(?\b\d{2}\)?\s?9?\d{4}[-\s.]?\d{4}\b)|([\w.-]+@[\w.-]+)|(www\.\S+)|(https?://\S+)|clique neste link.*",
                     re.I)


def assinatura(im):
    g = im.convert("L").resize((8, 8))
    m = ImageStat.Stat(g).mean[0]
    return [1 if v > m else 0 for v in g.getdata()]


def parecida(a, lista, tol=6):
    return any(sum(x != y for x, y in zip(a, b)) < tol for b in lista)


def extrair_imagens(pdf, minimo=500):
    """Imagens de perspectiva embutidas no PDF, na ordem das páginas, sem repetidas, plantas ou recortes."""
    d = fitz.open(pdf)
    vistas, assin, saida = set(), [], []
    for p in d:
        for img in p.get_images(full=True):
            x = img[0]
            if x in vistas:
                continue
            vistas.add(x)
            try:
                im = Image.open(io.BytesIO(d.extract_image(x)["image"])).convert("RGB")
            except Exception:
                continue
            w, h = im.size
            if min(w, h) < minimo or not 0.45 < w / h < 2.4:
                continue
            g = im.convert("L").resize((64, 64))
            st = ImageStat.Stat(g)
            if st.stddev[0] < 35 or sum(1 for v in g.getdata() if v > 235) / 4096 > 0.4:
                continue
            a = [1 if v > st.mean[0] else 0 for v in g.resize((8, 8)).getdata()]
            if parecida(a, assin):
                continue
            assin.append(a)
            saida.append(im)
    return saida


def gravar(im, destino):
    im = ImageOps.exif_transpose(im).convert("RGB")
    if im.width > 1600:
        im = im.resize((1600, round(im.height * 1600 / im.width)), Image.LANCZOS)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    im.save(destino, "JPEG", quality=80, optimize=True, progressive=True)


def fotos_do_site(slug):
    """Assinaturas das fotos que o prédio já tem no site, para não repetir."""
    pastas = [os.path.join(RAIZ, "fotos", slug)]
    if slug.startswith("p-"):
        pastas.append(os.path.join(RAIZ, "fotos", "painel", slug[2:]))
    pastas.append(os.path.join(RAIZ, "fotos", "construtoras", slug))
    out = []
    for pa in pastas:
        if os.path.isdir(pa):
            for f in sorted(os.listdir(pa)):
                try:
                    out.append(assinatura(Image.open(os.path.join(pa, f)).convert("RGB")))
                except Exception:
                    pass
    return out


def book(slug, rel):
    """Copia o book para books/<slug>.pdf: sem telefone/site/e-mail da construtora, sem links, imagens comprimidas."""
    d = fitz.open(os.path.join(ORIGEM, rel))
    for p in d:
        for ln in list(p.get_links()):
            p.delete_link(ln)
        txt = p.get_text()
        alvos = {m.group(0).strip() for m in CONTATO.finditer(txt) if len(m.group(0).strip()) > 6}
        rets = [r for a in alvos for r in p.search_for(a)]
        if rets:
            # cor do fundo logo à esquerda de cada trecho, para cobrir também o sublinhado do link
            pix = p.get_pixmap()
            cores = []
            for r in rets:
                x, y = max(0, int(r.x0) - 4), min(pix.height - 1, int(r.y0 + r.height / 2))
                cores.append(tuple(c / 255 for c in pix.pixel(x, y)[:3]))
                p.add_redact_annot(r, fill=None)
            p.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)
            for r, cor in zip(rets, cores):
                p.draw_rect(fitz.Rect(r.x0 - 1, r.y0, r.x1 + 1, r.y1 + 5), color=None, fill=cor, overlay=True)
    d.set_metadata({"title": f"Book {slug}", "author": "", "creator": "", "producer": "", "subject": "", "keywords": ""})
    d.rewrite_images(dpi_threshold=160, dpi_target=130, quality=72)
    destino = os.path.join(RAIZ, "books", f"{slug}.pdf")
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    d.save(destino, garbage=4, deflate=True, clean=True)
    return f"books/{slug}.pdf", os.path.getsize(destino)


# ---------- Residencial Natallia Maia (JGA), única pasta que não está nem na Murray nem no painel ----------

def num(s):
    return float(s.replace(".", "").replace(",", "."))


def natalia_maia():
    pdf = os.path.join(ORIGEM, "NATALIA MAIA - LEO/Tabela de preços_Natalia Maia_Direto.pdf")
    d = fitz.open(pdf)
    linhas = [l.strip() for p in d for l in p.get_text().split("\n") if l.strip()]
    tabela_em = datetime.fromtimestamp(os.path.getmtime(pdf)).strftime("%d/%m/%Y")
    unidades, tipo = [], None
    i = 0
    while i < len(linhas):
        l = linhas[i]
        m = re.match(r"(\d) dormit[oó]rios?(?: sendo \((\d) su[ií]tes?\))?.*?(?:(\d) vagas? de garagem coletiva)?", l, re.I)
        if m:
            vg = re.search(r"(\d) vagas? de garagem coletiva", l)
            tipo = {"dorm": int(m.group(1)), "suites": int(m.group(2) or 0), "vagas": vg.group(1) if vg else None}
            i += 1
            continue
        mu = re.fullmatch(r"\*?(\d{2,3})", l)
        if tipo and mu and i + 4 < len(linhas) and re.fullmatch(r"\d+,\d+", linhas[i + 1]):
            janela = " | ".join(linhas[i + 4:i + 12])
            r = re.match(r"\s*R\$\s*\|?\s*([\d.,]+)\s*\|\s*R\$\s*\|?\s*([\d.,]+)\s*\|\s*(\d+) x R\$ ([\d.,]+)[^|]*\|\s*(\d+) x R\$ ([\d.,]+)",
                         janela)
            if r and not janela.lstrip().upper().startswith(("VENDIDO", "RESERVADO")):
                sinal, chaves = num(r.group(1)), num(r.group(2))
                aq, av, pq, pv = int(r.group(3)), num(r.group(4)), int(r.group(5)), num(r.group(6))
                apto = mu.group(1)
                dm = str(tipo["dorm"])
                tip = f"{dm} dorm" + ("s" if tipo["dorm"] > 1 else "")
                if tipo["suites"]:
                    tip += f" ({tipo['suites']} suíte{'s' if tipo['suites'] > 1 else ''})"
                fl = {"entrada": sinal, "chaves": chaves, "anualQtd": aq, "anualVal": av, "parcQtd": pq, "parcVal": pv}
                unidades.append({
                    "unidade": apto, "andar": int(apto[:-1]), "tipologia": tip, "dm": dm, "dorm": tipo["dorm"],
                    "suites": tipo["suites"] or None, "area": num(linhas[i + 1]), "vagas": tipo["vagas"],
                    "valor": round(sinal + chaves + aq * av + pq * pv), "entrada": sinal, "chaves": chaves,
                    "fase": "lancamento", "tabela": tabela_em, "mercado": "construtora", "status": "disponivel",
                    "origem": "onedrive", "fluxo": fl,
                })
        i += 1
    lazer = ["Piscina adulto e infantil", "Salão de festas", "Terraço grill", "SPA center", "Saunas úmida e seca",
             "Fitness center", "Brinquedoteca", "Salão de jogos", "Pet care"]
    p = {
        "id": "natalia-maia", "nome": "Residencial Natallia Maia", "cidade": "Praia Grande", "bairro": "Aviação",
        "endereco": "Rua Pedro Álvares Cabral, 108 - Aviação - Praia Grande/SP", "entrega": None, "fase": "lancamento",
        "construtora": "JGA Empreendimentos", "tabelas": [{"origem": "onedrive", "atualizadoEm": tabela_em}],
        "lanc": {"modalidade": "direto", "ordem": 50, "book": {"lazer": lazer},
                 "diferenciais": ["Apartamentos de 1, 2 e 3 dormitórios", "Coberturas com até 4 suítes",
                                  "Espaço técnico para ar-condicionado", "Gás encanado",
                                  "Parcelamento direto com a construtora em até 120 meses"]},
        "unidades": unidades,
    }
    it = painel.montar(p, {})
    it["slug"] = "p-natalia-maia"
    it["fotos"] = []
    it["origem"] = "onedrive"
    it["fluxo_notas"] = ["Financiamento direto com a construtora. Correção pela poupança (mínimo de 0,5% ao mês) até o "
                         "habite-se; depois, poupança mais 0,5%."]
    it["sobre"] = ("Edifício na Rua Pedro Álvares Cabral, 108, na Aviação, com apartamentos de 1, 2 e 3 dormitórios e "
                   "coberturas de até 4 suítes. Lazer com piscina adulto e infantil, salão de festas, terraço grill, "
                   "SPA center, saunas, fitness, brinquedoteca, salão de jogos e pet care. Venda direta com a construtora, "
                   "parcelada em até 120 meses.")
    it["titulo_sobre"] = "Lançamento na Aviação com parcelamento direto"
    return it


def main():
    if not os.path.isdir(ORIGEM):
        print("OneDrive não encontrado neste computador; nada a fazer.", file=sys.stderr)
        return
    saida = {"conferido_em": datetime.now(timezone.utc).isoformat(timespec="seconds"), "predios": {}, "lancamentos": []}
    novo = natalia_maia()
    saida["lancamentos"].append(novo)
    print(f"Natallia Maia: {len(novo['unidades'])} unidades disponíveis")

    pasta_fotos = os.path.join(RAIZ, "fotos", "onedrive")
    for slug in set(FOTOS_PASTA) | set(FOTOS_BOOK):
        imgs = []
        if slug in FOTOS_PASTA:
            base = os.path.join(ORIGEM, FOTOS_PASTA[slug])
            # fachada/prédio primeiro, para ser a capa
            for f in sorted(os.listdir(base), key=lambda n: (not re.search(r"fachada|predio|prédio", n, re.I), n.lower())):
                if re.search(r"\.(jpe?g|png|webp|tiff?)$", f, re.I) and not IGNORAR_FOTO.search(f):
                    try:
                        im = Image.open(os.path.join(base, f))
                        if 0.45 < im.width / im.height < 2.4:  # tira faixas de planta e recortes
                            imgs.append(im)
                    except Exception as e:
                        print(f"  {f}: {e}", file=sys.stderr)
        if slug in FOTOS_BOOK:
            rel, escolha, minimo = FOTOS_BOOK[slug]
            todas = extrair_imagens(os.path.join(ORIGEM, rel), minimo)
            imgs += [todas[n - 1] for n in escolha if n <= len(todas)]
        ja = fotos_do_site(slug)
        destino_dir = os.path.join(pasta_fotos, slug)
        if os.path.isdir(destino_dir):
            for f in os.listdir(destino_dir):
                os.remove(os.path.join(destino_dir, f))
        fotos = []
        for im in imgs:
            im = ImageOps.exif_transpose(im).convert("RGB")
            a = assinatura(im)
            if parecida(a, ja):
                continue
            ja.append(a)
            rel_f = f"fotos/onedrive/{slug}/{len(fotos) + 1:02d}.jpg"
            gravar(im, os.path.join(RAIZ, rel_f))
            fotos.append(rel_f)
        saida["predios"].setdefault(slug, {})["fotos"] = fotos
        print(f"{slug}: {len(fotos)} fotos novas")

    for slug, rel in BOOKS.items():
        caminho, tam = book(slug, rel)
        saida["predios"].setdefault(slug, {})["book"] = caminho
        print(f"{slug}: book {tam / 1e6:.1f} MB")

    with open(os.path.join(RAIZ, "dados", "onedrive.json"), "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
