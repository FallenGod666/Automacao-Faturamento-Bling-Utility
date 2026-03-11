import requests
import json
import base64
import webbrowser
from urllib.parse import urlparse, parse_qs
from http.server import BaseHTTPRequestHandler, HTTPServer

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

class OAuthHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass # Ignora logs para deixar o terminal limpo

    def do_GET(self):
        parsed_path = urlparse(self.path)
        
        # Ignora pedidos de favicon
        if parsed_path.path == '/favicon.ico':
            self.send_response(204)
            self.end_headers()
            return
            
        if 'code' in parse_qs(parsed_path.query):
            self.server.auth_code = parse_qs(parsed_path.query)['code'][0]
            self.send_response(200)
            self.send_header('Content-type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(b"<html><body style='font-family:sans-serif;text-align:center;padding-top:50px;'><h1>Autoriza&ccedil;&atilde;o conclu&iacute;da!</h1><p>O token foi capturado com sucesso.</p><p>V&aacute; para o terminal, voc&ecirc; j&aacute; pode fechar esta aba.</p></body></html>")
        else:
            self.send_response(400)
            self.send_header('Content-type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(b"<html><body style='font-family:sans-serif;text-align:center;padding-top:50px;'><h1>Erro na Autoriza&ccedil;&atilde;o!</h1><p>N&atilde;o foi poss&iacute;vel encontrar o c&oacute;digo de autoriza&ccedil;&atilde;o na URL.</p></body></html>")

def get_new_token():
    # 1. Monta a URL
    auth_url = (f"https://www.bling.com.br/Api/v3/oauth/authorize?"
                f"response_type=code&client_id={CLIENT_ID}&"
                f"redirect_uri={REDIRECT_URI}&scope={SCOPES}&state=setup_manual")

    print("\n" + "="*60)
    print("PASSO 1: Abrindo o link no seu navegador para AUTORIZAR...")
    print("-" * 60)
    print(auth_url)
    print("-" * 60)
    
    # Abre o navegador automaticamente
    webbrowser.open(auth_url)

    print("\nPASSO 2: Aguardando autorização e redirecionamento...")
    print("Autorize o aplicativo no navegador. O código será capturado de forma automática.")
    print("Pode dar 'site não pode ser alcançado' se a porta 80 já estiver ocupada no seu PC. Nesse caso nós faremos manualmente.")
    
    parsed_redirect = urlparse(REDIRECT_URI)
    host = parsed_redirect.hostname or 'localhost'
    port = parsed_redirect.port or 80

    authorization_code = None

    try:
        class ReusableTCPServer(HTTPServer):
            allow_reuse_address = True

        server = ReusableTCPServer((host, port), OAuthHandler)
        server.auth_code = None
        server.timeout = 60 # Evita que a thread do servidor trave indefinidamente
        
        while not server.auth_code:
            server.handle_request() # Bloqueia até haver um requisição
            
        authorization_code = server.auth_code
        server.server_close()
        
    except (PermissionError, OSError) as e:
        print(f"\n[AVISO] A porta local {port} pode estar bloqueada/em uso no seu computador ({e}).")
        print("Tudo bem, a automação falhou, mas podemos fazer manualmente:")
        
    if not authorization_code:
        url_retorno = input("\n[FALHA AUTOMÁTICA] Cole a URL completa após a autorização aqui: ").strip()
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