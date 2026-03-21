import requests
import json
import pandas as pd
import os
import base64
import time
from datetime import datetime
import threading

class BlingAutomationV3:
    def __init__(self):
        self.load_config()
        self.base_url = "https://www.bling.com.br/Api/v3"
        self.log_file = "pedidos_sem_rastreio.xlsx"

        self.ultimo_despacho_dia = None
        self.executando = True

        # Inicia a thread em background para verificação de horário (18h)
        t_horario = threading.Thread(target=self.loop_verificacao_horario)
        t_horario.daemon = True
        t_horario.start()

    def loop_verificacao_horario(self):
        while self.executando:
            agora = datetime.now()
            # Verifica se é 18 horas e se já não rodou hoje
            if agora.hour == 18 and self.ultimo_despacho_dia != agora.date():
                self.ultimo_despacho_dia = agora.date()
                print("\n[ROBÔ] ⏰ 18:00 detectado! Iniciando rotina de Despacho Automático...")
                
                # Executa o despacho em background para não travar
                t_despacho = threading.Thread(target=self.executar_despacho_18h)
                t_despacho.daemon = True
                t_despacho.start()
            
            # Checa a cada 10 minutos (600 segundos)
            time.sleep(600)

    def executar_despacho_18h(self):
        id_verificado = self.ids.get('verificado')
        id_expedido = self.ids.get('expedido')
        
        if not id_verificado or not id_expedido:
            print("[ROBÔ] ❌ Falha no despacho 18h: IDs de situação não configurados (verificado/expedido).")
            return
            
        pagina = 1
        total_despachados = 0
        print(f"[ROBÔ] 🔎 Buscando pedidos com status Verificado (ID: {id_verificado})...")
        
        while True:
            endpoint = f"pedidos/vendas?idSituacao={id_verificado}&limite=100&pagina={pagina}"
            resp = self.request('GET', endpoint)
            
            if not resp or resp.status_code != 200:
                break
                
            data = resp.json()
            pedidos_lista = data.get('data', [])
            
            if not pedidos_lista:
                break
                
            p_processados_nesta_pagina = 0
            for p in pedidos_lista:
                id_pedido = p['id']
                numero = p['numero']
                
                if self.mudar_situacao(id_pedido, p, id_expedido):
                    print(f"   [{numero}] Mapeado para Despachado (Auto 18h).")
                    total_despachados += 1
                    p_processados_nesta_pagina += 1
                time.sleep(0.3)
                
            # Se não moveu ninguém, incrementa página para evitar loop infinito
            if p_processados_nesta_pagina == 0:
                pagina += 1
                
            if len(pedidos_lista) < 100:
                break
                
        print(f"[ROBÔ] ✅ Rotina 18:00 concluída! {total_despachados} pedidos movidos para Despachado.")

    def load_config(self):
        with open('config.json', 'r', encoding='utf-8') as f:
            self.config = json.load(f)
        self.ids = self.config['ids_situacao']
        self.mapa_lojas = {str(k): v for k, v in self.config.get('mapa_lojas', {}).items()}

    def get_token(self):
        try:
            with open('tokens.json', 'r') as f:
                return json.load(f)['access_token']
        except Exception:
            print("ERRO: tokens.json não encontrado. Rode o setup_auth.py")
            exit()

    def refresh_token(self):
        print("   Renovando token...")
        try:
            with open('tokens.json', 'r') as f:
                tokens = json.load(f)
            
            refresh_token = tokens['refresh_token']
            credentials = f"{self.config['client_id']}:{self.config['client_secret']}"
            encoded_credentials = base64.b64encode(credentials.encode()).decode()

            url = f"{self.base_url}/oauth/token"
            payload = {'grant_type': 'refresh_token', 'refresh_token': refresh_token}
            headers = {'Authorization': f'Basic {encoded_credentials}', 'Content-Type': 'application/x-www-form-urlencoded'}

            response = requests.post(url, data=payload, headers=headers)
            
            if response.status_code == 200:
                new_tokens = response.json()
                with open('tokens.json', 'w') as f:
                    json.dump(new_tokens, f)
                return new_tokens['access_token']
            else:
                print(f"Falha ao renovar token: {response.text}")
                exit()
        except Exception as e:
            print(f"Erro crítico na renovação: {e}")
            exit()

    def request(self, method, endpoint, data=None):
        token = self.get_token()
        
        if not endpoint.startswith("http"):
            url = f"{self.base_url}/{endpoint}"
        else:
            url = endpoint

        headers = {
            'Authorization': f'Bearer {token}', 
            'Accept': 'application/json',
            'Content-Type': 'application/json'
        }
        
        try:
            if method == 'GET': 
                resp = requests.get(url, headers=headers)
            elif method == 'PATCH': 
                resp = requests.patch(url, headers=headers, json=data)
            elif method == 'PUT': 
                resp = requests.put(url, headers=headers, json=data)
            elif method == 'POST': 
                resp = requests.post(url, headers=headers, json=data)
            
            if resp is not None and resp.status_code == 401:
                token = self.refresh_token()
                headers['Authorization'] = f'Bearer {token}'
                if method == 'GET': resp = requests.get(url, headers=headers)
                elif method == 'PATCH': resp = requests.patch(url, headers=headers, json=data)
                elif method == 'PUT': resp = requests.put(url, headers=headers, json=data)
                elif method == 'POST': resp = requests.post(url, headers=headers, json=data)
            
            return resp

        except Exception as e:
            print(f"   [ERRO DE CONEXÃO]: {e}")
            return None

    def log_taxas(self, pedido):
        taxas = pedido.get('taxas')
        if not taxas: return
        
        num = pedido.get('numero')
        comissao = taxas.get('taxaComissao', 0)
        frete = taxas.get('custoFrete', 0)
        base = taxas.get('valorBase', 0)
        
        try:
            novo_dado = {
                'data': [datetime.now().strftime("%Y-%m-%d %H:%M")],
                'numero do pedido': [num],
                'comissao': [comissao],
                'custo frete': [frete],
                'valor base': [base]
            }
            df_novo = pd.DataFrame(novo_dado)
            taxas_file = "Taxas.xlsx"
            
            if os.path.exists(taxas_file):
                try:
                    df_existente = pd.read_excel(taxas_file)
                    if not df_existente.empty and num in df_existente['numero do pedido'].values: return
                    df_final = pd.concat([df_existente, df_novo], ignore_index=True)
                except: df_final = df_novo
            else:
                df_final = df_novo
            
            df_final.to_excel(taxas_file, index=False)
        except Exception as e:
            print(f"   [ERRO] Falha ao salvar taxas do pedido {num}: {e}")

    def log_sem_rastreio(self, pedido, loja_nome):
        print(f"   -> S/ Rastreio ({loja_nome}). Logando...")
        sku_list = [item.get('codigo', '?') for item in pedido.get('itens', [])]
        
        novo_dado = {
            'Pedido': [pedido['numero']],
            'Loja': [loja_nome],
            'SKUs': [", ".join(sku_list)],
            'Data': [datetime.now().strftime("%Y-%m-%d %H:%M")]
        }
        df_novo = pd.DataFrame(novo_dado)

        if os.path.exists(self.log_file):
            df_existente = pd.read_excel(self.log_file)
            if not df_existente.empty and pedido['numero'] in df_existente['Pedido'].values:
                return 
            df_final = pd.concat([df_existente, df_novo], ignore_index=True)
        else:
            df_final = df_novo
            
        df_final.to_excel(self.log_file, index=False)

    def extrair_rastreio_ou_servico(self, pedido):
        transporte = pedido.get('transporte', {})
        
        cod = transporte.get('codigoRastreamento')
        if cod and str(cod).strip() != "": return str(cod)
        
        volumes = transporte.get('volumes', [])
        if volumes and len(volumes) > 0:
            vol = volumes[0]
            cod_vol = vol.get('codigoRastreamento')
            if cod_vol and str(cod_vol).strip() != "": return str(cod_vol)
            
            servico = vol.get('servico', '')
            if servico and str(servico).strip() != "":
                return f"SRV: {servico}"
        
        etiqueta = transporte.get('etiqueta', {})
        cod_eti = etiqueta.get('codigo')
        if cod_eti and str(cod_eti).strip() != "": return str(cod_eti)
        
        return None

    def limpar_payload(self, pedido_obj):
        copia = pedido_obj.copy()
        if 'parcelas' in copia: del copia['parcelas']
        if 'notaFiscal' in copia: del copia['notaFiscal']
        if 'tributacao' in copia: del copia['tributacao']
        return copia

    def mudar_situacao(self, id_p, pedido_obj, id_s):
        endpoint = f"pedidos/vendas/{id_p}" 
        payload = self.limpar_payload(pedido_obj)
        payload['situacao'] = {"id": id_s}
        
        resp = self.request('PUT', endpoint, data=payload)
        
        if resp is None:
            print(f"   [ERRO FATAL] Sem resposta.")
            return

        if resp.status_code in [200, 204]:
            print(f"   [SUCESSO] Status alterado para {id_s}")
        else:
            print(f"   [ERRO PUT STATUS] Cód: {resp.status_code}")
            try:
                msg = resp.json()['error']['fields'][0]['msg']
                print(f"   MSG: {msg}")
            except:
                print(f"   MSG: {resp.text[:150]}")

    # === LÓGICA DE DESCONTO: CALCULA EM R$ -> APLICA EM % NO PRIMEIRO ITEM ===
    def aplicar_desconto(self, id_p, pedido_obj, perc_config):
        endpoint = f"pedidos/vendas/{id_p}"
        payload = self.limpar_payload(pedido_obj)

        # 1. Total Produtos
        total_produtos = float(payload.get('totalProdutos', 0))
        if total_produtos == 0:
            print("   [AVISO] Total de produtos zerado. Pulando desconto.")
            return

        # 2. Ler Desconto da Plataforma
        try:
            desc_raw = payload.get('desconto', {}).get('valor', 0)
            desconto_plataforma = float(desc_raw)
        except:
            desconto_plataforma = 0.0

        # === REGRA %: SE A PLATAFORMA JÁ DEU O % DO CONFIG, NÃO FAZ NADA ===
        porcentagem_existente = (desconto_plataforma / total_produtos) * 100
        
        if porcentagem_existente >= perc_config:
            print(f"   [REGRA %] Plataforma deu {porcentagem_existente:.2f}%. Config pede {perc_config}%.")
            print(f"   [SKIP] Desconto da plataforma já é suficiente.")
            return

        # 3. Matemática do Limite 30% (EM REAIS)
        limite_30_porcento_reais = total_produtos * 0.30
        saldo_disponivel_reais = limite_30_porcento_reais - desconto_plataforma
        
        if saldo_disponivel_reais < 0: saldo_disponivel_reais = 0.0

        print(f"   [MATEMÁTICA] Prod: {total_produtos:.2f} | Plat Já Deu: {desconto_plataforma:.2f} ({porcentagem_existente:.1f}%)")
        print(f"   [MATEMÁTICA] Saldo até 30% (R$): {saldo_disponivel_reais:.2f}")

        # 4. Calcular quanto queremos dar em REAIS (Baseado na % do Config)
        desconto_ideal_reais = total_produtos * (perc_config / 100.0)
        
        # 5. Ajustar pelo Teto de 30% (Tudo em Reais)
        if desconto_ideal_reais > saldo_disponivel_reais:
            desconto_final_reais = saldo_disponivel_reais
            print(f"   [AJUSTE] Config (R$ {desconto_ideal_reais:.2f}) ultrapassa limite. Reduzido para teto: R$ {desconto_final_reais:.2f}")
        else:
            desconto_final_reais = desconto_ideal_reais
            print(f"   [CALC] Aplicando valor alvo: R$ {desconto_final_reais:.2f}")

        if desconto_final_reais <= 0.01:
            print("   [SKIP] Valor final calculado é zero.")
            return

        # 6. APLICAR NO PRIMEIRO ITEM (CONVERTENDO R$ -> %)
        itens = payload.get('itens', [])
        if len(itens) > 0:
            item_alvo = itens[0]
            
            # Pega valor unitário do item
            valor_item = float(item_alvo.get('valor', 0))
            
            if valor_item == 0:
                print("   [ERRO] Valor do item é zero. Impossível aplicar %.")
                return

            # CÁLCULO DA PORCENTAGEM NECESSÁRIA PARA O ITEM
            # Regra de 3: Se o item custa X, quantos % preciso dar para abater o valor Y (desconto_final_reais)?
            porcentagem_item = (desconto_final_reais / valor_item) * 100
            
            # Se a porcentagem passar de 100% (desconto maior que o item), limitamos a 100%
            if porcentagem_item > 100:
                porcentagem_item = 100.0
                print("   [AVISO] Desconto total maior que o valor do primeiro item. Limitado a 100%.")

            # Aplica a PORCENTAGEM
            item_alvo['desconto'] = round(porcentagem_item, 2)
            
            print(f"   [APLICANDO] Inserindo {porcentagem_item:.2f}% no Item 1 para descontar R$ {desconto_final_reais:.2f}")
            
            # Atualiza
            itens[0] = item_alvo
            payload['itens'] = itens
        else:
            print("   [ERRO] Pedido sem itens.")
            return

        # Envia via PUT
        resp = self.request('PUT', endpoint, data=payload)
        
        if resp is None: return

        if resp.status_code in [200, 204]:
            print(f"   [SUCESSO] Desconto aplicado.")
        else:
            print(f"   [ERRO PUT DESCONTO] Cód: {resp.status_code}")
            try:
                msg = resp.json()['error']['fields'][0]['msg']
                print(f"   MSG: {msg}")
            except:
                print(f"   MSG: {resp.text[:150]}")

    def gerar_nfe(self, id_p):
        r = self.request('POST', f"pedidos/vendas/{id_p}/gerar-nfe")
        if r and r.status_code in [200, 201]: 
            print("   NF-e Gerada.")
        else: 
            msg = r.text if r else "Sem Resposta"
            print(f"   Erro NF-e: {msg}")

    def processar_pedidos(self):
        pagina = 1
        print("=== INICIANDO AUTOMAÇÃO DE FATURAMENTO ===")

        while True:
            print(f"\nLendo página {pagina} de pedidos em aberto...")
            endpoint = f"pedidos/vendas?idSituacao={self.ids['em_aberto']}&limite=100&pagina={pagina}"
            resp = self.request('GET', endpoint)
            
            if not resp or resp.status_code != 200:
                print("Fim da lista ou erro na busca.")
                break
                
            data = resp.json()
            pedidos_lista = data.get('data', [])
            
            if not pedidos_lista:
                print("Nenhum pedido encontrado nesta página. Finalizando.")
                break

            print(f"Processando {len(pedidos_lista)} pedidos...")

            for p_resumo in pedidos_lista:
                id_pedido = p_resumo['id']
                numero = p_resumo['numero']
                
                # Busca detalhes (GET)
                r_det = self.request('GET', f"pedidos/vendas/{id_pedido}")
                if not r_det or r_det.status_code != 200: continue
                
                pedido = r_det.json().get('data')
                
                loja_id = str(pedido.get('loja', {}).get('id', '0'))
                nome_loja = self.mapa_lojas.get(loja_id, 'Desconhecido')
                
                print(f"Pedido {numero} | Loja: {nome_loja} (ID: {loja_id})")

                # === HORÁRIO DE CORTE ===
                hora_atual = datetime.now().hour
                corte = int(self.config.get('horario_corte', {}).get(nome_loja, 0))
                if 0 < corte <= hora_atual < 18:
                    print(f"   [PAUSADO] O Canal {nome_loja} atingiu o horário de corte ({corte}h).")
                    continue

                # REGRA 1: FULL
                if nome_loja == 'Full':
                    print(f"   [FULL] Movendo para Expedido.")
                    self.mudar_situacao(id_pedido, pedido, self.ids['expedido'])
                    self.log_taxas(pedido)
                    continue 

                # REGRA 2: DIRETO
                if nome_loja in ['Magalu', 'Amazon']:
                    print(f"   [DIRETO] {nome_loja}: Gerando NF-e.")
                    self.gerar_nfe(id_pedido)
                    self.log_taxas(pedido)
                    continue

                # REGRA 3: VALIDAÇÃO LOGÍSTICA
                dado_logistico = self.extrair_rastreio_ou_servico(pedido)
                validado = False

                if dado_logistico:
                    validado = True
                    print(f"   [OK] Logística Detectada: {dado_logistico}")
                
                if nome_loja == 'Shein':
                    validado = True
                    print("   [SHEIN] Isento de rastreio.")

                if not validado:
                    self.log_sem_rastreio(pedido, nome_loja)
                    continue 

                # REGRA 4: FATURAMENTO
                if nome_loja == 'Desconhecido':
                    print(f"   [ALERTA] ID de loja {loja_id} não mapeado.")
                    continue

                # 1. Muda Status
                self.mudar_situacao(id_pedido, pedido, self.ids['faturado_1'])
                self.log_taxas(pedido)
                time.sleep(1) 

                percentual = self.config['descontos_por_canal'].get(nome_loja, 0)
                
                if nome_loja == 'Mercado Livre':
                    desc_atual = float(pedido.get('desconto', {}).get('valor', 0))
                    if desc_atual > 0:
                        print(f"   Desconto ML já existe ({desc_atual}). Mantendo.")
                        percentual = 0 

                # VERIFICAÇÃO CNPJ: Não conceder desconto para Pessoa Jurídica
                contato = pedido.get('contato', {})
                tipo_pessoa = str(contato.get('tipoPessoa', '')).upper()
                doc = str(contato.get('numeroDocumento', '')).replace('.', '').replace('-', '').replace('/', '').strip()
                
                if tipo_pessoa == 'J' or len(doc) > 11:
                    print(f"   [CNPJ] Cliente PJ detectado (Documento: {doc}). Pulando desconto.")
                    percentual = 0

                if percentual > 0:
                    self.aplicar_desconto(id_pedido, pedido, percentual)
                
                # 2. Muda para Desconto Dado
                pedido['situacao'] = {"id": self.ids['desconto_dado']}
                self.mudar_situacao(id_pedido, pedido, self.ids['desconto_dado'])
                
                # 3. Gera Nota
                self.gerar_nfe(id_pedido)

            pagina += 1
            if len(pedidos_lista) < 100:
                break

if __name__ == "__main__":
    app = BlingAutomationV3()
    app.processar_pedidos()