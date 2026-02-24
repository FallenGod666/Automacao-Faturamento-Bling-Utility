import requests
import json
import base64
from urllib.parse import urlparse, parse_qs

# ================= CONFIGURAÇÕES =================
# 1. Carrega credenciais
try:
    with open('config.json', 'r') as f:
        config = json.load(f)
        CLIENT_ID = config['client_id']
        CLIENT_SECRET = config['client_secret']
except:
    print("Erro: config.json não encontrado ou sem credenciais.")
    exit()

REDIRECT_URI = "http://localhost" 

# 3. Permissões de ESCRITA (Obrigatório para corrigir o erro 404)
SCOPES = "vendas:read vendas:write logistica:read logistica:write transporte:read transporte:write produtos:read contatos:read formas_pagamento:read"
# =================================================

def get_new_token():
    # 1. Monta a URL
    auth_url = (f"https://www.bling.com.br/Api/v3/oauth/authorize?"
                f"response_type=code&client_id={CLIENT_ID}&"
                f"redirect_uri={REDIRECT_URI}&scope={SCOPES}&state=setup_manual")

    print("\n" + "="*60)
    print("PASSO 1: Abra este link no navegador e AUTORIZE:")
    print("-" * 60)
    print(auth_url)
    print("-" * 60)

    print("\nPASSO 2: Após autorizar, você será redirecionado para uma página (pode dar erro de conexão, não tem problema).")
    print("Copie a URL COMPLETA da barra de endereços do navegador e cole abaixo.")
    
    url_retorno = input("\nCole a URL completa aqui: ").strip()

    # 2. Extrai o código da URL colada
    parsed_url = urlparse(url_retorno)
    code = parse_qs(parsed_url.query).get('code')

    if not code:
        print("\n[ERRO] Não consegui achar o código 'code=' na URL que você colou.")
        print("Certifique-se de copiar a URL inteira após a autorização.")
        return

    authorization_code = code[0]
    print(f"\nCódigo extraído: {authorization_code[:10]}...")

    # 3. Troca por Token
    print("Trocando código por token...")
    credentials = f"{CLIENT_ID}:{CLIENT_SECRET}"
    encoded_credentials = base64.b64encode(credentials.encode()).decode()

    token_url = "https://www.bling.com.br/Api/v3/oauth/token"
    payload = {
        'grant_type': 'authorization_code',
        'code': authorization_code,
        'redirect_uri': REDIRECT_URI
    }
    headers = {
        'Authorization': f'Basic {encoded_credentials}',
        'Content-Type': 'application/x-www-form-urlencoded'
    }

    response = requests.post(token_url, data=payload, headers=headers)

    if response.status_code == 200:
        tokens = response.json()
        with open('tokens.json', 'w') as f:
            json.dump(tokens, f)
        print("\n" + "="*60)
        print("SUCESSO TOTAL! Novo token com permissão de ESCRITA gerado.")
        print("Agora você pode rodar o main.py e o erro 404 vai sumir.")
        print("="*60)
    else:
        print(f"\n[ERRO] Falha ao gerar token: {response.text}")

if __name__ == "__main__":
    get_new_token()