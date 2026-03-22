import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import requests
import json
import threading
import time
import base64
from datetime import datetime, timedelta
import os
import pandas as pd
import concurrent.futures
import sys
import shutil
import updater

def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)

def ensure_local_files():
    """Garante que config.json e tokens.json existam na pasta do .exe, copiando os originais embutidos se necessário"""
    for f_name in ['config.json', 'tokens.json']:
        if not os.path.exists(f_name):
            try:
                bundled_file = resource_path(f_name)
                # Só copia se o arquivo embutido existir e não for o próprio arquivo local (pra não binar no dev)
                if os.path.exists(bundled_file) and bundled_file != os.path.abspath(f_name):
                    shutil.copy2(bundled_file, f_name)
            except Exception as e:
                print(f"Erro ao extrair {f_name}: {e}")

# ============================================================================
# TRAVA DE SEGURANÇA
# ============================================================================
URL_LICENCA = "https://gist.githubusercontent.com/FallenGod666/4dac32a4fa7155f91719777bef812de7/raw/f74eed1779554a0648abea45f631d7ba195a99da/gistfile1.txt"

class BlingAutomationWorker:
    def __init__(self, log_callback, update_status_callback, config_data):
        self.log = log_callback
        self.update_status = update_status_callback
        self.executando = False
        self.sefaz_offline_until = None
        self.config = config_data # Fixed missing config attribute
        self.base_url = "https://www.bling.com.br/Api/v3"
        self.log_file = "pedidos_sem_rastreio.xlsx"
        
        self.lock = threading.Lock()
        self.token_lock = threading.Lock()
        
        self.load_config()

    def log(self, msg):
        with self.lock:
            self.log_callback(msg)

    def load_config(self):
        try:
            with open('config.json', 'r', encoding='utf-8') as f:
                self.config = json.load(f)
            self.ids = self.config['ids_situacao']
            self.mapa_lojas = {str(k): v for k, v in self.config.get('mapa_lojas', {}).items()}
        except Exception as e:
            self.log(f"ERRO CRÍTICO: Não foi possível ler config.json: {e}")
            self.executando = False

    def verificar_licenca(self):
        self.log("Verificando licença...")
        try:
            r = requests.get(f"{URL_LICENCA}?t={int(time.time())}", timeout=10)
            if "ATIVO" in r.text:
                return True
            else:
                self.log("LICENÇA BLOQUEADA.")
                messagebox.showerror("Erro de Licença", "Software desativado pelo administrador.")
                return False
        except:
            self.log("Erro de conexão na licença.")
            return False

    def get_token(self):
        try:
            with open('tokens.json', 'r') as f:
                return json.load(f)['access_token']
        except:
            self.log("ERRO: tokens.json não encontrado.")
            return None

    def refresh_token(self):
        with self.token_lock:
            self.log("Tentando renovar token expirado...")
            try:
                with open('tokens.json', 'r') as f:
                    tokens = json.load(f)
                
                refresh_token_atual = tokens.get('refresh_token')
                if not refresh_token_atual:
                    self.log("ERRO: Refresh token não encontrado.")
                    return None

                c_id = self.config['client_id'].strip()
                c_secret = self.config['client_secret'].strip()
                
                credentials = f"{c_id}:{c_secret}"
                encoded_credentials = base64.b64encode(credentials.encode()).decode()

                url = f"{self.base_url}/oauth/token"
                payload = {'grant_type': 'refresh_token', 'refresh_token': refresh_token_atual}
                headers = {'Authorization': f'Basic {encoded_credentials}', 'Content-Type': 'application/x-www-form-urlencoded'}

                response = requests.post(url, data=payload, headers=headers, timeout=20)
                
                if response.status_code == 200:
                    new_tokens = response.json()
                    with open('tokens.json', 'w') as f:
                        json.dump(new_tokens, f)
                    self.log(">>> Token renovado com sucesso!")
                    return new_tokens['access_token']
                else:
                    self.log(f"FALHA RENOVAÇÃO. Bling disse: {response.status_code} - {response.text}")
                    return None
            except Exception as e:
                self.log(f"Erro crítico no refresh_token: {e}")
                return None

    def request(self, method, endpoint, data=None):
        token = self.get_token()
        if not token: return None
        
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
            TIMEOUT = 25
            if method == 'GET': resp = requests.get(url, headers=headers, timeout=TIMEOUT)
            elif method == 'PUT': resp = requests.put(url, headers=headers, json=data, timeout=TIMEOUT)
            elif method == 'POST': resp = requests.post(url, headers=headers, json=data, timeout=TIMEOUT)
            elif method == 'PATCH': resp = requests.patch(url, headers=headers, json=data, timeout=TIMEOUT)
            else: resp = requests.get(url, headers=headers, timeout=TIMEOUT)
            
            if resp is not None and resp.status_code == 401:
                token = self.refresh_token()
                if token:
                    headers['Authorization'] = f'Bearer {token}'
                    if method == 'GET': resp = requests.get(url, headers=headers, timeout=TIMEOUT)
                    elif method == 'PUT': resp = requests.put(url, headers=headers, json=data, timeout=TIMEOUT)
                    elif method == 'POST': resp = requests.post(url, headers=headers, json=data, timeout=TIMEOUT)
                    elif method == 'PATCH': resp = requests.patch(url, headers=headers, json=data, timeout=TIMEOUT)
                else:
                    return None
            
            if resp is not None and resp.status_code == 429:
                self.log("   [AVISO] Bling pediu espera (429). Aguardando...")
                time.sleep(3)
                if method == 'GET': resp = requests.get(url, headers=headers, timeout=TIMEOUT)
                elif method == 'PUT': resp = requests.put(url, headers=headers, json=data, timeout=TIMEOUT)
                elif method == 'POST': resp = requests.post(url, headers=headers, json=data, timeout=TIMEOUT)
                elif method == 'PATCH': resp = requests.patch(url, headers=headers, json=data, timeout=TIMEOUT)

            return resp

        except Exception:
            return None

    def limpar_payload(self, pedido_obj):
        copia = pedido_obj.copy()
        for campo in ['parcelas', 'notaFiscal', 'tributacao']:
            if campo in copia: del copia[campo]
        return copia

    def extrair_rastreio_ou_servico(self, pedido):
        transporte = pedido.get('transporte', {})
        if transporte.get('codigoRastreamento'): return str(transporte.get('codigoRastreamento'))
        
        volumes = transporte.get('volumes', [])
        if volumes:
            if volumes[0].get('codigoRastreamento'): return str(volumes[0].get('codigoRastreamento'))
            if volumes[0].get('servico'): return f"SRV: {volumes[0].get('servico')}"
        
        if transporte.get('etiqueta', {}).get('codigo'): return str(transporte.get('etiqueta', {}).get('codigo'))
        return None

    # === CORREÇÃO DEFINITIVA: USANDO ENDPOINT ESPECÍFICO DE STATUS ===
    def mudar_situacao(self, id_p, pedido_obj, id_s, numero_pedido):
        # Novo Endpoint conforme documentação: PATCH /pedidos/vendas/{idPedido}/situacoes/{idSituacao}
        endpoint = f"pedidos/vendas/{id_p}/situacoes/{id_s}"
        
        # Esse endpoint não precisa de body (data), é direto na URL
        resp = self.request('PATCH', endpoint)
        
        if resp and resp.status_code in [200, 204]:
            self.log(f"✅ [{numero_pedido}] Situação alterada para {id_s}")
            return True
        else:
            # Fallback: Se o endpoint novo falhar (ex: 404), tenta o PUT antigo (mas limpo)
            if resp and resp.status_code == 404:
                # self.log(f"ℹ️ [{numero_pedido}] Endpoint novo falhou. Tentando método legado...")
                endpoint_legado = f"pedidos/vendas/{id_p}"
                payload = {"situacao": {"id": id_s}} # Payload mínimo
                resp = self.request('PUT', endpoint_legado, data=payload)
                
                if resp and resp.status_code in [200, 204]:
                    self.log(f"✅ [{numero_pedido}] Situação alterada (Legado).")
                    return True
            
            # Log de erro final
            msg_erro = resp.text if resp else "Sem resposta"
            self.log(f"❌ [{numero_pedido}] Falha ao mudar status: {msg_erro[:100]}")
            return False

    def aplicar_desconto(self, id_p, pedido_obj, perc_config, numero_pedido):
        # Para desconto precisamos enviar os ITENS (PUT Completo)
        endpoint = f"pedidos/vendas/{id_p}"
        payload = self.limpar_payload(pedido_obj)

        total_produtos = float(payload.get('totalProdutos', 0))
        if total_produtos == 0: return

        try:
            desc_raw = payload.get('desconto', {}).get('valor', 0)
            desconto_plataforma = float(desc_raw)
        except: desconto_plataforma = 0.0

        porcentagem_existente = (desconto_plataforma / total_produtos) * 100
        if porcentagem_existente >= perc_config:
            self.log(f"ℹ️ [{numero_pedido}] Desconto existente ({porcentagem_existente:.1f}%) ok.")
            return
        
        itens = payload.get('itens', [])
        if not itens: return

        itens_alterados = []
        for item in itens:
            item['desconto'] = round(perc_config, 2)
            itens_alterados.append(item)
        
        payload['itens'] = itens_alterados
        
        self.log(f"💲 [{numero_pedido}] Aplicando {perc_config}% nos itens...")

        resp = self.request('PUT', endpoint, data=payload)
        
        if resp and resp.status_code in [200, 204]:
            self.log(f"✅ [{numero_pedido}] Desconto aplicado.")
        else:
            if resp: 
                try:
                    data = resp.json()
                    if 'data' in data and 'id' in data['data']:
                        self.log(f"✅ [{numero_pedido}] Desconto aplicado (com aviso).")
                        return
                except: pass
                self.log(f"❌ [{numero_pedido}] Erro Desconto: {resp.status_code}")

    def gerar_nfe(self, id_p, numero_pedido):
        r = self.request('POST', f"pedidos/vendas/{id_p}/gerar-nfe")
        if r and r.status_code in [200, 201]: 
            self.log(f"📄 [{numero_pedido}] NF-e Gerada.")
        else: 
            # Verifica erros de indisponibilidade do SEFAZ (503, 504) ou mensagens
            if r and (r.status_code in [503, 504] or "sefaz" in r.text.lower() or "timeout" in r.text.lower()):
                self.log(f"🚨 [{numero_pedido}] SEFAZ FORA DO AR OU INSTÁVEL (Cód: {r.status_code}). Pausando o sistema por 30 minutos.")
                self.sefaz_offline_until = datetime.now() + timedelta(minutes=30)
            else:
                self.log(f"❌ [{numero_pedido}] Erro NF-e: {r.text[:50] if r else 'Sem resposta'}")

    def log_taxas(self, pedido):
        taxas = pedido.get('taxas')
        if not taxas: return
        
        num = pedido.get('numero')
        comissao = taxas.get('taxaComissao', 0)
        frete = taxas.get('custoFrete', 0)
        base = taxas.get('valorBase', 0)
        
        with self.lock:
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
                self.log(f"❌ [{num}] Erro ao salvar taxas: {e}")

    def log_sem_rastreio(self, pedido, loja_nome):
        num = pedido['numero']
        self.log(f"⚠️ [{num}] S/ Rastreio ({loja_nome}). Pulando...")
        with self.lock:
            try:
                sku_list = [item.get('codigo', '?') for item in pedido.get('itens', [])]
                novo_dado = {
                    'Pedido': [num], 'Loja': [loja_nome],
                    'SKUs': [", ".join(sku_list)], 'Data': [datetime.now().strftime("%Y-%m-%d %H:%M")]
                }
                df_novo = pd.DataFrame(novo_dado)
                if os.path.exists(self.log_file):
                    try:
                        df_existente = pd.read_excel(self.log_file)
                        if not df_existente.empty and num in df_existente['Pedido'].values: return 
                        df_final = pd.concat([df_existente, df_novo], ignore_index=True)
                    except: df_final = df_novo
                else:
                    df_final = df_novo
                
                df_final.to_excel(self.log_file, index=False)
            except: pass

    # === PROCESSAMENTO INDIVIDUAL (Executado por 5 threads) ===
    def processar_pedido_individual(self, p_resumo):
        if not self.executando: return
        if self.sefaz_offline_until and datetime.now() < self.sefaz_offline_until: return "SEFAZ_OFFLINE"

        try:
            id_pedido = p_resumo['id']
            numero = p_resumo['numero']
            
            r_det = self.request('GET', f"pedidos/vendas/{id_pedido}")
            if not r_det or r_det.status_code != 200: return
            
            pedido = r_det.json().get('data')
            if not pedido: return
            
            loja_id = str(pedido.get('loja', {}).get('id', '0'))
            nome_loja = self.mapa_lojas.get(loja_id, 'Desconhecido')
            
            self.log(f"📦 [{numero}] {nome_loja}")

            # === HORÁRIO DE CORTE ===
            hora_atual = datetime.now().hour
            corte = int(self.config.get('horario_corte', {}).get(nome_loja, 0))
            if 0 < corte <= hora_atual < 18:
                self.log(f"⏸️ [{numero}] Canal {nome_loja} pausado (Corte: {corte}h).")
                return

            # 1. FULL
            if nome_loja == 'Full':
                if self.mudar_situacao(id_pedido, pedido, self.ids['expedido'], numero):
                    self.log_taxas(pedido)
                return

            # 2. Direto
            if nome_loja in ['Magalu', 'Amazon']:
                self.gerar_nfe(id_pedido, numero)
                self.log_taxas(pedido)
                return

            # 3. Logística
            dado_logistico = self.extrair_rastreio_ou_servico(pedido)
            validado = (nome_loja == 'Shein') or (dado_logistico is not None)

            if not validado:
                self.log_sem_rastreio(pedido, nome_loja)
                return

            if nome_loja == 'Desconhecido': 
                self.log(f"⚠️ [{numero}] Loja desconhecida.")
                return

            # 4. Faturamento
            if self.mudar_situacao(id_pedido, pedido, self.ids['faturado_1'], numero):
                self.log_taxas(pedido)
                time.sleep(0.2)

                percentual = self.config['descontos_por_canal'].get(nome_loja, 0)
                if nome_loja == 'Mercado Livre':
                    try:
                        if float(pedido.get('desconto', {}).get('valor', 0)) > 0: percentual = 0
                    except: pass

                # VERIFICAÇÃO CNPJ: Não conceder desconto para Pessoa Jurídica
                contato = pedido.get('contato', {})
                tipo_pessoa = str(contato.get('tipoPessoa', '')).upper()
                doc = str(contato.get('numeroDocumento', '')).replace('.', '').replace('-', '').replace('/', '').strip()
                
                if tipo_pessoa == 'J' or len(doc) > 11:
                    self.log(f"🏢 [{numero}] CNPJ detectado (Documento: {doc}). Sem desconto.")
                    percentual = 0

                if percentual > 0:
                    self.aplicar_desconto(id_pedido, pedido, percentual, numero)

                pedido['situacao'] = {"id": self.ids['desconto_dado']}
                self.mudar_situacao(id_pedido, pedido, self.ids['desconto_dado'], numero)
                self.gerar_nfe(id_pedido, numero)
        
        except Exception as e:
            self.log(f"❌ [{p_resumo.get('numero')}] Erro: {e}")

    def run(self):
        if not self.verificar_licenca():
            self.update_status(False)
            return

        self.executando = True
        self.update_status(True)
        pagina = 1
        
        self.log("=== AUTOMAÇÃO INICIADA ===")
        
        # Limite seguro de 5 processos
        MAX_WORKERS = 5 

        while self.executando:
            if self.sefaz_offline_until:
                tempo_restante = (self.sefaz_offline_until - datetime.now()).total_seconds()
                if tempo_restante > 0:
                    self.log(f"⏸️ Sistema em Pausa (SEFAZ Offline). Retornando em {int(tempo_restante // 60)} min...")
                    time.sleep(60)
                    continue
                else:
                    self.log("▶️ Retomando operação após pausa do SEFAZ.")
                    self.sefaz_offline_until = None

            self.log(f"\n🔎 Lendo página {pagina}...")
            endpoint = f"pedidos/vendas?idSituacao={self.ids['em_aberto']}&limite=100&pagina={pagina}"
            resp = self.request('GET', endpoint)
            
            if not resp or resp.status_code != 200:
                self.log("Fim da lista ou erro na busca. Aguardando 30s...")
                for _ in range(30):
                    if not self.executando or self.sefaz_offline_until: break
                    time.sleep(1)
                pagina = 1
                continue
                
            data = resp.json()
            pedidos_lista = data.get('data', [])
            
            if not pedidos_lista:
                self.log("Sem pedidos. Aguardando 60s...")
                for _ in range(60):
                    if not self.executando or self.sefaz_offline_until: break
                    time.sleep(1)
                pagina = 1
                continue

            self.log(f"⚡ Processando {len(pedidos_lista)} pedidos...")

            sefaz_caiu_agora = False
            with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                futures = []
                for p in pedidos_lista:
                    if not self.executando: break
                    if self.sefaz_offline_until:
                        sefaz_caiu_agora = True
                        break
                    futures.append(executor.submit(self.processar_pedido_individual, p))
                    time.sleep(0.3)
                
                for f in concurrent.futures.as_completed(futures):
                    if f.result() == "SEFAZ_OFFLINE":
                        sefaz_caiu_agora = True
            
            if sefaz_caiu_agora:
                pagina = 1
                continue

            pagina = 1

        self.log("=== AUTOMAÇÃO PARADA ===")
        self.update_status(False)

class Application(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("OmniBling")
        self.geometry("600x700")
        self.configure(bg="#e8e8e8")
        
        # Garante que os arquivos json padrão sejam criados na pasta se não existirem
        ensure_local_files()

        try:
            self.iconbitmap(resource_path("icon.ico"))
        except:
            pass

        
        try:
            with open('config.json', 'r', encoding='utf-8') as f:
                self.data = json.load(f)
        except:
            messagebox.showerror("Erro Crítico", "Arquivo config.json não encontrado!")
            self.destroy()
            return

        self.create_widgets()
        self.worker = None

        # Flag para garantir que roda apenas uma vez por dia as 18h
        self.ultimo_despacho_dia = None
        
        # Inicia a thread em background para verificação de horário
        t_horario = threading.Thread(target=self.loop_verificacao_horario)
        t_horario.daemon = True
        t_horario.start()

        # Inicia a checagem de atualizações
        t_update = threading.Thread(target=self.check_update_bg)
        t_update.daemon = True
        t_update.start()

    def check_update_bg(self):
        has_update, new_version, download_url = updater.check_for_updates()
        if has_update:
            self.after(3000, self.prompt_update, new_version, download_url)

    def prompt_update(self, new_version, download_url):
        ans = messagebox.askyesno("Atualização Disponível", f"Uma nova versão ({new_version}) está disponível no GitHub.\n\nDeseja baixar e atualizar agora?")
        if ans:
            self.download_window = tk.Toplevel(self)
            self.download_window.title("Baixando Atualização")
            self.download_window.geometry("350x120")
            self.download_window.attributes('-topmost', True)
            self.download_window.protocol("WM_DELETE_WINDOW", lambda: None) # Desativa o 'X'

            tk.Label(self.download_window, text="Atualizando... O sistema será reiniciado em breve.", font=("Segoe UI", 9)).pack(pady=10)
            self.progress = ttk.Progressbar(self.download_window, orient="horizontal", length=300, mode="determinate")
            self.progress.pack(pady=10)
            
            t_dl = threading.Thread(target=self.download_bg, args=(download_url,))
            t_dl.daemon = True
            t_dl.start()

    def download_bg(self, url):
        def progress_callback(percent):
            self.after(0, self.update_progress, percent)
            
        success = updater.download_and_install_update(url, progress_callback)
        if success:
            self.after(1000, self.quit_and_restart)
        else:
            self.after(0, messagebox.showerror, "Erro", "A atualização falhou (Ambiente de Dev ou Erro na Rede). Tente novamente mais tarde.")
            self.after(0, self.download_window.destroy)

    def update_progress(self, percent):
        if hasattr(self, 'progress') and self.progress.winfo_exists():
            self.progress["value"] = percent

    def quit_and_restart(self):
        self.destroy()
        sys.exit(0)

    def loop_verificacao_horario(self):
        while True:
            agora = datetime.now()
            # Verifica se é 18 horas e se já não rodou hoje
            if agora.hour == 18 and self.ultimo_despacho_dia != agora.date():
                self.ultimo_despacho_dia = agora.date()
                self.log("⏰ 18:00 detectado! Iniciando rotina de Despacho Automático...")
                # Cria uma thread secundária para não travar o loop de verificação
                t_despacho = threading.Thread(target=self.executar_despacho_18h)
                t_despacho.daemon = True
                t_despacho.start()
            
            # Checa a cada 10 minutos (600 segundos)
            time.sleep(600)

    def executar_despacho_18h(self):
        worker_temp = BlingAutomationWorker(self.log, lambda x: None, self.data)
        id_verificado = worker_temp.ids.get('verificado')
        id_expedido = worker_temp.ids.get('expedido')
        
        if not id_verificado or not id_expedido:
            self.log("❌ Falha no despacho automático: IDs de situação não configurados (verificado/expedido).")
            return
            
        pagina = 1
        total_despachados = 0
        self.log(f"🔎 Buscando pedidos com status Verificado (ID: {id_verificado})...")
        
        while True:
            endpoint = f"pedidos/vendas?idSituacao={id_verificado}&limite=100&pagina={pagina}"
            resp = worker_temp.request('GET', endpoint)
            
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
                
                # Mudar para "Despachado" (atendido)
                if worker_temp.mudar_situacao(id_pedido, p, id_expedido, f"{numero} (Auto 18h)"):
                    total_despachados += 1
                    p_processados_nesta_pagina += 1
                time.sleep(0.3)
                
            # Se não moveu ninguém, incrementa página para evitar loop infinito
            if p_processados_nesta_pagina == 0:
                pagina += 1
                
            if len(pedidos_lista) < 100:
                break
                
        self.log(f"✅ Rotina 18:00 concluída! {total_despachados} pedidos movidos para Despachado.")

    def create_widgets(self):
        header = tk.Frame(self, bg="#333", height=60)
        header.pack(fill="x")
        lbl_title = tk.Label(header, text="OMNIBLING", font=("Segoe UI", 16, "bold"), bg="#333", fg="white")
        lbl_title.pack(pady=15)

        frame_perc = tk.LabelFrame(self, text="Configurações (Desconto % | Corte H.)", font=("Segoe UI", 10, "bold"), padx=15, pady=15, bg="#e8e8e8")
        frame_perc.pack(padx=20, pady=20, fill="x")

        self.entries = {}
        self.entries_corte = {}
        canais = list(self.data.get('descontos_por_canal', {}).keys())
        if not canais: canais = ["Shopee", "Mercado Livre", "Magalu", "Amazon", "Shein"]
        
        row = 0; col = 0
        for canal in canais:
            tk.Label(frame_perc, text=f"{canal}:", bg="#e8e8e8").grid(row=row, column=col*4, sticky="e", padx=5, pady=5)
            
            ent_desc = tk.Entry(frame_perc, width=6)
            ent_desc.insert(0, str(self.data['descontos_por_canal'].get(canal, 0)))
            ent_desc.grid(row=row, column=col*4+1, padx=2, pady=5)
            self.entries[canal] = ent_desc
            
            tk.Label(frame_perc, text="Corte:", bg="#e8e8e8").grid(row=row, column=col*4+2, sticky="e")
            ent_corte = tk.Entry(frame_perc, width=4)
            val_corte = self.data.get('horario_corte', {}).get(canal, 0)
            ent_corte.insert(0, str(val_corte))
            ent_corte.grid(row=row, column=col*4+3, padx=2, pady=5)
            self.entries_corte[canal] = ent_corte
            
            row += 1
            if row > 4: row = 0; col += 1

        btn_save = tk.Button(frame_perc, text="Salvar Config", command=self.save_percentages, bg="#2196F3", fg="white")
        btn_save.grid(row=99, column=0, columnspan=4, pady=10)

        frame_ctrl = tk.Frame(self, bg="#e8e8e8")
        frame_ctrl.pack(pady=5)

        self.btn_iniciar = tk.Button(frame_ctrl, text="▶ INICIAR", font=("Segoe UI", 12, "bold"), bg="#4CAF50", fg="white", command=self.start_automation, width=15, height=2)
        self.btn_iniciar.pack(side="left", padx=10)

        self.btn_parar = tk.Button(frame_ctrl, text="⏹ PARAR", font=("Segoe UI", 12, "bold"), bg="#F44336", fg="white", command=self.stop_automation, state="disabled", width=15, height=2)
        self.btn_parar.pack(side="left", padx=10)

        self.txt_log = scrolledtext.ScrolledText(self, height=15, font=("Consolas", 9), bg="white", fg="#333")
        self.txt_log.pack(padx=20, pady=5, fill="both", expand=True)
        
        tk.Label(self, text="Sistema protegido por licença online.", bg="#e8e8e8", fg="#888", font=("Arial", 8)).pack(pady=5)

    def save_percentages(self):
        try:
            if 'horario_corte' not in self.data:
                self.data['horario_corte'] = {}
            for canal in self.entries.keys():
                val_desc = float(self.entries[canal].get().replace(",", "."))
                self.data['descontos_por_canal'][canal] = val_desc
                
                try:
                    val_corte = int(self.entries_corte[canal].get())
                    if val_corte > 18: val_corte = 18
                    if val_corte < 0: val_corte = 0
                except: val_corte = 0
                self.data['horario_corte'][canal] = val_corte

            with open('config.json', 'w', encoding='utf-8') as f: json.dump(self.data, f, indent=4)
            messagebox.showinfo("Sucesso", "Configurações salvas com sucesso!")
        except: messagebox.showerror("Erro", "Valores digitados inválidos (Use apenas números).")

    def log(self, msg):
        self.txt_log.insert(tk.END, f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\n")
        self.txt_log.see(tk.END)

    def update_buttons(self, is_running):
        if is_running:
            self.btn_iniciar.config(state="disabled", bg="#888")
            self.btn_parar.config(state="normal", bg="#F44336")
        else:
            self.btn_iniciar.config(state="normal", bg="#4CAF50")
            self.btn_parar.config(state="disabled", bg="#888")

    def start_automation(self):
        if self.worker and self.worker.executando: return
        self.txt_log.delete(1.0, tk.END)
        self.worker = BlingAutomationWorker(self.log, self.update_buttons, self.data)
        t = threading.Thread(target=self.worker.run)
        t.daemon = True
        t.start()

    def stop_automation(self):
        if self.worker:
            self.log("Parando... Aguarde.")
            self.worker.executando = False

if __name__ == "__main__":
    app = Application()
    app.mainloop()