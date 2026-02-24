import requests
import json
import os

def raio_x_id():
    # 1. Carregar Token
    try:
        if not os.path.exists('tokens.json'):
            print("Erro: tokens.json não encontrado.")
            return
        with open('tokens.json', 'r') as f:
            tokens = json.load(f)
            access_token = tokens['access_token']
    except Exception as e:
        print(f"Erro ao ler token: {e}")
        return

    # 2. Pedir o ID Longo
    print("\nATENÇÃO: Não digite o número do pedido (ex: 387194).")
    print("Digite o ID interno do sistema (ex: 24999486491).")
    id_pedido = input("Digite o ID do Pedido: ").strip()

    # 3. Endpoint Direto (Pega o objeto completo)
    url = f"https://www.bling.com.br/Api/v3/pedidos/vendas/{id_pedido}"
    headers = {
        'Authorization': f'Bearer {access_token}',
        'Accept': 'application/json'
    }

    print(f"Baixando dados completos do ID {id_pedido}...")
    resp = requests.get(url, headers=headers)
    
    if resp.status_code == 200:
        data = resp.json()
        pedido = data.get('data')

        if not pedido:
            print("ID não encontrado ou resposta vazia.")
            return

        # Foca no transporte
        transporte = pedido.get('transporte', {})
        
        print("\n" + "="*50)
        print("=== FOCO NO TRANSPORTE / SERVIÇO ===")
        print("="*50)
        print(json.dumps(transporte, indent=4, ensure_ascii=False))
        
        # Salva arquivo completo para garantir
        nome_arquivo = f"pedido_completo_{id_pedido}.json"
        with open(nome_arquivo, "w", encoding="utf-8") as f:
            json.dump(pedido, f, indent=4, ensure_ascii=False)
            
        print("\n" + "-"*50)
        print(f"Arquivo completo salvo em: {nome_arquivo}")
        print("Analise o JSON acima e me diga onde está o código que identifica ser FULL.")
        print("-"*50)

    else:
        print(f"Erro na requisição: {resp.status_code}")
        print(resp.text)

if __name__ == "__main__":
    raio_x_id()