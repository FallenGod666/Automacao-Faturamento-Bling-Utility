import requests
import json

def debug_estrutura():
    # 1. Carregar Token
    try:
        with open('tokens.json', 'r') as f:
            tokens = json.load(f)
            access_token = tokens['access_token']
    except:
        print("Erro: tokens.json não encontrado.")
        return

    # 2. Vamos olhar o pedido 384632 que deu "Desconhecido"
    numero_pedido = "384632" 
    
    url = f"https://www.bling.com.br/Api/v3/pedidos/vendas?numero={numero_pedido}"
    headers = {
        'Authorization': f'Bearer {access_token}',
        'Accept': 'application/json'
    }

    print(f"Baixando dados do pedido {numero_pedido}...")
    resp = requests.get(url, headers=headers)
    
    if resp.status_code == 200:
        data = resp.json()
        if not data.get('data'):
            print("Pedido não encontrado.")
            return

        pedido = data['data'][0]

        print("\n=== INVESTIGAÇÃO DE DADOS ===")
        
        # 1. Investigando a LOJA (Canal)
        print("\n[CAMPO LOJA]:")
        print(json.dumps(pedido.get('loja'), indent=4))

        # 2. Investigando o RASTREIO
        print("\n[CAMPO TRANSPORTE]:")
        transporte = pedido.get('transporte')
        print(json.dumps(transporte, indent=4))
        
        # 3. Investigando Nota Fiscal (às vezes o rastreio está lá)
        print("\n[CAMPO NOTA FISCAL]:")
        print(json.dumps(pedido.get('notaFiscal'), indent=4))

    else:
        print(f"Erro na requisição: {resp.status_code}")

if __name__ == "__main__":
    debug_estrutura()