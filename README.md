# 💰 MyFin

Aplicativo pessoal de controle financeiro desenvolvido em **Python e Streamlit**, com banco de dados SQLite. O objetivo é facilitar o registro de despesas, o acompanhamento de orçamentos e a análise dos hábitos de consumo.

O projeto foi desenvolvido para uso pessoal, com foco em simplicidade, organização e possibilidade de evolução. Com o objetivo sendo, além de controle financeiro, desenvolver um projeto pessoal e ir progedindo e evoluindo aos poucos.

## ✨ Funcionalidades

### 📊 Visão geral
- Resumo dos gastos do mês.
- Acompanhamento do orçamento definido.
- Visualização do saldo disponível.
- Indicadores de consumo por categoria.
- Lista dos lançamentos mais recentes.

### 📈 Gráficos e análises
- Distribuição dos gastos por subcategoria.
- Gráficos de pizza e barras.
- Análise individual das categorias principais.
- Consolidação dos gastos por subcategoria.

### ➕ Registro de despesas
- Cadastro de novos gastos.
- Seleção de categoria e subcategoria.
- Registro da data da compra.
- Campo opcional para descrição.

### 🎯 Orçamentos
- Definição de limites mensais por categoria principal.
- Acompanhamento dos valores utilizados.
- Identificação de limites atingidos ou próximos de serem atingidos.

### 📚 Histórico
- Consulta dos lançamentos anteriores.
- Filtros por mês, categoria principal e subcategoria.
- Edição e exclusão de despesas.

### ⚙️ Gerenciamento de categorias
- Criação de categorias principais.
- Criação de subcategorias.
- Renomeação e exclusão de categorias.
- Organização hierárquica das despesas.

## 🛠️ Tecnologias utilizadas

- **Python** — linguagem principal.
- **Streamlit** — interface do aplicativo.
- **SQLite** — armazenamento dos dados.
- **Pandas** — manipulação e organização dos dados.
- **Plotly** — visualização de dados e gráficos.
- **Git e GitHub** — versionamento e gerenciamento do código.
- **Google Drive** — sincronização do banco de dados entre computadores.

## 🚀 Instalação e execução

### 1. Pré-requisitos

- Python instalado.
- Git instalado.
- Conta Google com Google Drive para a sincronização entre computadores.

### 2. Clonar o repositório

```bash
git clone https://github.com/LucasFL15/MyFin.git
```

### 3. Instalar as dependências

```bash
pip install -r requirements.txt
```

### 4. Configurar a sincronização

O aplicativo utiliza uma pasta do Google Drive para armazenar uma cópia sincronizada do banco de dados.

Dentro da pasta do aplicativo, crie um arquivo chamado "config.json" com essa estrutura:

```bash
{
    "sync_dir": "CAMINHO_DA_PASTA_DE_SINCRONIZAÇÃO_GOOGLE_DRIVE"
}
```

Ajuste o caminho conforme a localização do Google Drive no computador e da pasta de sincronização escolhida dentro do Google Drive.

Certifique-se de que a pasta esteja disponível localmente e sincronizada.

### 5. Executar o aplicativo

```bash
python -m streamlit run MyFin.py
```

O Streamlit abrirá o aplicativo no navegador.

## ☁️ Sincronização entre computadores

O aplicativo utiliza SQLite localmente e o Google Drive para compartilhar cópias do banco de dados.

O funcionamento é dividido em duas partes:

**Envio automático**
- Após uma alteração no banco local, é criada uma cópia consistente utilizando o mecanismo de backup do SQLite.
- A cópia é armazenada na pasta sincronizada do Google Drive.
- Um arquivo `sync_info.json` registra o horário e o hash da versão enviada.

**Recebimento manual**
- O aplicativo permite importar a versão disponível no Google Drive.
- Antes da substituição dos dados locais, é criado um backup.
- A integridade do banco recebido é verificada.
- Após o recebimento, a interface é atualizada automaticamente.

**Diagnóstico de sincronização**
- Compara o banco local, o banco do Google Drive e a última versão sincronizada.
- Identifica alterações locais pendentes.
- Identifica novas versões disponíveis no Drive.
- Detecta possíveis conflitos entre versões.

### Cuidados importantes

- Não utilize o aplicativo simultaneamente em dois computadores.
- Antes de trocar de computador, aguarde o Google Drive concluir a sincronização.
- Quando houver uma nova versão disponível, utilize a opção **Receber dados do Google Drive**.
- Mantenha os backups locais.
- Não exclua manualmente os arquivos de sincronização.

## 🗄️ Estrutura dos arquivos

```text
MyFin/
│
├── MyFin.py
├── requirements.txt
├── README.md
├── .gitignore
│
├── financas.db
│
├── backups/
│
├── config.json
└── sync_local.json
```

Os arquivos de banco de dados, backups e controle local são mantidos fora do versionamento do GitHub.

## 🔒 Segurança e privacidade

O repositório contém o código-fonte do aplicativo, não os dados financeiros pessoais.

- O banco SQLite é armazenado localmente.
- A sincronização é realizada por meio do Google Drive.
- Os arquivos financeiros e temporários são excluídos do Git pelo `.gitignore`.

## 🗺️ Próximas melhorias

O projeto continua em desenvolvimento. Algumas melhorias planejadas incluem:

- Evolução mensal dos gastos por subcategoria.
- Comparação entre períodos.
- Análise de frequência e valor médio das despesas.
- Identificação de gastos recorrentes.
- Previsões financeiras.
- Metas de economia.
- Reformulação visual da interface.
- Disponibilização de uma versão mobile para praticidade

---

**MyFin**