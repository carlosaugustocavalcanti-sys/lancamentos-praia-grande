(function () {
  "use strict";
  var fmt = function (v) { return "R$ " + Math.round(v).toLocaleString("pt-BR"); };
  var normalizar = function (t) {
    return String(t || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]/g, "");
  };
  var num = function (s) { return Number(String(s || "").replace(/\D/g, "")) || 0; };

  // Campos em reais: formata enquanto digita
  document.querySelectorAll(".campo-r input").forEach(function (inp) {
    inp.addEventListener("input", function () {
      var n = num(inp.value);
      inp.value = n ? n.toLocaleString("pt-BR") : "";
    });
  });

  /* ---------- Vitrine: filtros ---------- */
  var grade = document.getElementById("grade");
  var filtros = document.getElementById("filtros");
  if (grade && filtros) {
    var cartoes = Array.prototype.slice.call(grade.querySelectorAll(".cartao"));
    var contagem = document.getElementById("contagem");
    var vazio = document.getElementById("vazio");
    var sel = function (n) { return filtros.querySelector('[name="' + n + '"]'); };
    var pag = function () { var r = filtros.querySelector('[name="pagamento"]:checked'); return r ? r.value : ""; };
    var marcarPag = function (v) { filtros.querySelectorAll('[name="pagamento"]').forEach(function (r) { r.checked = r.value === v; }); };
    var mar = function () { var r = filtros.querySelector('[name="mar"]:checked'); return r ? r.value : ""; };
    var marcarMar = function (v) { filtros.querySelectorAll('[name="mar"]').forEach(function (r) { r.checked = r.value === v; }); };
    var tipo = function () { var r = filtros.querySelector('[name="tipo"]:checked'); return r ? r.value : ""; };
    var marcarTipo = function (v) { filtros.querySelectorAll('[name="tipo"]').forEach(function (r) { r.checked = r.value === v; }); };
    var temPag = function (c, v) { return !v || (" " + c.dataset.pagamento + " ").indexOf(" " + v + " ") >= 0; };

    var aplicar = function () {
      var b = sel("bairro").value, d = sel("dorms").value, en = Number(sel("entrada").value || 0),
          eg = sel("entrega").value, dir = pag(), fm = mar(), tp = tipo(), ord = sel("ordem").value, fa = sel("fase").value, nm = normalizar(sel("nome").value);
      var visiveis = 0;
      cartoes.forEach(function (c) {
        var ok = (!b || c.dataset.bairro === b) &&
          (!d || c.dataset.dorms.split(",").indexOf(d) >= 0) &&
          (!en || Number(c.dataset.entrada) <= en) &&
          (!eg || c.dataset.entrega <= eg) &&
          temPag(c, dir) &&
          (!fm || c.dataset.frente === "1") &&
          (!tp || Number(c.dataset.coberturas) > 0) &&
          (!fa || c.dataset.fase === fa) &&
          (!nm || c.dataset.nome.indexOf(nm) >= 0);
        c.hidden = !ok;
        // com o filtro ligado, o prédio abre direto nas coberturas
        var a = c.querySelector(".cartao__link");
        a.href = a.getAttribute("href").split(/[?#]/)[0] + (tp ? "?tipo=cobertura#unidades" : "");
        if (ok) visiveis++;
      });
      var chave = {
        ordem: function (c) { return Number(c.dataset.ordem); },
        entrada: function (c) { return Number(c.dataset.entrada); },
        entrega: function (c) { return c.dataset.entrega; },
        mar: function (c) { return Number(c.dataset.mar); },
        area: function (c) { return -Number(c.dataset.area); }
      }[ord];
      cartoes.slice().sort(function (x, y) {
        var a = chave(x), z = chave(y);
        return a < z ? -1 : a > z ? 1 : 0;
      }).forEach(function (c) { grade.appendChild(c); });
      contagem.textContent = visiveis + (visiveis === 1 ? " empreendimento" : " empreendimentos");
      vazio.hidden = visiveis > 0;
      var q = new URLSearchParams();
      ["nome", "bairro", "dorms", "entrada", "entrega", "fase"].forEach(function (n) { if (sel(n).value) q.set(n, sel(n).value); });
      if (dir) q.set("pagamento", dir);
      if (fm) q.set("mar", fm);
      if (tp) q.set("tipo", tp);
      if (ord !== "ordem") q.set("ordem", ord);
      history.replaceState(null, "", (q.toString() ? "?" + q : location.pathname) + location.hash);
    };
    filtros.addEventListener("change", aplicar);
    sel("nome").addEventListener("input", aplicar);

    var limpar = function () { filtros.querySelectorAll("select").forEach(function (s) { s.selectedIndex = 0; }); sel("nome").value = ""; marcarPag(""); marcarMar(""); marcarTipo(""); aplicar(); };
    document.getElementById("limpar").addEventListener("click", limpar);
    document.getElementById("limpar2").addEventListener("click", limpar);

    // Busca do topo copia os valores para os filtros
    var busca = document.getElementById("busca");
    busca.addEventListener("submit", function (ev) {
      ev.preventDefault();
      ["nome", "bairro", "dorms", "entrada", "entrega"].forEach(function (n) { sel(n).value = busca.querySelector('[name="' + n + '"]').value; });
      aplicar();
      document.getElementById("lancamentos").scrollIntoView();
    });

    // Cartões de bairro
    document.querySelectorAll("[data-filtro-bairro]").forEach(function (a) {
      a.addEventListener("click", function () { limpar(); sel("bairro").value = a.dataset.filtroBairro; aplicar(); });
    });

    // Filtros vindos do endereço (?bairro=Aviação)
    var params = new URLSearchParams(location.search);
    var veio = false;
    ["nome", "bairro", "dorms", "entrada", "entrega", "fase", "ordem"].forEach(function (n) {
      if (params.get(n)) { sel(n).value = params.get(n); veio = true; }
    });
    // links antigos usavam ?direto=1 (direto) e ?direto=0 (banco)
    var pv = params.get("pagamento") || { "1": "direto", "0": "banco" }[params.get("direto")];
    if (pv === "direto" || pv === "banco") { marcarPag(pv); veio = true; }
    if (params.get("mar") === "frente") { marcarMar("frente"); veio = true; }
    if (params.get("tipo") === "cobertura") { marcarTipo("cobertura"); veio = true; }
    if (veio) aplicar();

    /* ---------- Imóvel ideal ---------- */
    var fi = document.getElementById("ideal-form");
    var res = document.getElementById("ideal-res");
    fi.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var f = new FormData(fi);
      var en = num(f.get("entrada")), me = num(f.get("mensal")), re = num(f.get("renda"));
      var d = f.get("dorms"), pr = f.get("prioridade"), dir = f.get("pagamento");
      var lista = cartoes.filter(function (c) {
        return (!en || Number(c.dataset.entrada) <= en) &&
          (!me || !Number(c.dataset.mensal) || Number(c.dataset.mensal) <= me) &&
          (!re || !Number(c.dataset.renda) || Number(c.dataset.renda) <= re) &&
          (!d || c.dataset.dorms.split(",").indexOf(d) >= 0) &&
          temPag(c, dir);
      });
      var k = { mar: function (c) { return Number(c.dataset.mar); }, entrada: function (c) { return Number(c.dataset.entrada); },
        entrega: function (c) { return c.dataset.entrega; }, area: function (c) { return -Number(c.dataset.area); } }[pr];
      lista.sort(function (x, y) { var a = k(x), z = k(y); return a < z ? -1 : a > z ? 1 : 0; });
      res.innerHTML = "";
      if (!lista.length) {
        res.innerHTML = "<p>Nenhum lançamento cabe nesses valores pelas tabelas publicadas. Fale com o Carlos: muitas construtoras negociam entrada e parcelas.</p>";
        return;
      }
      var p = document.createElement("p");
      p.textContent = lista.length + (lista.length === 1 ? " lançamento cabe" : " lançamentos cabem") + " no seu orçamento. Os " + Math.min(3, lista.length) + " mais indicados:";
      res.appendChild(p);
      var g = document.createElement("div");
      g.className = "grade";
      lista.slice(0, 3).forEach(function (c) { var n = c.cloneNode(true); n.hidden = false; g.appendChild(n); });
      res.appendChild(g);
      res.scrollIntoView({ block: "nearest" });
    });
  }

  /* ---------- Galeria ---------- */
  var gal = document.querySelector(".galeria");
  var visor = document.getElementById("visor");
  if (gal && visor) {
    var fotos = JSON.parse(gal.dataset.fotos);
    var atual = 0;
    var img = visor.querySelector("img");
    var cont = visor.querySelector(".visor__cont");
    var principal = gal.querySelector(".galeria__principal img");
    var mostrar = function (i) {
      atual = (i + fotos.length) % fotos.length;
      img.src = fotos[atual];
      cont.textContent = (atual + 1) + " de " + fotos.length;
    };
    var abrir = function (i) { mostrar(i); visor.hidden = false; document.body.style.overflow = "hidden"; visor.querySelector(".visor__fechar").focus(); };
    var fechar = function () { visor.hidden = true; document.body.style.overflow = ""; };
    gal.querySelector(".galeria__principal").addEventListener("click", function () { abrir(atual); });
    gal.querySelectorAll(".galeria__mini").forEach(function (b) {
      b.addEventListener("click", function () {
        atual = Number(b.dataset.i);
        principal.src = fotos[atual];
        gal.querySelectorAll(".galeria__mini").forEach(function (x) { x.classList.toggle("ativo", x === b); });
      });
    });
    visor.querySelector(".visor__fechar").addEventListener("click", fechar);
    visor.querySelector(".visor__ant").addEventListener("click", function () { mostrar(atual - 1); });
    visor.querySelector(".visor__prox").addEventListener("click", function () { mostrar(atual + 1); });
    visor.addEventListener("click", function (ev) { if (ev.target === visor) fechar(); });
    document.addEventListener("keydown", function (ev) {
      if (visor.hidden) return;
      if (ev.key === "Escape") fechar();
      if (ev.key === "ArrowLeft") mostrar(atual - 1);
      if (ev.key === "ArrowRight") mostrar(atual + 1);
    });
  }

  /* ---------- Unidades disponíveis ---------- */
  document.querySelectorAll(".unid").forEach(function (box) {
    var tbody = box.querySelector("tbody");
    var linhas = Array.prototype.slice.call(tbody.querySelectorAll("tr"));
    var cont = box.querySelector(".unid__cont");
    var mais = box.querySelector(".unid__mais");
    var ordem = box.querySelector(".unid__ordem select");
    var dm = "", todas = !mais;
    var desenhar = function () {
      var chave = ordem.value;
      linhas.sort(function (a, b) {
        if (chave === "andar") return Number(b.dataset.andar) - Number(a.dataset.andar) || Number(a.dataset.valor) - Number(b.dataset.valor);
        return Number(a.dataset[chave]) - Number(b.dataset[chave]);
      });
      var vis = 0;
      linhas.forEach(function (tr) {
        var ok = !dm || (dm === "cobertura" ? "cobertura" in tr.dataset : tr.dataset.dm === dm);
        if (ok) vis++;
        tr.hidden = !ok || (!todas && vis > 15);
        tbody.appendChild(tr);
      });
      cont.textContent = (dm ? vis + " de " + linhas.length : linhas.length) + (linhas.length === 1 ? " unidade" : " unidades") + (!todas && vis > 15 ? ", mostrando 15" : "");
      if (mais) mais.hidden = todas || vis <= 15;
    };
    box.querySelectorAll(".chip").forEach(function (c) {
      c.addEventListener("click", function () {
        dm = c.dataset.dm;
        box.querySelectorAll(".chip").forEach(function (x) { x.classList.toggle("ativo", x === c); x.setAttribute("aria-pressed", x === c); });
        desenhar();
      });
    });
    ordem.addEventListener("change", desenhar);
    if (mais) mais.addEventListener("click", function () { todas = true; desenhar(); });
    var cob = new URLSearchParams(location.search).get("tipo") === "cobertura" && box.querySelector('.chip[data-dm="cobertura"]');
    if (cob) cob.click(); else desenhar();
  });

  /* ---------- Card da unidade ("Quero esta") ---------- */
  var dlg = document.getElementById("card-dlg");
  var dadosCard = document.getElementById("dados-card");
  if (dlg && dadosCard && window.cardDaUnidade) {
    var dc = JSON.parse(dadosCard.textContent);
    var previa = dlg.querySelector(".card-dlg__previa img");
    var carregando = dlg.querySelector(".card-dlg__carregando");
    var baixar = dlg.querySelector(".card-dlg__baixar");
    var compartilhar = dlg.querySelector(".card-dlg__compartilhar");
    var arquivoAtual = null, urlAtual = null;
    dlg.querySelector(".card-dlg__fechar").addEventListener("click", function () { dlg.close(); });
    dlg.addEventListener("click", function (ev) { if (ev.target === dlg) dlg.close(); });
    dlg.addEventListener("close", function () { document.body.style.overflow = ""; });
    compartilhar.addEventListener("click", function () {
      if (arquivoAtual) navigator.share({ files: [arquivoAtual], title: dlg.querySelector(".card-dlg__tit").textContent }).catch(function () {});
    });
    document.querySelectorAll(".unid__card").forEach(function (b) {
      b.addEventListener("click", function () {
        var u = dc.unidades[Number(b.dataset.i)] || {};
        var nomeU = u.unidade ? "Unidade " + u.unidade : "Unidade";
        dlg.querySelector(".card-dlg__tit").textContent = nomeU + " · " + (dc.predio.nome || "");
        dlg.querySelector(".card-dlg__wa").href = b.dataset.wa;
        previa.hidden = true; carregando.hidden = false; carregando.textContent = "Montando o card…";
        baixar.removeAttribute("href"); compartilhar.hidden = true; arquivoAtual = null;
        if (urlAtual) { URL.revokeObjectURL(urlAtual); urlAtual = null; }
        document.body.style.overflow = "hidden";
        dlg.showModal();
        window.cardDaUnidade(dc.predio, u, dc.fotos).then(function (tela) {
          tela.toBlob(function (blob) {
            if (!blob) { carregando.textContent = "Não consegui montar o card. Tente de novo."; return; }
            var nomeArq = "card-" + dc.arquivo + (u.unidade ? "-unidade-" + String(u.unidade).replace(/[^0-9a-z]+/gi, "-") : "") + ".png";
            urlAtual = URL.createObjectURL(blob);
            previa.src = urlAtual; previa.hidden = false; carregando.hidden = true;
            baixar.href = urlAtual; baixar.download = nomeArq;
            try {
              arquivoAtual = new File([blob], nomeArq, { type: "image/png" });
              compartilhar.hidden = !(navigator.canShare && navigator.canShare({ files: [arquivoAtual] }));
            } catch (e) { compartilhar.hidden = true; }
          }, "image/png");
        });
      });
    });
  }

  /* ---------- Simulador do imóvel ---------- */
  var sim = document.querySelector(".sim");
  if (sim) {
    var s = JSON.parse(sim.dataset.sim);
    var form = sim.querySelector(".sim__form");
    var ol = sim.querySelector(".sim__etapas");
    var fim = sim.querySelector(".sim__fim");
    var meses = 0;
    if (s.entrega && s.entrega !== "9999-12") {
      var hoje = new Date(), a = Number(s.entrega.slice(0, 4)), m = Number(s.entrega.slice(5, 7));
      meses = Math.max(1, (a - hoje.getFullYear()) * 12 + (m - 1 - hoje.getMonth()));
    }
    var desenhar = function () {
      var f = new FormData(form);
      var hojeV = num(f.get("hoje")), mes = num(f.get("mes")), renda = num(f.get("renda")), fgts = num(f.get("fgts"));
      var preench = hojeV || mes || renda || fgts;
      var etapas = [];
      var st = function (ok, txtOk, txtFalta) { return preench ? { ok: ok, s: ok ? txtOk : txtFalta } : { ok: null, s: "" }; };
      if (s.entrada) {
        var r = st(hojeV >= s.entrada, "Cabe. Sobram " + fmt(hojeV - s.entrada) + ".", "Faltam " + fmt(s.entrada - hojeV) + ".");
        etapas.push({ q: "Na assinatura", t: "Entrada", v: fmt(s.entrada), r: r });
      }
      if (s.mensal) {
        var mesEq = s.mensal + (s.anual && s.anual_qtd ? (s.anual * s.anual_qtd) / Math.max(s.mensal_qtd, 1) : 0);
        var r2 = st(mes >= s.mensal, "Cabe no seu mês.", "Faltam " + fmt(s.mensal - mes) + " por mês.");
        etapas.push({ q: "Durante a obra", t: "Parcelas mensais", v: s.mensal_qtd + " × " + fmt(s.mensal), r: r2 });
        if (s.anual) {
          var guardaAnual = s.anual / 12;
          etapas.push({ q: "Durante a obra", t: "Parcelas anuais", v: s.anual_qtd + " × " + fmt(s.anual),
            r: preench ? { ok: mes >= s.mensal + guardaAnual, s: "Guarde cerca de " + fmt(guardaAnual) + " por mês para cada anual." } : { ok: null, s: "" } });
        }
      }
      if (s.chaves) {
        var sobraEntrada = Math.max(0, hojeV - s.entrada);
        var faltaChaves = Math.max(0, s.chaves - fgts - sobraEntrada);
        var porMes = meses ? faltaChaves / meses : faltaChaves;
        etapas.push({ q: "Na entrega das chaves", t: "Parcela das chaves", v: fmt(s.chaves),
          r: preench ? { ok: faltaChaves === 0, s: faltaChaves === 0 ? "Coberta pelo FGTS e pela sobra da entrada." : "Guarde cerca de " + fmt(porMes) + " por mês até a entrega." } : { ok: null, s: meses ? "Cerca de " + fmt(s.chaves / meses) + " por mês até a entrega." : "" } });
      }
      if (s.saldo) {
        var r4 = s.renda ? st(renda >= s.renda, "Renda dentro do indicado.", "Renda indicada: " + fmt(s.renda) + ". Pode somar mais de uma pessoa.") : { ok: null, s: "" };
        etapas.push({ q: "Após a entrega", t: s.direto ? "Saldo direto com a construtora" : "Saldo pelo banco", v: fmt(s.saldo), r: r4 });
      }
      ol.innerHTML = "";
      etapas.forEach(function (e, i) {
        var li = document.createElement("li");
        if (e.r.ok === true) li.className = "ok";
        if (e.r.ok === false) li.className = "falta";
        li.innerHTML = '<p class="q"></p><p class="t"></p><p class="v"></p><p class="s"></p>';
        li.querySelector(".q").textContent = (i + 1) + " · " + e.q;
        li.querySelector(".t").textContent = e.t;
        li.querySelector(".v").textContent = e.v;
        li.querySelector(".s").textContent = e.r.s;
        ol.appendChild(li);
      });
      if (!preench) { fim.textContent = ""; return; }
      var faltas = etapas.filter(function (e) { return e.r.ok === false; }).length;
      fim.innerHTML = faltas === 0
        ? "<strong>Pelos valores publicados, o plano cabe no seu orçamento.</strong> Peça a tabela para escolher a unidade."
        : "<strong>" + faltas + (faltas === 1 ? " etapa ainda não fecha" : " etapas ainda não fecham") + ".</strong> Dá para negociar entrada e parcelas com a construtora; o Carlos monta a condição com você.";
    };
    form.addEventListener("input", desenhar);
    desenhar();
  }
})();
