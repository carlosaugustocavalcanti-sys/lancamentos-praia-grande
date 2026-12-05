/* Card da unidade, 1080×1920, na marca Carlos Cavalcanti.
   Mesmo desenho e mesmas regras de pagamento do card do painel imobiliário
   (src/app/card/card-desenho.ts e card-dados.ts), sem a edição de campos. */
(function () {
  "use strict";
  var LARGURA = 1080, ALTURA = 1920, M = 72, CW = LARGURA - 2 * M;
  var COR = { amarelo: "#F2B300", preto: "#1C1C1C", gelo: "#F2F2F0", claro: "#E2E2DF", cinza: "#5C5C5C", branco: "#FFFFFF" };
  var BRANCO_65 = "rgba(255,255,255,0.65)", BRANCO_25 = "rgba(255,255,255,0.25)";
  var FONTE = '"Hanken Grotesk", system-ui, sans-serif';
  var BRL2 = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", minimumFractionDigits: 2, maximumFractionDigits: 2 });
  var brl2 = function (v) { return typeof v === "number" && isFinite(v) ? BRL2.format(v) : "—"; };
  var caixa = function (s) { return String(s || "").toLocaleUpperCase("pt-BR"); };

  function carregarFontes() {
    return Promise.all([500, 800, 900].map(function (w) { return document.fonts.load(w + ' 40px "Hanken Grotesk"'); }));
  }

  /* ---------- texto com tracking ---------- */
  function fonte(ctx, peso, px) { ctx.font = peso + " " + px + "px " + FONTE; }
  var temLS = typeof CanvasRenderingContext2D !== "undefined" && "letterSpacing" in CanvasRenderingContext2D.prototype;
  function pxDe(ctx) { return parseFloat(ctx.font.split(" ")[1]); }
  function medir(ctx, s, tracking) {
    tracking = tracking || 0;
    var px = pxDe(ctx);
    if (temLS) {
      ctx.letterSpacing = tracking * px + "px";
      var w = ctx.measureText(s).width;
      ctx.letterSpacing = "0px";
      return w - (s.length ? tracking * px : 0);
    }
    return ctx.measureText(s).width + Math.max(0, s.length - 1) * tracking * px;
  }
  function escrever(ctx, s, x, y, tracking, alinhar) {
    tracking = tracking || 0;
    var px = pxDe(ctx), w = medir(ctx, s, tracking);
    var cx = alinhar === "right" ? x - w : x;
    ctx.textAlign = "left";
    if (temLS || !tracking) {
      ctx.letterSpacing = tracking * px + "px";
      ctx.fillText(s, cx, y);
      ctx.letterSpacing = "0px";
      return w;
    }
    for (var i = 0; i < s.length; i++) { ctx.fillText(s[i], cx, y); cx += ctx.measureText(s[i]).width + tracking * px; }
    return w;
  }
  function caber(ctx, s, peso, px, largura, tracking, minimo) {
    minimo = minimo || 14;
    fonte(ctx, peso, px);
    while (px > minimo && medir(ctx, s, tracking) > largura) fonte(ctx, peso, --px);
    return px;
  }
  function quebrar(ctx, s, largura) {
    var linhas = [], atual = "";
    String(s).split(/\s+/).filter(Boolean).forEach(function (p) {
      var t = atual ? atual + " " + p : p;
      if (ctx.measureText(t).width > largura && atual) { linhas.push(atual); atual = p; } else atual = t;
    });
    if (atual) linhas.push(atual);
    return linhas;
  }
  function ret(ctx, x, y, w, h, r) {
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(x, y, w, h, r);
    else { ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r); ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath(); }
  }

  /* ---------- fotos ---------- */
  function gradeFotos(n, topo, altura) {
    var g = 32, r = function (x, y, w, h) { return { x: M + x, y: topo + y, w: w, h: h }; };
    var meia = (CW - g) / 2, ladoE = 400, ladoD = CW - ladoE - g;
    var baixo = Math.round(altura * 0.24), cima = altura - baixo - 24, terco = (CW - 2 * 20) / 3, h2;
    switch (n) {
      case 1: return [r(0, 0, CW, altura)];
      case 2: return [r(0, 0, meia, altura), r(meia + g, 0, meia, altura)];
      case 3: h2 = (altura - g) / 2; return [r(0, 0, ladoE, altura), r(ladoE + g, 0, ladoD, h2), r(ladoE + g, h2 + g, ladoD, h2)];
      case 4: h2 = (cima - g) / 2; return [r(0, 0, ladoE, cima), r(ladoE + g, 0, ladoD, h2), r(ladoE + g, h2 + g, ladoD, h2), r(0, cima + 24, CW, baixo)];
      case 5: h2 = (cima - g) / 2; return [r(0, 0, ladoE, cima), r(ladoE + g, 0, ladoD, h2), r(ladoE + g, h2 + g, ladoD, h2), r(0, cima + 24, meia + 6, baixo), r(meia + g - 6, cima + 24, meia + 6, baixo)];
      default: h2 = (cima - g) / 2; return [r(0, 0, ladoE, cima), r(ladoE + g, 0, ladoD, h2), r(ladoE + g, h2 + g, ladoD, h2), r(0, cima + 24, terco, baixo), r(terco + 20, cima + 24, terco, baixo), r(2 * (terco + 20), cima + 24, terco, baixo)];
    }
  }
  function foto(ctx, img, q) {
    var escala = Math.max(q.w / img.width, q.h / img.height), sw = q.w / escala, sh = q.h / escala;
    ctx.save(); ret(ctx, q.x, q.y, q.w, q.h, 24); ctx.clip();
    ctx.drawImage(img, (img.width - sw) / 2, (img.height - sh) / 2, sw, sh, q.x, q.y, q.w, q.h);
    ctx.restore();
  }

  /* ---------- diferenciais (card sem fotos) ---------- */
  function desenharDiferencial(ctx, d, n, topo) {
    var xTexto = M + 128, larg = M + CW - 36 - xTexto;
    fonte(ctx, 800, 32); var titulo = quebrar(ctx, d.titulo.trim(), larg).slice(0, 2);
    fonte(ctx, 500, 27); var detalhe = d.detalhe.trim() ? quebrar(ctx, d.detalhe.trim(), larg).slice(0, 2) : [];
    var altura = Math.max(118, 34 + titulo.length * 40 + detalhe.length * 36 + 26);
    ctx.fillStyle = COR.claro; ret(ctx, M, topo, CW, altura, 24); ctx.fill();
    var numTopo = topo + (altura - 58) / 2;
    ctx.fillStyle = COR.amarelo; ctx.fillRect(M + 32, numTopo, 64, 58);
    ctx.fillStyle = COR.preto; fonte(ctx, 900, 34);
    var num = String(n).padStart(2, "0");
    escrever(ctx, num, M + 32 + (64 - medir(ctx, num, -0.03)) / 2, numTopo + 41, -0.03);
    var ty = topo + (altura - (titulo.length * 40 + detalhe.length * 36)) / 2 + 30;
    fonte(ctx, 800, 32);
    titulo.forEach(function (l) { escrever(ctx, l, xTexto, ty, -0.01); ty += 40; });
    ctx.fillStyle = COR.cinza; fonte(ctx, 500, 27);
    detalhe.forEach(function (l) { escrever(ctx, l, xTexto, ty + 2); ty += 36; });
    return altura;
  }

  /* ---------- bloco de pagamento ---------- */
  var temTotal = function (pg) { return !!(pg.totalRotulo.trim() || pg.totalValor.trim()); };
  var linhasDe = function (pg) { return pg.linhas.filter(function (l) { return l.rotulo.trim() || l.valor.trim(); }); };
  var MEDIDA = {
    cheio: { pad: 48, rot: 20, grande: 84, suf: 30, suf2: 20, linha: 62, txt: 31, val: 32, tot: 40, totRot: 34 },
    compacto: { pad: 30, rot: 17, grande: 54, suf: 16, suf2: 15, linha: 54, txt: 22, val: 24, tot: 28, totRot: 24 }
  };
  function alturaPagamento(pg, compacto) {
    var m = compacto ? MEDIDA.compacto : MEDIDA.cheio;
    var rotulo = compacto ? 2 * m.rot + 10 : m.rot + 4;
    var sufixo = compacto && pg.sufixo.trim() ? m.suf + 10 : 0;
    return m.pad + rotulo + 24 + m.grande + sufixo + 28 + linhasDe(pg).length * m.linha + (temTotal(pg) ? m.linha + 8 : 0) + m.pad - 18;
  }
  function desenharPagamento(ctx, pg, x, topo, w, altura, compacto) {
    var m = compacto ? MEDIDA.compacto : MEDIDA.cheio;
    ctx.fillStyle = COR.preto; ret(ctx, x, topo, w, altura, 24); ctx.fill();
    var xi = x + m.pad, xf = x + w - m.pad, py = topo + m.pad + m.rot * 0.8;
    ctx.fillStyle = COR.amarelo; fonte(ctx, 800, m.rot);
    var rot = caixa(pg.rotulo);
    if (compacto) {
      ctx.letterSpacing = 0.12 * m.rot + "px";
      var partes = quebrar(ctx, rot, xf - xi);
      ctx.letterSpacing = "0px";
      partes.slice(0, 2).forEach(function (l, i) { escrever(ctx, l, xi, py + i * (m.rot + 10), 0.12); });
      py += m.rot + 10;
    } else {
      caber(ctx, rot, 800, m.rot, xf - xi, 0.12, 14);
      escrever(ctx, rot, xi, py, 0.12);
    }
    py += 24 + m.grande * 0.86;
    ctx.fillStyle = COR.amarelo;
    caber(ctx, pg.grande, 900, m.grande, compacto ? xf - xi : (xf - xi) * 0.66, -0.045, 28);
    var wg = escrever(ctx, pg.grande, xi, py, -0.045);
    if (compacto) {
      if (pg.sufixo.trim()) {
        ctx.fillStyle = BRANCO_65;
        caber(ctx, caixa(pg.sufixo), 800, m.suf, xf - xi, 0.12, 11);
        escrever(ctx, caixa(pg.sufixo), xi, py + m.suf + 10, 0.12);
        py += m.suf + 10;
      }
    } else if (pg.sufixo.trim() || pg.sufixo2.trim()) {
      var xs = xi + wg + 22;
      ctx.fillStyle = COR.branco;
      caber(ctx, caixa(pg.sufixo), 800, m.suf, xf - xs, 0, 16);
      escrever(ctx, caixa(pg.sufixo), xs, py - (pg.sufixo2.trim() ? 28 : 6));
      ctx.fillStyle = BRANCO_65;
      caber(ctx, caixa(pg.sufixo2), 800, m.suf2, xf - xs, 0.12, 12);
      escrever(ctx, caixa(pg.sufixo2), xs, py, 0.12);
    }
    py += 28;
    linhasDe(pg).forEach(function (l) {
      ctx.fillStyle = BRANCO_25; ctx.fillRect(xi, py, xf - xi, 1.5);
      ctx.fillStyle = COR.branco; fonte(ctx, 800, m.val);
      var wv = medir(ctx, l.valor, -0.02);
      escrever(ctx, l.valor, xf, py + m.linha * 0.7, -0.02, "right");
      caber(ctx, l.rotulo, 500, m.txt, xf - xi - wv - 16, 0, 14);
      escrever(ctx, l.rotulo, xi, py + m.linha * 0.7);
      py += m.linha;
    });
    if (temTotal(pg)) {
      ctx.fillStyle = COR.amarelo; ctx.fillRect(xi, py, xf - xi, 2);
      fonte(ctx, 900, m.tot);
      var wv = medir(ctx, pg.totalValor, -0.045);
      escrever(ctx, pg.totalValor, xf, py + m.linha * 0.8, -0.045, "right");
      caber(ctx, caixa(pg.totalRotulo), 900, m.totRot, xf - xi - wv - 16, -0.02, 14);
      escrever(ctx, caixa(pg.totalRotulo), xi, py + m.linha * 0.78, -0.02);
    }
  }

  /* ---------- card ---------- */
  function desenharCard(ctx, d, fotos) {
    ctx.save();
    ctx.textBaseline = "alphabetic";
    ctx.fillStyle = COR.gelo; ctx.fillRect(0, 0, LARGURA, ALTURA);
    var y = 64;
    if (d.etiqueta.trim()) {
      var txt = caixa(d.etiqueta), epx = caber(ctx, txt, 800, 20, CW - 40, 0.12, 14), ew = medir(ctx, txt, 0.12);
      ctx.fillStyle = COR.claro; ret(ctx, M, y, ew + 40, epx + 26, 6); ctx.fill();
      ctx.fillStyle = COR.preto; escrever(ctx, txt, M + 20, y + 13 + epx * 0.8, 0.12);
      y += epx + 26 + 38;
    }
    var tit = caixa(d.titulo.trim()), des = caixa(d.destaque.trim());
    var pad = function (p) { return 0.2 * p; }, px = 96;
    var larguraTit = function (p) {
      fonte(ctx, 900, p);
      var a = tit ? medir(ctx, tit, -0.045) : 0, b = des ? medir(ctx, des, -0.045) + 2 * pad(p) : 0;
      return a + (a && b ? 0.33 * p : 0) + b;
    };
    while (px > 56 && larguraTit(px) > CW) px--;
    var umaLinha = larguraTit(px) <= CW;
    var linhaTit = function (texto, marcado, x, topo) {
      fonte(ctx, 900, px);
      var w = medir(ctx, texto, -0.045);
      if (marcado) {
        ctx.fillStyle = COR.amarelo; ctx.fillRect(x, topo, w + 2 * pad(px), px);
        ctx.fillStyle = COR.preto; escrever(ctx, texto, x + pad(px), topo + px * 0.84, -0.045);
        return w + 2 * pad(px);
      }
      ctx.fillStyle = COR.preto; escrever(ctx, texto, x, topo + px * 0.84, -0.045);
      return w;
    };
    if (umaLinha) {
      var x = M;
      if (tit) x += linhaTit(tit, false, x, y) + 0.33 * px;
      if (des) linhaTit(des, true, x, y);
      y += px;
    } else {
      if (tit) { linhaTit(tit, false, M, y); y += px + 8; }
      if (des) { px = caber(ctx, des, 900, px, CW - 2 * pad(px), -0.045, 40); linhaTit(des, true, M, y); y += px; }
    }
    if (d.subtitulo.trim()) {
      var sub = caixa(d.subtitulo.replace(/\s*·\s*/g, "  ·  ")), sp = caber(ctx, sub, 800, 34, CW, 0, 20);
      ctx.fillStyle = COR.preto; escrever(ctx, sub, M, y + 24 + sp * 0.8);
      y += 24 + sp + 30;
    } else y += 30;

    fonte(ctx, 800, 20);
    var chips = d.lazer.map(function (s) { return caixa(s.trim()); }).filter(Boolean);
    var linhasChips = [], atual = [], larg = 0;
    chips.forEach(function (s) {
      var w = Math.min(CW, medir(ctx, s, 0.12) + 36);
      if (larg + w > CW && atual.length) { linhasChips.push(atual); atual = []; larg = 0; }
      atual.push({ s: s, w: w }); larg += w + 12;
    });
    if (atual.length) linhasChips.push(atual);
    var altChips = linhasChips.length ? 36 + linhasChips.length * 46 + (linhasChips.length - 1) * 10 + 28 : 0;

    var blocos = d.pagamentos.filter(function (pg) { return pg.grande.trim() || pg.linhas.length || pg.totalValor.trim(); });
    var duplo = blocos.length > 1;
    var altPg = blocos.length ? Math.max.apply(null, blocos.map(function (pg) { return alturaPagamento(pg, duplo); })) : 0;

    fonte(ctx, 500, 21);
    var linhasRodape = d.rodape.trim() ? [].concat.apply([], d.rodape.split("\n").map(function (l) { return quebrar(ctx, l, CW); })) : [];
    var altRodape = linhasRodape.length * 33;
    var assinaturaTopo = ALTURA - 72 - 66;
    var sobra = assinaturaTopo - 40 - altRodape - 36 - altPg - 32 - altChips - y;
    var topoMinimoPg = 0;

    if (fotos.length) {
      var altFotos = Math.max(0, Math.min(744, sobra));
      if (altFotos >= 200) {
        gradeFotos(Math.min(6, fotos.length), y, altFotos).forEach(function (q, i) { foto(ctx, fotos[i], q); });
        y += altFotos + 28;
      }
    } else {
      var difs = d.diferenciais.filter(function (z) { return z.titulo.trim(); }).slice(0, 3);
      if (difs.length) {
        y += 42;
        ctx.fillStyle = COR.cinza; fonte(ctx, 800, 20);
        escrever(ctx, "DIFERENCIAIS", M, y + 18, 0.12);
        y += 42;
        difs.forEach(function (dif, i) { y += desenharDiferencial(ctx, dif, i + 1, y) + 20; });
      }
      topoMinimoPg = assinaturaTopo - 200 - altRodape - 36 - altPg - altChips;
    }
    y = Math.max(y, topoMinimoPg);

    if (linhasChips.length) {
      ctx.fillStyle = COR.cinza; fonte(ctx, 800, 18);
      escrever(ctx, "LAZER NO CONDOMÍNIO", M, y + 18, 0.12);
      y += 36;
    }
    linhasChips.forEach(function (linha) {
      var cx = M;
      linha.forEach(function (c) {
        ctx.fillStyle = COR.claro; ret(ctx, cx, y, c.w, 46, 6); ctx.fill();
        ctx.fillStyle = COR.preto; fonte(ctx, 800, 20);
        var s = c.s;
        while (medir(ctx, s, 0.12) > c.w - 36 && s.length > 3) s = s.slice(0, -2) + "…";
        escrever(ctx, s, cx + 18, y + 31, 0.12);
        cx += c.w + 12;
      });
      y += 56;
    });
    if (linhasChips.length) y += 18;

    var topoPg = y + 4;
    if (duplo) {
      var w2 = (CW - 24) / 2;
      blocos.slice(0, 2).forEach(function (pg, i) { desenharPagamento(ctx, pg, M + i * (w2 + 24), topoPg, w2, altPg, true); });
    } else if (blocos.length) desenharPagamento(ctx, blocos[0], M, topoPg, CW, altPg, false);
    y = topoPg + altPg + 36;

    ctx.fillStyle = COR.cinza; fonte(ctx, 500, 21);
    linhasRodape.forEach(function (l) { escrever(ctx, l, M, y + 22); y += 33; });

    ctx.fillStyle = COR.preto; fonte(ctx, 900, 40);
    escrever(ctx, "Carlos Cavalcanti", M, assinaturaTopo + 34, -0.03);
    ctx.fillStyle = COR.cinza; fonte(ctx, 800, 16);
    escrever(ctx, "CRECI 331032  ·  @CARLOS_CAVALCANTI_IMOVEIS_", M, assinaturaTopo + 66, 0.16);
    ctx.restore();
  }

  /* ---------- dados do card (regras do card-dados.ts do painel) ---------- */
  var FASE_LONGA = { pronto: "Pronto para morar", obra: "Em obra", lancamento: "Na planta" };
  var LAZER = [["Piscina", /piscina/i], ["Sauna", /sauna/i], ["Academia", /academia|fitness|gin[áa]stica/i], ["Salão de festas", /sal[ãa]o de festas?/i],
    ["Espaço gourmet", /espa[çc]o gourmet/i], ["Churrasqueira", /churrasqueira/i], ["Playground", /playground/i], ["Brinquedoteca", /brinquedoteca/i],
    ["Salão de jogos", /sal[ãa]o de jogos/i], ["Quadra", /quadra/i], ["Pet place", /pet/i]];

  function dormitorios(u) {
    var t = (u.tipologia || "") + " " + (u.det || "");
    if (u.dm === "k") return { titulo: "", destaque: /studio|est[úu]dio/i.test(t) ? "Studio" : u.tipologia || "Studio" };
    var md = t.match(/(\d)\s*(?:dorm|quarto)/i);
    var d = u.dorm || (md ? +md[1] : 0) || +(u.dm || 0);
    var ms = t.match(/(\d)\s*su[íi]te/i);
    var s = u.suites != null ? u.suites : ms ? +ms[1] : /\bsu[íi]te\b/i.test(t) ? 1 : 0;
    if (!d) return { titulo: "", destaque: u.tipologia || "" };
    var dorms = d + " dorm" + (d > 1 ? "s" : "");
    if (!s) return { titulo: "", destaque: dorms };
    return { titulo: dorms, destaque: s + " suíte" + (s > 1 ? "s" : "") };
  }
  function vagas(v) {
    v = v == null ? "" : String(v);
    if (!v || v === "—" || /sem vaga/i.test(v)) return "";
    var n = v.match(/^(\d+)/);
    if (n) return n[1] + " vaga" + (+n[1] > 1 ? "s" : "");
    return "vaga " + v.toLowerCase();
  }
  function periodicas(fl) { return fl.anualQtd + " " + (fl.periodo === "semestral" ? "semestrais" : "anuais"); }
  function linhasEntrada(fl) {
    var l = [{ rotulo: "Entrada", valor: brl2(fl.entrada) }];
    if (fl.entradaQtd && fl.entradaQtd > 1) l.push({ rotulo: fl.entradaQtd + "× de" + (fl.entradaPrazos ? " (" + fl.entradaPrazos + ")" : ""), valor: brl2(fl.entrada / fl.entradaQtd) });
    return l;
  }
  function pagamentoDe(p, u) {
    var total = { totalRotulo: "Valor total", totalValor: u.valor ? brl2(u.valor) : "Sob consulta" };
    var fl = u.fluxo, linhas;
    if (fl && fl.parcQtd && fl.parcVal) {
      linhas = linhasEntrada(fl);
      if (fl.chaves) linhas.push({ rotulo: "Nas chaves", valor: brl2(fl.chaves) });
      if (fl.anualQtd && fl.anualVal) linhas.push({ rotulo: periodicas(fl) + " de", valor: brl2(fl.anualVal) });
      if (fl.unica) linhas.push({ rotulo: "Parcela única", valor: brl2(fl.unica) });
      if (fl.financiamento) linhas.push({ rotulo: "Financiamento bancário", valor: brl2(fl.financiamento) });
      return Object.assign({ rotulo: "Fluxo de pagamento · parcelamento direto", grande: brl2(fl.parcVal), sufixo: "por mês", sufixo2: "em " + fl.parcQtd + " parcelas", linhas: linhas }, total);
    }
    if (u.entrada) {
      linhas = [];
      if (u.financ) linhas.push({ rotulo: "Financiamento bancário", valor: brl2(u.financ) });
      if (u.chaves) linhas.push({ rotulo: "Nas chaves", valor: brl2(u.chaves) });
      if (u.parcela) linhas.push({ rotulo: "1ª parcela estimada (SAC)", valor: brl2(u.parcela) });
      if (u.renda && p.modalidade !== "direto") linhas.push({ rotulo: "Renda familiar a partir de", valor: brl2(u.renda) });
      return Object.assign({ rotulo: "Condição de pagamento · entrada", grande: brl2(u.entrada), sufixo: "de entrada", sufixo2: "", linhas: linhas }, total);
    }
    return { rotulo: "Valor de tabela", grande: u.valor ? brl2(u.valor) : "Sob consulta", sufixo: u.valor ? "valor de tabela" : "", sufixo2: "", linhas: [], totalRotulo: "", totalValor: "" };
  }
  function pagamentosDe(p, u) {
    var fl = u.fluxo;
    var temDireto = !!((fl && fl.parcQtd && fl.parcVal) || u.valorDireto);
    var temBanco = !!u.financ;
    if (!(temDireto && temBanco)) return [pagamentoDe(p, u)];
    var banco = {
      rotulo: "Financiamento bancário", grande: brl2(u.financ), sufixo: "financiado no banco", sufixo2: "",
      linhas: [].concat(u.entrada ? [{ rotulo: "Entrada", valor: brl2(u.entrada) }] : [], u.chaves && !fl ? [{ rotulo: "Nas chaves", valor: brl2(u.chaves) }] : []),
      totalRotulo: "Total", totalValor: u.valor ? brl2(u.valor) : ""
    };
    var totalDireto = u.valorDireto || u.valor;
    var direto = fl && fl.parcQtd && fl.parcVal ? {
      rotulo: "Direto com a construtora", grande: brl2(fl.parcVal), sufixo: "por mês · " + fl.parcQtd + " parcelas", sufixo2: "",
      linhas: [].concat(linhasEntrada(fl), fl.chaves ? [{ rotulo: "Nas chaves", valor: brl2(fl.chaves) }] : [], fl.anualQtd && fl.anualVal ? [{ rotulo: periodicas(fl) + " de", valor: brl2(fl.anualVal) }] : []),
      totalRotulo: "Total", totalValor: totalDireto ? brl2(totalDireto) : ""
    } : { rotulo: "Direto com a construtora", grande: brl2(totalDireto), sufixo: "valor total no direto", sufixo2: "", linhas: [], totalRotulo: "", totalValor: "" };
    return [banco, direto];
  }
  function diferencial(t) {
    t = t.trim();
    var p = t.match(/^(.{4,60}?)\s*\(([^()]+)\)$/);
    if (p) return { titulo: p[1], detalhe: p[2].charAt(0).toUpperCase() + p[2].slice(1) };
    var m = t.match(/^(.{4,40}?)\s*(?::|—|–| - |;)\s+(.+)$/) || (t.length > 38 ? t.match(/^(.{6,38}?),\s+(.+)$/) : null);
    if (!m) return { titulo: t, detalhe: "" };
    return { titulo: m[1], detalhe: m[2].charAt(0).toUpperCase() + m[2].slice(1) };
  }
  function frenteMar(u, p) {
    if (u.posicao) return /^frente mar/i.test(u.posicao);
    if (u.frenteMarOrigem || p.frenteMar || /castelo branco/i.test(p.endereco || "")) return true;
    return /frente (ao |para o |pro )?mar|p[ée] na areia/i.test([p.nome, u.vista, u.tipologia, u.det].join(" "));
  }
  function cardDe(p, u) {
    var dt = dormitorios(u), titulo = dt.titulo, destaque = dt.destaque;
    var lazer = (p.lazer && p.lazer.length ? p.lazer : LAZER.filter(function (l) { return l[1].test([u.det, (p.diferenciais || []).join(" ")].join(" ")); }).map(function (l) { return l[0]; })).slice(0, 8);
    var area = u.area ? u.area.toLocaleString("pt-BR", { maximumFractionDigits: 2 }) + " m²" : "";
    var areaNoTitulo = !titulo && !!destaque && !!area && u.dm !== "k";
    if (areaNoTitulo) { titulo = destaque; destaque = area; }
    var fase = u.fase || p.fase || "obra";
    var entregaTxt = p.entrega || u.entregaUnidade || "";
    var sub = [fase !== "pronto" ? FASE_LONGA[fase] : "", areaNoTitulo || !u.area ? "" : Math.round(u.area) + " m²", vagas(u.vagas)];
    if (frenteMar(u, p)) sub.push("frente mar");
    else if (u.vistaMar) sub.push("vista mar");
    else if (lazer.length >= 5) sub.push("lazer completo");
    var entrega = entregaTxt && fase !== "pronto" ? " · entrega " + entregaTxt : "";
    var local = [p.bairro, p.cidade || "Praia Grande"].filter(Boolean).join(" · ");
    var data = "";
    [u.tabela].concat(p.tabelas ? Object.keys(p.tabelas).map(function (k) { return p.tabelas[k]; }) : []).some(function (c) {
      var mm = c && String(c).match(/\d{2}\/\d{2}\/\d{4}/);
      if (mm) data = mm[0];
      return !!mm;
    });
    var un = String(u.unidade == null ? "" : u.unidade).trim();
    var numero = un && un !== "—" ? (/^\d/.test(un) ? "Apto " : "") + un + " · " : "";
    var faseTxt = fase === "pronto" ? "Imóvel pronto." : fase === "obra" ? "Imóvel em obra" + entrega.replace(" · ", ", ") + "." : "Na planta" + entrega.replace(" · ", ", ") + ".";
    var estimativa = !u.fluxo && u.parcela ? " Parcela e renda estimadas (SAC, Caixa SBPE), sujeitas à análise de crédito." : "";
    return {
      etiqueta: numero + (fase !== "pronto" && entregaTxt ? local + " · Entrega " + entregaTxt : local + " · " + FASE_LONGA[fase]),
      titulo: titulo, destaque: destaque, subtitulo: sub.filter(Boolean).join(" · "), lazer: lazer,
      diferenciais: (p.diferenciais || []).filter(function (x) { return !/comiss|^pronto para morar$|^\s*$/i.test(x); }).slice(0, 3).map(diferencial),
      pagamentos: pagamentosDe(p, u),
      rodape: faseTxt + estimativa + " Valores sujeitos a alteração." + (data ? " Fonte: tabela de preços (" + data + ")." : " Fonte: tabela de preços.")
    };
  }

  function carregarImg(src) {
    return new Promise(function (ok) {
      var i = new Image();
      i.onload = function () { ok(i); };
      i.onerror = function () { ok(null); };
      i.src = src;
    });
  }

  /** Desenha o card da unidade num canvas e devolve o canvas. */
  window.cardDaUnidade = function (p, u, fotosUrls) {
    return carregarFontes().then(function () {
      return Promise.all((fotosUrls || []).slice(0, 6).map(carregarImg));
    }).then(function (imgs) {
      var tela = document.createElement("canvas");
      tela.width = LARGURA; tela.height = ALTURA;
      desenharCard(tela.getContext("2d"), cardDe(p, u), imgs.filter(Boolean));
      return tela;
    });
  };
})();
