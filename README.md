# Banco de Preços ALTA/CNPq — Dashboard

Este é o dashboard de visualização do Banco de Preços desenvolvido para o laboratório LEMA/UFPB em parceria com o projeto ALTA/CNPq.
O objetivo deste painel é fornecer uma interface interativa para monitorar e analisar preços de produtos coletados em diversos supermercados do Nordeste brasileiro.

## Tecnologias Utilizadas
- **Linguagem:** Python
- **Framework Web:** Streamlit
- **Banco de Dados:** MongoDB
- **Análise e Visualização:** Pandas, Plotly

## Funcionalidades
- Visão geral e estatística (cards métricos)
- Gráficos interativos de preços médios, análise por fornecedor e evolução temporal
- Tabela de dados completa com filtros avançados, exportação para CSV e busca global otimizada
- Autenticação de acesso
- Totalmente responsivo para dispositivos móveis

## Como Executar Localmente

1. **Instale as dependências:**
Certifique-se de ter o Python instalado. É recomendado utilizar um ambiente virtual (venv).
```bash
pip install -r requirements.txt
```

2. **Configuração de Variáveis de Ambiente:**
Crie um arquivo `.env` baseado no `.env.example` e preencha as credenciais do seu banco de dados MongoDB.
```bash
cp .env.example .env
```

3. **Configuração de Senha de Acesso:**
Crie o arquivo `.streamlit/secrets.toml` com a senha desejada para bloquear o painel:
```toml
password = "sua_senha_aqui"
```

4. **Inicie o servidor:**
Na raiz do projeto, execute:
```bash
streamlit run app.py
```
