import customtkinter as ctk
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
from version import __version__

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

# Configura o TEMA DO CUSTOMTKINTER
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

class BlingAutomationWorker:
    def __init__(self, log_callback, log_nfe_callback, update_status_callback, config_data):
        self.log_main = log_callback
        self.log_nfe = log_nfe_callback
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
            self.log_main(msg)

    def log_success(self, msg):
        with self.lock:
            self.log_nfe(msg)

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

    def gerar_nfe(self, id_p, numero_pedido, pedido_obj, id_origem):
        r = self.request('POST', f"pedidos/vendas/{id_p}/gerar-nfe")
        if r and r.status_code in [200, 201]: 
            self.log_success(f"📄 [{numero_pedido}] NF-e Emitida com Sucesso!")
        else: 
            # Verifica erros de indisponibilidade do SEFAZ (503, 504) ou mensagens
            if r and (r.status_code in [503, 504] or "sefaz" in r.text.lower() or "timeout" in r.text.lower()):
                self.log(f"🚨 [{numero_pedido}] SEFAZ FORA DO AR OU INSTÁVEL (Cód: {r.status_code}).")
                
                if id_origem:
                    self.log(f"🔄 [{numero_pedido}] Executando ROLLBACK para proteger pedido...")
                    self.mudar_situacao(id_p, pedido_obj, id_origem, f"{numero_pedido} (Rollback Anti-SEFAZ)")
                    self.log(f"✅ [{numero_pedido}] Pedido revertido com sucesso.")

                self.log("⏸️ Pausando o sistema por 30 minutos.")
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
            
            try:
                id_origem = str(pedido.get('situacao', {}).get('id'))
            except:
                id_origem = None
            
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
                self.gerar_nfe(id_pedido, numero, pedido, id_origem)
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
                self.gerar_nfe(id_pedido, numero, pedido, id_origem)
        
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

class Application(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("OmniBling")
        self.geometry("950x700")
        
        ensure_local_files()

        try:
            self.iconbitmap(resource_path("icon.ico"))
        except:
            pass

        try:
            with open('config.json', 'r', encoding='utf-8') as f:
                self.data = json.load(f)
        except:
            from tkinter import messagebox
            messagebox.showerror("Erro Crítico", "Arquivo config.json não encontrado!")
            self.destroy()
            return
            
        if 'horario_corte' not in self.data:
            self.data['horario_corte'] = {}
        if 'expedicao_auto' not in self.data:
            self.data['expedicao_auto'] = {'hora': '18', 'minuto': '00'}
            
        self.worker = None
        self.ultimo_despacho_dia = None
        
        self.build_ui()
        
        t_horario = threading.Thread(target=self.loop_verificacao_horario)
        t_horario.daemon = True
        t_horario.start()

        t_update = threading.Thread(target=self.check_update_bg)
        t_update.daemon = True
        t_update.start()

    def check_update_bg(self):
        has_update, new_version, download_url = updater.check_for_updates()
        
        if has_update and new_version:
            self.lbl_version.configure(text=f"Versão Instalada: v{__version__} | Atualização {new_version}")
            self.after(3000, self.prompt_update, new_version, download_url)
        else:
            self.lbl_version.configure(text=f"Versão Instalada: v{__version__} | Atualizado")

    def prompt_update(self, new_version, download_url):
        from tkinter import messagebox
        ans = messagebox.askyesno("Atualização Disponível", f"Uma nova versão ({new_version}) está disponível no GitHub.\n\nDeseja baixar e atualizar agora?")
        if ans:
            self.download_window = ctk.CTkToplevel(self)
            self.download_window.title("Baixando Atualização")
            self.download_window.geometry("350x120")
            self.download_window.attributes('-topmost', True)
            self.download_window.protocol("WM_DELETE_WINDOW", lambda: None)

            ctk.CTkLabel(self.download_window, text="Atualizando... O sistema será reiniciado em breve.", font=("Segoe UI", 12)).pack(pady=10)
            self.progress = ctk.CTkProgressBar(self.download_window, width=300)
            self.progress.pack(pady=10)
            self.progress.set(0)
            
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
            from tkinter import messagebox
            self.after(0, messagebox.showerror, "Erro", "A atualização falhou (Ambiente de Dev ou Erro na Rede). Tente novamente.")
            self.after(0, self.download_window.destroy)

    def update_progress(self, percent):
        if hasattr(self, 'progress') and self.progress.winfo_exists():
            self.progress.set(percent / 100.0)

    def quit_and_restart(self):
        self.destroy()
        sys.exit(0)

    def loop_verificacao_horario(self):
        while True:
            agora = datetime.now()
            
            try:
                hora_config = int(self.data['expedicao_auto'].get('hora', 18))
                min_config = int(self.data['expedicao_auto'].get('minuto', 0))
            except:
                hora_config = 18; min_config = 0
                
            if agora.hour == hora_config and agora.minute >= min_config and self.ultimo_despacho_dia != agora.date():
                self.ultimo_despacho_dia = agora.date()
                self.log(f"⏰ {hora_config}:{min_config:02d} detectado! Iniciando rotina de Despacho Automático...")
                
                t_despacho = threading.Thread(target=self.executar_despacho_18h)
                t_despacho.daemon = True
                t_despacho.start()
            
            time.sleep(60)

    def executar_despacho_18h(self):
        worker_temp = BlingAutomationWorker(self.log, self.log_nfe, lambda x: None, self.data)
        id_verificado = worker_temp.ids.get('verificado')
        id_expedido = worker_temp.ids.get('expedido')
        
        if not id_verificado or not id_expedido:
            self.log("❌ Falha no despacho automático: IDs não configurados.")
            return
            
        pagina = 1
        total_despachados = 0
        self.log(f"🔎 Buscando pedidos (ID: {id_verificado}) para despachar tudo...")
        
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
                
                if worker_temp.mudar_situacao(id_pedido, p, id_expedido, f"{numero} (Auto Expedição)"):
                    total_despachados += 1
                    p_processados_nesta_pagina += 1
                time.sleep(0.3)
                
            if p_processados_nesta_pagina == 0:
                pagina += 1
                
            if len(pedidos_lista) < 100:
                break
                
        self.log(f"✅ Rotina concluída! {total_despachados} pedidos movidos para Despachado.")

    def build_ui(self):
        self.header_frame = ctk.CTkFrame(self, height=70, corner_radius=0, fg_color="#18232e")
        self.header_frame.pack(fill="x")
        self.lbl_title = ctk.CTkLabel(self.header_frame, text="O M N I B L I N G", font=ctk.CTkFont(family="Segoe UI Black", size=28, weight="bold"), text_color="#00d2ff")
        self.lbl_title.pack(pady=20)
        
        self.main_container = ctk.CTkFrame(self, fg_color="transparent")
        self.main_container.pack(fill="both", expand=True, padx=20, pady=10)
        
        self.controls_frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.controls_frame.pack(fill="x", pady=10)
        
        self.btn_iniciar = ctk.CTkButton(self.controls_frame, text="▶ INICIAR", font=("Segoe UI", 15, "bold"), fg_color="#28a745", hover_color="#218838", command=self.start_automation, height=45)
        self.btn_iniciar.pack(side="left", padx=10)
        
        self.btn_parar = ctk.CTkButton(self.controls_frame, text="⏹ PARAR", font=("Segoe UI", 15, "bold"), fg_color="#dc3545", hover_color="#c82333", command=self.stop_automation, state="disabled", height=45)
        self.btn_parar.pack(side="left", padx=10)
        
        self.btn_config_corte = ctk.CTkButton(self.controls_frame, text="🕒 Setup Expedição/Corte", font=("Segoe UI", 13, "bold"), command=self.open_config_cortes, fg_color="#007bff", hover_color="#0056b3", height=40)
        self.btn_config_corte.pack(side="right", padx=10)

        self.btn_config_desc = ctk.CTkButton(self.controls_frame, text="⚙️ Regras de Descontos", font=("Segoe UI", 13, "bold"), command=self.open_config_descontos, fg_color="#007bff", hover_color="#0056b3", height=40)
        self.btn_config_desc.pack(side="right", padx=10)
        
        self.logs_frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.logs_frame.pack(fill="both", expand=True, pady=10)
        
        self.logs_frame.columnconfigure(0, weight=6)
        self.logs_frame.columnconfigure(1, weight=4)
        
        self.left_log_frame = ctk.CTkFrame(self.logs_frame)
        self.left_log_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        ctk.CTkLabel(self.left_log_frame, text="PROCESSOS DO SISTEMA", font=("Segoe UI", 12, "bold")).pack(pady=5)
        self.txt_log = ctk.CTkTextbox(self.left_log_frame, font=("Consolas", 12))
        self.txt_log.pack(fill="both", expand=True, padx=5, pady=5)
        
        self.right_log_frame = ctk.CTkFrame(self.logs_frame)
        self.right_log_frame.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        ctk.CTkLabel(self.right_log_frame, text="NOTAS FATURADAS (Sucesso)", font=("Segoe UI", 12, "bold"), text_color="#2ecc71").pack(pady=5)
        self.txt_nfe = ctk.CTkTextbox(self.right_log_frame, font=("Consolas", 12), text_color="#2ecc71")
        self.txt_nfe.pack(fill="both", expand=True, padx=5, pady=5)
        
        self.lbl_version = ctk.CTkLabel(self, text=f"Versão Instalada: v{__version__} | Versão na Nuvem: Buscando...", text_color="#00a8ff", font=("Segoe UI", 12, "bold"))
        self.lbl_version.pack(pady=2)

        ctk.CTkLabel(self, text="Sistema protegido por licença online.", text_color="gray", font=("Arial", 10)).pack(pady=5)

    def open_config_descontos(self):
        win = ctk.CTkToplevel(self)
        win.title("Regras de Descontos")
        win.geometry("550x450")
        win.attributes("-topmost", True)
        ctk.CTkLabel(win, text="Desconto Máximo (%) Permitido", font=ctk.CTkFont(size=16, weight="bold")).pack(pady=10)
        
        canais = list(self.data.get('descontos_por_canal', {}).keys())
        if not canais: canais = ["Shopee", "Mercado Livre", "Magalu", "Amazon", "Shein"]
        
        self.entries_desc = {}
        frame_entries = ctk.CTkFrame(win, fg_color="transparent")
        frame_entries.pack(fill="both", expand=True, padx=20, pady=10)
        
        for idx, canal in enumerate(canais):
            ctk.CTkLabel(frame_entries, text=canal).grid(row=idx, column=0, sticky="w", pady=5, padx=5)
            ent = ctk.CTkEntry(frame_entries, width=80)
            ent.insert(0, str(self.data.get('descontos_por_canal', {}).get(canal, 0)))
            ent.grid(row=idx, column=1, pady=5, padx=5)
            self.entries_desc[canal] = ent
            
        btn_save = ctk.CTkButton(win, text="Salvar", command=lambda: self.save_configs('descontos', win), fg_color="#28a745", hover_color="#218838")
        btn_save.pack(pady=15)

    def open_config_cortes(self):
        win = ctk.CTkToplevel(self)
        win.title("Setup de Cortes e Expedição")
        win.geometry("550x550")
        win.attributes("-topmost", True)
        
        ctk.CTkLabel(win, text="Regras de Expedição e Pausa", font=ctk.CTkFont(size=14, weight="bold")).pack(pady=(10,0))
        
        frame_exp = ctk.CTkFrame(win)
        frame_exp.pack(fill="x", padx=20, pady=10)
        ctk.CTkLabel(frame_exp, text="Horário Fixação de Despacho (Logística)").grid(row=0, column=0, columnspan=4, pady=5)
        
        ctk.CTkLabel(frame_exp, text="Inicia às:").grid(row=1, column=0, pady=5, padx=5)
        self.ent_exp_h = ctk.CTkEntry(frame_exp, width=40)
        self.ent_exp_h.insert(0, str(self.data.get('expedicao_auto', {}).get('hora', 18)))
        self.ent_exp_h.grid(row=1, column=1)
        ctk.CTkLabel(frame_exp, text=":").grid(row=1, column=2)
        self.ent_exp_m = ctk.CTkEntry(frame_exp, width=40)
        self.ent_exp_m.insert(0, str(self.data.get('expedicao_auto', {}).get('minuto', 0)).zfill(2))
        self.ent_exp_m.grid(row=1, column=3)
        
        ctk.CTkLabel(win, text="Horários de Corte das Plataformas", font=ctk.CTkFont(size=14, weight="bold")).pack(pady=(10,0))
        
        canais = list(self.data.get('horario_corte', {}).keys())
        if not canais: canais = ["Shopee", "Mercado Livre", "Magalu", "Amazon", "Shein"]
        
        self.entries_corte = {}
        frame_corte = ctk.CTkFrame(win, fg_color="transparent")
        frame_corte.pack(fill="both", expand=True, padx=20, pady=10)
        
        for idx, canal in enumerate(canais):
            ctk.CTkLabel(frame_corte, text=canal+ " (Hora)").grid(row=idx, column=0, sticky="w", pady=5, padx=5)
            ent = ctk.CTkEntry(frame_corte, width=80)
            ent.insert(0, str(self.data.get('horario_corte', {}).get(canal, 0)))
            ent.grid(row=idx, column=1, pady=5, padx=5)
            self.entries_corte[canal] = ent
            
        btn_save = ctk.CTkButton(win, text="Salvar", command=lambda: self.save_configs('cortes', win), fg_color="#28a745", hover_color="#218838")
        btn_save.pack(pady=15)

    def save_configs(self, tipo, win):
        try:
            if 'descontos_por_canal' not in self.data:
                self.data['descontos_por_canal'] = {}
            if 'horario_corte' not in self.data:
                self.data['horario_corte'] = {}
                
            if tipo == 'descontos':
                for c in self.entries_desc.keys():
                    v = float(self.entries_desc[c].get().replace(",", "."))
                    self.data['descontos_por_canal'][c] = v
            else:
                for c in self.entries_corte.keys():
                    v = int(self.entries_corte[c].get())
                    if v > 23: v = 23
                    if v < 0: v = 0
                    self.data['horario_corte'][c] = v
                    
                self.data['expedicao_auto'] = {
                    'hora': self.ent_exp_h.get(),
                    'minuto': self.ent_exp_m.get()
                }

            with open('config.json', 'w', encoding='utf-8') as f: 
                json.dump(self.data, f, indent=4)
            win.destroy()
        except: 
            from tkinter import messagebox
            messagebox.showerror("Erro", "Valores digitados inválidos (Use apenas números).")

    def log(self, msg):
        self.txt_log.insert(tk.END, f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\n")
        self.txt_log.see(tk.END)

    def log_nfe(self, msg):
        self.txt_nfe.insert(tk.END, f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\n")
        self.txt_nfe.see(tk.END)

    def update_buttons(self, is_running):
        if is_running:
            self.btn_iniciar.configure(state="disabled", fg_color="#444444")
            self.btn_parar.configure(state="normal", fg_color="#dc3545")
        else:
            self.btn_iniciar.configure(state="normal", fg_color="#28a745")
            self.btn_parar.configure(state="disabled", fg_color="#444444")

    def start_automation(self):
        if self.worker and self.worker.executando: return
        self.txt_log.delete(1.0, tk.END)
        self.txt_nfe.delete(1.0, tk.END)
        self.worker = BlingAutomationWorker(self.log, self.log_nfe, self.update_buttons, self.data)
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
