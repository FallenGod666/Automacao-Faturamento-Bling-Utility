# Robô Faturamento Bling

Este projeto consiste em uma automação desenvolvida em Python para o processamento de pedidos em aberto no sistema ERP Bling (API v3). O sistema visa agilizar o faturamento, atualização de status e o faturamento fiscal (emissão de NF-e) de forma inteligente de acordo com as particularidades de cada canal de venda.

## Funcionalidades Principais

* **Integração com Bling API v3**: Utiliza o protocolo OAuth2 para comunicação segura, contando com renovação automática de tokens.
* **Interface Gráfica (GUI)**: Aplicação desktop desenvolvida em Tkinter para controle da automação, visualização de logs em tempo real e configuração de parâmetros fiscais (descontos).
* **Parâmetros Baseados em Canais**: Regras de faturamento e aplicação de descontos configuráveis separadamente para canais como Mercado Livre, Amazon, Magalu, Shein e logística reversa/Full.
* **Emissão Automática de NF-e**: Dispara o comando de geração de Nota Fiscal Eletrônica no Bling para pedidos elegíveis.
* **Manejo Inteligente de Status**:
    * Avança pedidos com rastreio validado para status de "Faturado".
    * Avança pedidos do Fulfillment para "Expedido".
    * Altera status para "Desconto Dado" após aplicação de abatimentos configurados.
* **Lógica de Descontos Proporcionais**: Calcula e aplica os descontos em cima dos valores de produtos, respeitando os limites e as eventuais promoções já concedidas pelas plataformas de venda (Marketplaces).
* **Logs e Auditoria**: Registro em planilhas Excel para auditoria de taxas pagas, comissões de frete (`Taxas.xlsx`) e contingência de pedidos sem código de rastreio detectado (`pedidos_sem_rastreio.xlsx`).
* **Proteção de Licença**: Sistema de validação de licença online para garantir o uso autorizado da ferramenta.

## Tecnologias Utilizadas

* **Python 3.x**: Linguagem principal do projeto.
* **Tkinter**: Biblioteca padrão do Python para criação da interface gráfica.
* **Pandas**: Para criação, manipulação e exportação de relatórios em formato Excel (`.xlsx`).
* **Requests**: Realização de chamadas via protocolo HTTP para a API do Bling.
* **Threading / Concurrent Futures**: Processamento assíncrono para garantir a responsividade da interface gráfica enquanto a automação roda em background.
* **PyInstaller**: Utilizado para compilar o código fonte e gerar um arquivo executável (`.exe`) a ser distribuído em sistemas Windows (visível pela presença dos arquivos `.spec`).

## Estrutura de Arquivos Relevante

* `app_gui.py`: Script principal que inicia a interface gráfica de controle e orquestra a execução da automação através de multi-threading.
* `main.py`: Contém a lógica de negócio do fluxo de automação sem interface gráfica (processamento em lote clássico).
* `config.json`: Arquivo de configuração onde ficam mapeados os IDs das lojas, IDs de situação, e percentuais de desconto por cada canal.
* `tokens.json`: Armazenagem segura dos tokens de acesso OAuth2 (Access Token e Refresh Token).
* `auth.py` / `setup_auth.py` (Implícito): Ferramentas para configuração inicial das credenciais de OAuth2 da API Bling v3.
* `.spec`: Arquivos de configuração de build da ferramenta PyInstaller para as diferentes iterações do executável.

## Notas de Utilização

1. O projeto requer conexão com a internet ativa para integração correta com a API do Bling.
2. É obrigatória a alimentação correta do arquivo `config.json` com os códigos de situações (`idSituacao`) exatos correspondentes à conta específica no ERP.
3. Para compilar novas versões do executável, utilizar o PyInstaller a partir dos arquivos `.spec` presentes no repositório.
