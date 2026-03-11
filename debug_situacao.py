import requests
import json

try:
    with open('tokens.json', 'r') as f:
        token = json.load(f).get('access_token')
except:
    print("ERRO: tokens.json não encontrado. Rode o auth.py primeiro.")
    exit()

# Buscar os Módulos primeiro para descobrir o ID correto de Vendas na conta
url_modulos = "https://www.bling.com.br/Api/v3/situacoes/modulos"

headers = {
    'Authorization': f'Bearer {token}',
    'Accept': 'application/json'
}

print(f"Buscando a listagem de módulos para encontrar o de Vendas...")
res_modulos = requests.get(url_modulos, headers=headers)

if res_modulos.status_code == 200:
    modulos = res_modulos.json().get('data', [])
    id_vendas = None
    for m in modulos:
        if 'vendas' in str(m.get('nome', '')).lower():
            id_vendas = m.get('id')
            break
            
    if id_vendas:
        print(f"Módulo de Vendas encontrado! ID: {id_vendas}. Buscando situações...")
        url_situacoes = f"https://www.bling.com.br/Api/v3/situacoes/modulos/{id_vendas}"
        res_sit = requests.get(url_situacoes, headers=headers)
        if res_sit.status_code == 200:
            data = res_sit.json().get('data', [])
            print("="*60)
            print("LISTA DE SITUAÇÕES DISPONÍVEIS - PEDIDOS DE VENDA")
            print("="*60)
            for situacao in data:
                id_sit = situacao.get('id')
                nome = situacao.get('nome')
                cor = situacao.get('cor', 'N/A')
                print(f"ID: {str(id_sit).ljust(15)} | Nome: {str(nome).ljust(25)} | Cor: {cor}")
            print("="*60)
        else:
            print(f"Erro ao buscar situações do módulo ID {id_vendas}.")
            print(res_sit.text)
    else:
        print("Módulo de Vendas não encontrado na lista!")
        print(json.dumps(modulos, indent=2))
else:
    print(f"Erro ao buscar módulos. Status: {res_modulos.status_code}")
    print(res_modulos.text)
