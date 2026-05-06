from flask import Flask, request, redirect
import uuid
import re
import sqlite3
import requests
from bs4 import BeautifulSoup
import os

app = Flask(__name__)

AMAZON_TAG = "seucodigo-20"

# =========================
# BANCO
# =========================
conn = sqlite3.connect("banco.db", check_same_thread=False)

conn.execute("""
CREATE TABLE IF NOT EXISTS produtos (
    id TEXT PRIMARY KEY,
    slug TEXT UNIQUE,
    url_original TEXT UNIQUE,
    url_afiliado TEXT,
    nome TEXT,
    preco REAL,
    preco_anterior REAL,
    cliques INTEGER DEFAULT 0
)
""")

# =========================
# FUNÇÕES
# =========================

def to_float(valor):
    try:
        return float(valor)
    except:
        return 0.0

def limpar_preco(preco_str):
    preco = re.sub(r"[^\d,]", "", str(preco_str)).replace(",", ".")
    return to_float(preco)

def gerar_slug(nome):
    slug = re.sub(r'[^a-z0-9]+', '-', nome.lower())
    return slug[:40] if slug else str(uuid.uuid4())[:6]

def gerar_link_afiliado(url):
    if "amazon" in url:
        if "tag=" not in url:
            if "?" in url:
                return url + "&tag=" + AMAZON_TAG
            else:
                return url + "?tag=" + AMAZON_TAG
    return url

def extrair_info(url):
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(url, headers=headers, timeout=10)
        soup = BeautifulSoup(r.text, "html.parser")

        if "amazon" in url:
            titulo = soup.select_one("#productTitle")
            preco = soup.select_one(".a-price .a-offscreen")

            nome = titulo.get_text().strip() if titulo else "Produto"
            preco = limpar_preco(preco.get_text() if preco else "0")

            return nome[:80], preco

        elif "mercadolivre" in url:
            titulo = soup.select_one("h1")
            preco = soup.select_one(".andes-money-amount__fraction")

            nome = titulo.get_text().strip() if titulo else "Produto"
            preco = limpar_preco(preco.get_text() if preco else "0")

            return nome[:80], preco

        return "Produto", 0.0

    except:
        return "Produto", 0.0

# =========================
# ROTAS
# =========================

@app.route("/")
def home():
    return """
    <h2>🔥 Gerador de Ofertas</h2>
    <form action="/gerar">
        <input name="url" placeholder="Cole o link aqui" style="width:400px">
        <button type="submit">Gerar</button>
    </form>
    """

@app.route("/gerar")
def gerar():
    url = request.args.get("url")

    nome, preco = extrair_info(url)
    preco = to_float(preco)

    slug = gerar_slug(nome)
    link_afiliado = gerar_link_afiliado(url)

    cur = conn.execute("SELECT preco FROM produtos WHERE url_original=?", (url,))
    row = cur.fetchone()

    preco_anterior = to_float(row[0]) if row else preco

    desconto = 0.0
    if preco_anterior > 0:
        desconto = ((preco_anterior - preco) / preco_anterior) * 100

    eh_promocao = desconto >= 20

    conn.execute("""
    INSERT OR REPLACE INTO produtos 
    (id, slug, url_original, url_afiliado, nome, preco, preco_anterior)
    VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (str(uuid.uuid4()), slug, url, link_afiliado, nome, preco, preco_anterior))
    conn.commit()

    base_url = request.host_url
    link_curto = f"{base_url}p/{slug}"

    if eh_promocao:
        mensagem = f"""🔥 SUPER PROMOÇÃO

📦 {nome}
💰 De: R$ {preco_anterior:.2f}
💸 Por: R$ {preco:.2f}
📉 Desconto: {desconto:.0f}%

👉 COMPRAR AGORA:
{link_curto}
"""
    else:
        mensagem = f"""📦 {nome}
💰 R$ {preco:.2f}

👉 Ver produto:
{link_curto}
"""

    return f"""
    <h3>🔗 Link curto:</h3>
    <a href="{link_curto}" target="_blank">{link_curto}</a>

    <h3>📢 Mensagem:</h3>
    <pre id="msg">{mensagem}</pre>

    <button onclick="copiar()">📋 Copiar</button>

    <script>
    function copiar() {{
        navigator.clipboard.writeText(document.getElementById('msg').innerText);
        alert("Copiado!");
    }}
    </script>
    """

@app.route("/p/<slug>")
def redirecionar(slug):
    cur = conn.execute("SELECT id, url_afiliado, cliques FROM produtos WHERE slug=?", (slug,))
    produto = cur.fetchone()

    if produto:
        id, url, cliques = produto
        conn.execute("UPDATE produtos SET cliques=? WHERE id=?", (cliques + 1, id))
        conn.commit()
        return redirect(url)

    return "Link não encontrado"

# =========================
# RODAR EM PRODUÇÃO
# =========================

port = int(os.environ.get("PORT", 5000))
app.run(host="0.0.0.0", port=port)