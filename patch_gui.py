new_app_code = '''class Application(ctk.CTk):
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
        if has_update:
            self.after(3000, self.prompt_update, new_version, download_url)

    def prompt_update(self, new_version, download_url):
        from tkinter import messagebox
        ans = messagebox.askyesno("Atualização Disponível", f"Uma nova versão ({new_version}) está disponível no GitHub.\\n\\nDeseja baixar e atualizar agora?")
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
        self.lbl_title = ctk.CTkLabel(self.header_frame, text="OMNIBLING V2", font=ctk.CTkFont(size=24, weight="bold"), text_color="white")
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
        
        ctk.CTkLabel(self, text="Sistema protegido por licença online.", text_color="gray", font=("Arial", 10)).pack(pady=5)

    def open_config_descontos(self):
        win = ctk.CTkToplevel(self)
        win.title("Regras de Descontos")
        win.geometry("400x350")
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
        win.geometry("400x450")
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
        self.txt_log.insert(tk.END, f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\\n")
        self.txt_log.see(tk.END)

    def log_nfe(self, msg):
        self.txt_nfe.insert(tk.END, f"[{datetime.now().strftime('%H:%M:%S')}] {msg}\\n")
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
'''

with open('app_gui.py', 'r', encoding='utf-8') as f:
    orig = f.read()

# Split the origin right before class Application
split_key = "class Application"
if split_key in orig:
    part1 = orig.split(split_key)[0]
    with open('app_gui.py', 'w', encoding='utf-8') as f:
        f.write(part1 + new_app_code)
    print("PATCH SUCCESSFUL")
else:
    print("COULD NOT FIND class Application")
