import requests
import json

def diagnostico_situacao():
    print("=== DIAGNÓSTICO DE MUDANÇA DE SITUAÇÃO ===\n")

    # 1. Carregar Token
    try:
        with open('tokens.json', 'r') as f:
            token = json.load(f)['access_token']
    except:
        print("ERRO: tokens.json não encontrado.")
        return

    # ================= CONFIGURE AQUI =================
    ID_PEDIDO = "24997150602"  # <--- Coloque o ID (longo) de um pedido que está 'Em Aberto'
    ID_DESTINO = "10312"     # <--- Coloque o ID da situação de destino (ex: Faturado)
    # ==================================================

    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json',
        'Accept': 'application/json'
    }

    # URL do Pedido
    url = f"https://www.bling.com.br/Api/v3/pedidos/vendas/{ID_PEDIDO}"

    print(f"1. Buscando dados do pedido {ID_PEDIDO}...")
    resp_get = requests.get(url, headers=headers)
    
    if resp_get.status_code != 200:
        print(f"ERRO AO BUSCAR: {resp_get.text}")
        return

    pedido = resp_get.json()['data']
    print(f"   Pedido encontrado: {pedido['numero']} (Loja ID: {pedido.get('loja', {}).get('id')})")
    print(f"   Situação Atual: {pedido['situacao']['id']}")

    # TENTATIVA 1: PATCH (Método Leve)
    print(f"\n2. Tentando mover para {ID_DESTINO} usando PATCH...")
    payload_patch = {"situacao": {"id": int(ID_DESTINO)}}
    
    resp_patch = requests.patch(url, headers=headers, json=payload_patch)
    print(f"   Status HTTP: {resp_patch.status_code}")
    print(f"   Resposta: {resp_patch.text}")

    if resp_patch.status_code == 200 or resp_patch.status_code == 204:
        print("\n>>> SUCESSO COM PATCH! O problema no robô é o método usado.")
        return

    # TENTATIVA 2: PUT (Método Pesado - Enviando tudo de volta)
    print(f"\n3. Falha no PATCH. Tentando mover usando PUT (Payload limpo)...")
    
    # Limpeza básica para evitar erro 400
    payload_put = pedido.copy()
    if 'parcelas' in payload_put: del payload_put['parcelas']
    if 'notaFiscal' in payload_put: del payload_put['notaFiscal']
    if 'tributacao' in payload_put: del payload_put['tributacao']
    
    # Define nova situação
    payload_put['situacao'] = {"id": int(ID_DESTINO)}

    resp_put = requests.put(url, headers=headers, json=payload_put)
    print(f"   Status HTTP: {resp_put.status_code}")
    print(f"   Resposta: {resp_put.text}")

    if resp_put.status_code == 200 or resp_put.status_code == 204:
        print("\n>>> SUCESSO COM PUT! O robô precisa usar PUT para este pedido.")
    else:
        print("\n>>> FALHA TOTAL. Verifique se o ID_DESTINO existe no Bling e se o pedido não tem restrições (estoque, dados incompletos).")

if __name__ == "__main__":
    diagnostico_situacao()