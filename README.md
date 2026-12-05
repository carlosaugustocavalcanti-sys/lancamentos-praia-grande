# Lançamentos em Praia Grande

Site estático com os lançamentos em obras de Praia Grande: fotos, ficha, fluxo de pagamento, simulador e filtros. Separado do painel imobiliário.

- `scripts/extrair.py` lê as fichas de murraylancamentos.com.br e grava `dados/lancamentos.json` e `fotos/`.
- `scripts/painel.py` traz do painel imobiliário (estoque publicado no GitHub Pages) os prédios da aba Lançamentos que a Murray não tem; grava `dados/painel.json` e `fotos/painel/`.
- `scripts/construtoras.py` lê os sites das construtoras (hoje Arco-Íris-Mar): completa fotos e descrição dos prédios que já estão no site e cria o card dos que faltam.
- `scripts/gerar.py` gera `index.html` e `imoveis/<slug>/index.html` a partir dos dados e de `config.json`.
- `.github/workflows/atualizar.yml` roda os dois a cada 3 dias e publica no GitHub Pages.

Rodar local: `python3 -m venv .venv && .venv/bin/pip install pillow && .venv/bin/python scripts/extrair.py && .venv/bin/python scripts/gerar.py`

WhatsApp dos botões: preencha `whatsapp` em `config.json` (vazio = botões abrem o direct do Instagram).

## Books e fotos do OneDrive

`scripts/onedrive.py` lê a pasta `OneDrive/Outros/Lesan/Lançamentos` do Mac do Carlos e grava `books/`, `fotos/onedrive/` e `dados/onedrive.json`. Roda só no Mac (o GitHub Actions não enxerga o OneDrive); o `gerar.py` junta esses dados ao site. Para outro prédio, acrescente a pasta nas listas do começo do script e rode `.venv/bin/python scripts/onedrive.py` e depois `scripts/gerar.py`. O PyMuPDF (`pip install pymupdf`) é necessário só para esse script.
