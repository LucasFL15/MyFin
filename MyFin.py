
import hashlib
import json
# Expressões regulares: usadas para reconhecer padrões no SQL antigo do banco.
import re
# Biblioteca padrão para acessar o banco de dados SQLite.
import sqlite3
import calendar
# date fornece a data atual; datetime valida e converte datas.
from datetime import date, datetime
# Path facilita construir caminhos de arquivos no Windows e em outros sistemas.
from pathlib import Path
# Pandas organiza os resultados das consultas em tabelas chamadas DataFrames.
import pandas as pd
# Plotly Express cria os gráficos interativos.
import plotly.express as px
# Streamlit monta a interface do aplicativo usando Python.
import streamlit as st
from contextlib import contextmanager

# O banco financas.db fica na mesma pasta deste arquivo.
DB_PATH = Path(__file__).with_name("financas.db")
BACKUP_DIR = Path(__file__).with_name("backups")

CONFIG_PATH = Path(__file__).with_name("config.json")

if not CONFIG_PATH.exists():
    st.error(
        "O arquivo de configuração não foi encontrado. "
        "Crie um arquivo chamado config.json na mesma pasta do aplicativo, "
        "com o caminho de sua preferência para o Google Drive."
    )
    st.stop()

with open(CONFIG_PATH, "r" , encoding = "utf-8") as file:
    config = json.load(file)

# Pasta de sincronização do banco de dados pelo Google Drive.
SYNC_DIR = Path(config["sync_dir"])
SYNC_DB_PATH = SYNC_DIR / "financas_sync.db"
SYNC_INFO_PATH = SYNC_DIR / "sync_info.json"

LOCAL_SYNC_INFO_PATH = Path(__file__).with_name("sync_local.json")

SYNC_DIR.mkdir(parents = True, exist_ok= True)

MAX_BACKUPS = 30

st.set_page_config(page_title="MyFin", page_icon="💰", layout="wide")

# Abre uma conexão com o banco SQLite para consultar ou alterar informações.
def get_connection(enable_foreign_keys=True):
    # Abre o arquivo do banco. Se não existir, o SQLite o cria.
    connection = sqlite3.connect(DB_PATH)
    if enable_foreign_keys:
        # Faz o SQLite respeitar as relações entre tabelas (chaves estrangeiras).
        connection.execute("PRAGMA foreign_keys = ON")
    return connection


def create_database_backup():
    """Cria uma cópia consistente do banco e mantém apenas os backups mais recentes."""
    # Não há nada para copiar quando o banco ainda não foi criado.
    if not DB_PATH.exists() or DB_PATH.stat().st_size == 0:
        return None

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_path = BACKUP_DIR / f"financas_{timestamp}.db"

    # O método backup() do SQLite gera uma cópia consistente mesmo com o banco em uso.
    source_connection = sqlite3.connect(DB_PATH)
    backup_connection = sqlite3.connect(backup_path)
    try:
        source_connection.backup(backup_connection)
    except Exception:
        backup_connection.close()
        source_connection.close()
        backup_path.unlink(missing_ok=True)
        raise
    else:
        backup_connection.close()
        source_connection.close()

    # Limita o armazenamento aos 30 backups mais recentes.
    existing_backups = sorted(
        BACKUP_DIR.glob("financas_*.db"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    for old_backup in existing_backups[MAX_BACKUPS:]:
        try:
            old_backup.unlink()
        except OSError:
            # Uma falha ao apagar um backup antigo não invalida a cópia recém-criada.
            pass

    return backup_path

def create_sync_backup():
    """Cria uma cópia consistente do banco na pasta sincronizada do Google Drive."""

    if not DB_PATH.exists() or DB_PATH.stat().st_size == 0:
        raise FileNotFoundError("O banco de dados local não existe ou está vazio.")

    SYNC_DIR.mkdir(parents=True, exist_ok=True)

    # Primeiro criamos um arquivo temporário.
    temp_path = SYNC_DIR / "financas_sync_temp.db"

    source_connection = sqlite3.connect(DB_PATH)
    backup_connection = sqlite3.connect(temp_path)

    try:
        # Gera uma cópia consistente do banco, mesmo que esteja em uso.
        source_connection.backup(backup_connection)

    except Exception:
        backup_connection.close()
        source_connection.close()
        temp_path.unlink(missing_ok=True)
        raise

    else:
        backup_connection.close()
        source_connection.close()

    # Só substitui o arquivo definitivo depois que a cópia terminou.
    temp_path.replace(SYNC_DB_PATH)

    # Registra informações sobre a versão enviada.
    sync_info = {
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "database_hash": calculate_file_hash(SYNC_DB_PATH),
    }

    # Salva as informações em um arquivo temporário.
    temp_info_path = SYNC_DIR / "sync_info_temp.json"

    with open(temp_info_path, "w", encoding="utf-8") as file:
        json.dump(sync_info, file, indent=4)

    # Publica o arquivo de controle depois de concluir sua gravação.
    temp_info_path.replace(SYNC_INFO_PATH)

    save_local_sync_info(sync_info["database_hash"])

    return SYNC_DB_PATH

def calculate_file_hash(file_path):
    """Calcula o hash do conteúdo lógico de um banco SQLite."""

    connection = sqlite3.connect(file_path)

    try:
        file_hash = hashlib.sha256()

        # Percorre a estrutura e os registros do banco.
        for line in connection.iterdump():
            file_hash.update((line + "\n").encode("utf-8"))

        return file_hash.hexdigest()

    finally:
        connection.close()

def save_local_sync_info(database_hash):
    """Registra a última versão sincronizada neste computador."""

    sync_info = {
        "database_hash": database_hash,
        "updated_at": datetime.now().isoformat(timespec="seconds"),
    }

    with open(LOCAL_SYNC_INFO_PATH, "w", encoding="utf-8") as file:
        json.dump(sync_info, file, indent=4)


def load_local_sync_info():
    """Lê as informações da última sincronização local."""

    if not LOCAL_SYNC_INFO_PATH.exists():
        return None

    with open(LOCAL_SYNC_INFO_PATH, "r", encoding="utf-8") as file:
        return json.load(file)

def check_sync_status():
    """Compara o banco local, o Drive e a última versão sincronizada."""

    if not DB_PATH.exists():
        return "Banco local inexistente"

    if not SYNC_DB_PATH.exists():
        return "Cópia do Google Drive inexistente"

    local_hash = calculate_file_hash(DB_PATH)
    drive_hash = calculate_file_hash(SYNC_DB_PATH)

    local_info = load_local_sync_info()

    if local_info is None:
        return "Primeira sincronização neste computador"

    last_hash = local_info["database_hash"]

    if local_hash == drive_hash == last_hash:
        return "Tudo sincronizado"

    if local_hash != last_hash and drive_hash == last_hash:
        return "Alterações locais pendentes"

    if local_hash == last_hash and drive_hash != last_hash:
        return "Nova versão disponível no Google Drive"

    return "Conflito: alterações diferentes nos dois locais"

def restore_sync_backup():
    """Importa a versão sincronizada do Google Drive para o banco local."""

    if not SYNC_DB_PATH.exists():
        raise FileNotFoundError(
            "Não existe uma cópia sincronizada no Google Drive."
        )

    # Abre o banco sincronizado.
    source_connection = sqlite3.connect(SYNC_DB_PATH)

    try:
        # Verifica a integridade do banco recebido.
        integrity = source_connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if integrity != "ok":
            raise sqlite3.DatabaseError(
                f"O banco sincronizado não passou na verificação: {integrity}"
            )

        # Preserva o banco local antes de qualquer alteração.
        create_database_backup()

        # Abre o banco local e transfere os dados usando o SQLite.
        destination_connection = sqlite3.connect(DB_PATH)

        try:
            source_connection.backup(destination_connection)
            save_local_sync_info(calculate_file_hash(DB_PATH))
        finally:
            destination_connection.close()

    finally:
        source_connection.close()

@contextmanager
def get_write_connection(enable_foreign_keys=True):
    """Abre uma conexão de gravação e sincroniza após confirmar a alteração."""

    # Primeiro, preserva uma cópia local antes de qualquer alteração.
    try:
        create_database_backup()
    except Exception as error:
        st.error(
            "Não foi possível criar o backup. Nenhuma alteração foi salva. "
            f"Detalhes: {error}"
        )
        st.stop()

    connection = get_connection(enable_foreign_keys=enable_foreign_keys)

    try:
        # Entrega a conexão para o trecho que executará o comando SQL.
        yield connection

        # Confirma a gravação antes de sincronizar.
        connection.commit()

    except Exception:
        # Se houver erro na gravação, desfaz a transação.
        connection.rollback()
        raise

    finally:
        connection.close()

    # A sincronização acontece somente depois da gravação local.
    try:
        create_sync_backup()
    except Exception as error:
        # Uma falha no Drive não desfaz uma alteração já salva localmente.
        st.session_state["sync_warning"] = (
            "Seus dados foram salvos neste computador, mas a sincronização "
            f"com o Google Drive falhou: {error}"
        )

# Cria as tabelas e adapta versões antigas do banco preservando os IDs.
def initialize_database():
    """Cria as tabelas e migra a restrição antiga de nomes globais das categorias."""
    connection = get_connection(enable_foreign_keys=False)
    try:
        # Executa vários comandos SQL em sequência, usados para criar as tabelas.
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                amount REAL NOT NULL CHECK(amount > 0),
                category_id INTEGER NOT NULL REFERENCES categories(id),
                description TEXT DEFAULT '',
                spent_on TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                month TEXT NOT NULL,
                category_id INTEGER NOT NULL REFERENCES categories(id),
                amount REAL NOT NULL CHECK(amount >= 0),
                UNIQUE(month, category_id)
            );
            """
        )
        # PRAGMA table_info lista as colunas; row[1] contém o nome da coluna.
        category_columns = [row[1] for row in connection.execute("PRAGMA table_info(categories)")]
        if "parent_id" not in category_columns:
            connection.execute(
                "ALTER TABLE categories ADD COLUMN parent_id INTEGER REFERENCES categories(id)"
            )
            connection.commit()
        # Consulta sqlite_master, que guarda a definição SQL das tabelas.
        schema_row = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='categories'"
        ).fetchone()
        category_schema = schema_row[0] if schema_row else ""
        has_global_name_unique = bool(
            re.search(r"\bname\s+text\s+not\s+null\s+unique\b", category_schema, re.IGNORECASE)
            or re.search(r"\bunique\s*\(\s*name\s*\)", category_schema, re.IGNORECASE)
        )
        # Verifica se o banco antigo impedia nomes repetidos globalmente.
        if has_global_name_unique:
            # Mantém os IDs das categorias para preservar as referências dos gastos e orçamentos existentes.
            # Inicia uma transação de escrita para fazer a migração de forma controlada.
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                CREATE TABLE categories_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    parent_id INTEGER REFERENCES categories_new(id)
                )
                """
            )
            connection.execute(
                "INSERT INTO categories_new(id, name, parent_id) "
                "SELECT id, name, parent_id FROM categories"
            )
            connection.execute("DROP TABLE categories")
            connection.execute("ALTER TABLE categories_new RENAME TO categories")
            connection.commit()
        # Nomes de categorias principais são únicos; nomes de subcategorias só precisam ser únicos
        # dentro da própria categoria principal.
        connection.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_categories_main_name "
            "ON categories(name) WHERE parent_id IS NULL"
        )
        connection.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_categories_sub_name_parent "
            "ON categories(parent_id, name) WHERE parent_id IS NOT NULL"
        )
        connection.execute("PRAGMA foreign_keys = ON")
        connection.commit()
    finally:
        connection.close()

# Lê as categorias no banco e retorna os dados em um DataFrame.
def load_categories():
    with get_connection() as connection:
        return pd.read_sql_query(
            "SELECT id, name, parent_id FROM categories "
            "ORDER BY COALESCE(parent_id, id), parent_id, name",
            connection,
        )

# Lê os gastos; month filtra por AAAA-MM e a ordenação usa a data completa da compra.
def load_expenses(month=None):
    # A consulta SQL combina despesas e categorias para recuperar nomes e hierarquia.
    query = """
        SELECT
            e.id,
            e.amount,
            e.category_id,
            child.name AS category,
            child.parent_id,
            parent.name AS parent_name,
            e.description,
            e.spent_on,
            substr(e.spent_on, 1, 7) AS reference_month,
            CASE
                WHEN parent.id IS NULL THEN child.name
                ELSE parent.name || ' › ' || child.name
            END AS category_path,
            COALESCE(parent.id, child.id) AS budget_category_id,
            COALESCE(parent.name, child.name) AS main_category,
            CASE
                WHEN parent.id IS NULL THEN 'Sem subcategoria'
                ELSE child.name
            END AS subcategory_name
        FROM expenses AS e
        JOIN categories AS child ON child.id = e.category_id
        LEFT JOIN categories AS parent ON parent.id = child.parent_id
    """
    parameters = ()
    # Se um mês foi informado, acrescenta um filtro SQL.
    if month:
        # O ? é um parâmetro SQL; o valor do mês é enviado separadamente.
        query += " WHERE substr(e.spent_on, 1, 7) = ?"
        parameters = (month,)
    query += " ORDER BY e.spent_on DESC, e.id DESC"
    with get_connection() as connection:
        return pd.read_sql_query(query, connection, params=parameters)

# Lê os limites das categorias principais para o mês informado.
def load_budgets(month):
    with get_connection() as connection:
        return pd.read_sql_query(
            """
            SELECT budgets.category_id, categories.name AS category, budgets.amount
            FROM budgets
            JOIN categories ON categories.id = budgets.category_id
            WHERE budgets.month = ? AND categories.parent_id IS NULL
            ORDER BY categories.name
            """,
            connection,
            params=(month,),
        )

# Formata um número como moeda brasileira, por exemplo R$ 1.234,56.
def format_money(value):
    return f"R$ {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

# Cria rótulos para os seletores, distinguindo categoria principal e subcategoria.
def category_display_labels(category_frame):
    labels = {}
    # Percorre cada linha do DataFrame; '_' ignora o índice.
    for _, row in category_frame.iterrows():
        if pd.isna(row.parent_id):
            labels[int(row.id)] = f"{row['name']} (principal)"
        else:
            parent_row = category_frame[category_frame.id == int(row.parent_id)]
            parent_name = parent_row.iloc[0]["name"] if not parent_row.empty else "Categoria"
            labels[int(row.id)] = f"{parent_name} › {row['name']} (subcategoria)"
    return labels

# Monta as opções de subcategoria de uma categoria principal específica.
def get_children_options(children_frame, parent_id):
    selected_children = children_frame[children_frame.parent_id == parent_id]
    # O texto aparece na tela; o ID é o valor que será salvo no banco.
    options = {"— Sem subcategoria —": int(parent_id)}
    # O valor salvo é o ID, não o nome; assim, subcategorias com nomes iguais não se confundem.
    for _, row in selected_children.iterrows():
        options[row["name"]] = int(row["id"])
    return options

# Faz uma cópia ao iniciar a sessão, antes de possíveis ajustes na estrutura do banco.
# O session_state impede que o backup seja repetido a cada atualização da tela.
if not st.session_state.get("initial_backup_done", False):
    try:
        create_database_backup()
    except Exception as error:
        st.error(
            "Não foi possível criar o backup inicial. O aplicativo foi interrompido "
            f"para proteger seus dados. Detalhes: {error}"
        )
        st.stop()
    st.session_state["initial_backup_done"] = True

# Prepara o banco antes de carregar os dados e montar a interface.
initialize_database()

if "sync_warning" in st.session_state:
    st.warning(st.session_state.pop("sync_warning"))

st.title("💰 MyFin")

st.caption("Controle seus gastos, acompanhe seus limites e entenda para onde seu dinheiro está indo.")

# Campo na barra lateral que escolhe o mês exibido pelo aplicativo.
reference_month = st.sidebar.text_input(
    "Mês de referência (AAAA-MM)", value=date.today().strftime("%Y-%m")
).strip()
try:
    datetime.strptime(reference_month, "%Y-%m")
except ValueError:
    st.sidebar.error("Use o formato AAAA-MM, por exemplo 2026-12.")
    st.stop()

# Carrega categorias para reutilizá-las nas várias abas.
categories = load_categories()

main_categories = categories[categories.parent_id.isna()].copy()

subcategories = categories[categories.parent_id.notna()].copy()

month_expenses = load_expenses(reference_month)

month_budgets = load_budgets(reference_month)

# Cria as cinco abas principais do aplicativo.
tab_dashboard, tab_charts, tab_add, tab_budgets, tab_history, tab_categories = st.tabs(
    [
        "📊 Visão geral",
        "📈 Gráficos",
        "➕ Novo gasto",
        "🎯 Orçamentos",
        "📚 Histórico",
        "⚙️ Categorias"
    ]
)

# ABA 1: visão geral, indicadores e limites.
with tab_dashboard:
    st.subheader(f"Resumo de {reference_month}")
    spent_total = float(month_expenses.amount.sum()) if not month_expenses.empty else 0.0
    budget_total = float(month_budgets.amount.sum()) if not month_budgets.empty else 0.0
    remaining = budget_total - spent_total
    # Divide a interface em três colunas para os indicadores.
    metric_a, metric_b, metric_c = st.columns(3)
    metric_a.metric("Total gasto", format_money(spent_total))
    metric_b.metric("Orçamento definido", format_money(budget_total))
    metric_c.metric(
        "Saldo do orçamento",
        format_money(remaining),
        delta=format_money(remaining) if budget_total else None,
    )
    st.divider()
    st.markdown("#### Limites das categorias principais")
    if month_budgets.empty:
        st.info("Defina seus limites na aba Orçamentos.")
    else:
        spent_by_main = (
            month_expenses.groupby("budget_category_id").amount.sum().to_dict()
            if not month_expenses.empty else {}
        )
        for _, budget in month_budgets.iterrows():
            current_spent = float(spent_by_main.get(int(budget.category_id), 0.0))
            limit = float(budget.amount)
            proportion = current_spent / limit if limit > 0 else 0
            # Escapa o símbolo de moeda no Markdown para que ele não seja interpretado como LaTeX.
            spent_label = format_money(current_spent).replace("$", r"\$")
            limit_label = format_money(limit).replace("$", r"\$")
            st.markdown(f"**{budget.category}** — {spent_label} / {limit_label}")
            st.progress(min(proportion, 1.0))
            if proportion >= 1:
                st.caption("Limite atingido ou ultrapassado.")
            elif proportion >= 0.8:
                st.caption("Atenção: você já utilizou pelo menos 80% do limite.")
    # Mostra os 10 lançamentos mais recentes de todos os meses, não apenas do mês selecionado.
    recent_expenses = (
        load_expenses()
        .sort_values("id", ascending=False)
        .head(10)
        .copy()
    )
    if not recent_expenses.empty:
        st.divider()
        st.markdown("#### Lançamentos recentes")
        recent = recent_expenses.copy()
        recent["Data"] = pd.to_datetime(recent.spent_on).dt.strftime("%d/%m/%Y")
        recent["amount"] = recent.amount.map(format_money)
        recent = recent.rename(
            columns={
                "amount": "Valor",
                "category_path": "Categoria",
                "description": "Descrição"
            }
        )
        st.dataframe(
            recent[["Data", "Categoria", "Descrição", "Valor"]],
            hide_index=True,
            use_container_width=True,
        )

# ABA 2: gráficos e análise de gastos.
with tab_charts:
    st.subheader(f"Análise de gastos — {reference_month}")

    if main_categories.empty:
        st.info("Crie uma categoria principal para visualizar as análises.")
    else:
        # Escolhe uma categoria principal; os gráficos mostrarão apenas suas subcategorias.
        selected_chart_category = st.selectbox(
            "Categoria principal",
            main_categories.name.tolist(),
            key="analysis_main_category",
        )

        # Separa os gastos do mês que pertencem à categoria selecionada.
        category_expenses = month_expenses[
            month_expenses.main_category == selected_chart_category
        ].copy()
        category_total = (
            float(category_expenses.amount.sum())
            if not category_expenses.empty else 0.0
        )

        st.metric(
            f"Total gasto em {selected_chart_category}",
            format_money(category_total),
        )

        if category_expenses.empty:
            st.info("Ainda não há gastos nesta categoria no mês selecionado.")
        else:
            # Verifica se a categoria possui subcategorias cadastradas.
            selected_main_id = int(
                main_categories.loc[
                    main_categories.name == selected_chart_category, "id"
                ].iloc[0]
            )
            category_subcategories = subcategories[
                subcategories.parent_id == selected_main_id
            ]

            # Soma os gastos por subcategoria dentro da categoria selecionada.
            chart_data = category_expenses.groupby(
                "subcategory_name", as_index=False
            ).amount.sum()
            chart_data["subcategory_label"] = chart_data["subcategory_name"].replace(
                {"Sem subcategoria": "Direto na categoria"}
            )

            has_subcategory_expenses = (
                chart_data["subcategory_name"] != "Sem subcategoria"
            ).any()

            if category_subcategories.empty:
                st.info(
                    "Esta categoria ainda não possui subcategorias cadastradas. "
                    "O total gasto está indicado acima."
                )
            elif not has_subcategory_expenses:
                st.info(
                    "Ainda não há gastos registrados nas subcategorias desta categoria. "
                    "Os lançamentos feitos diretamente nela já estão incluídos no total acima."
                )
            else:
                # Usa a mesma sequência de cores nos dois gráficos para cada subcategoria.
                subcategory_order = chart_data.sort_values(
                    "amount", ascending=False
                )["subcategory_label"].tolist()
                color_sequence = px.colors.qualitative.Set2
                color_map = {
                    name: color_sequence[index % len(color_sequence)]
                    for index, name in enumerate(chart_data["subcategory_label"].tolist())
                }
                pie_column, bar_column = st.columns(2)

                with pie_column:
                    st.markdown("#### Distribuição dos gastos")
                    pie_figure = px.pie(
                        chart_data,
                        names="subcategory_label",
                        values="amount",
                        hole=0.48,
                        color="subcategory_label",
                        color_discrete_map=color_map,
                        category_orders={"subcategory_label": subcategory_order},
                    )
                    pie_figure.update_traces(
                        textposition="inside",
                        textinfo="percent",
                        hovertemplate=(
                            "%{label}<br>Gasto: R$ %{value:.2f}<br>"
                            "Participação: %{percent}<extra></extra>"
                        ),
                    )
                    pie_figure.update_layout(
                        margin=dict(t=15, b=15, l=10, r=10),
                        legend_title_text="Subcategoria",
                    )
                    st.plotly_chart(pie_figure, use_container_width=True)

                with bar_column:
                    st.markdown("#### Gastos por subcategoria")
                    bar_data = chart_data.sort_values("amount", ascending=True)
                    bar_figure = px.bar(
                        bar_data,
                        x="amount",
                        y="subcategory_label",
                        orientation="h",
                        color="subcategory_label",
                        color_discrete_map=color_map,
                        text=bar_data["amount"].map(format_money),
                        category_orders={
                            "subcategory_label": bar_data["subcategory_label"].tolist()
                        },
                        labels={
                            "amount": "Gasto (R$)",
                            "subcategory_label": "Subcategoria",
                        },
                    )
                    bar_figure.update_traces(
                        textposition="outside",
                        cliponaxis=False,
                        hovertemplate="%{y}<br>Gasto: R$ %{x:.2f}<extra></extra>"
                    )
                    bar_figure.update_layout(
                        margin=dict(t=15, b=15, l=10, r=20),
                        showlegend=False,
                        xaxis_title="Gasto (R$)",
                        yaxis_title=None,
                    )
                    st.plotly_chart(bar_figure, use_container_width=True)

                if (chart_data["subcategory_name"] == "Sem subcategoria").any():
                    st.caption(
                        "‘Direto na categoria’ representa gastos lançados na categoria principal, "
                        "sem escolher uma subcategoria. Esses valores também entram no total."
                    )

# ABA 3: formulário para cadastrar um gasto.
with tab_add:
    st.subheader("Adicionar gasto")
    st.caption(
        f"Escolha a data da compra dentro do mês de referência {reference_month}."
    )
    if main_categories.empty:
        st.warning("Crie uma categoria principal antes de registrar gastos.")
    else:
        with st.container(border = True):
            selected_main_name = st.selectbox("Categoria principal", main_categories.name.tolist())
            selected_main_id = int(
                main_categories.loc[main_categories.name == selected_main_name, "id"].iloc[0]
            )
            choices = get_children_options(subcategories, selected_main_id)
            selected_sub_name = st.selectbox("Subcategoria", list(choices.keys()))
            # Define os limites do calendário para impedir uma data fora do mês selecionado.
            month_start = datetime.strptime(f"{reference_month}-01", "%Y-%m-%d").date()
            last_day = calendar.monthrange(month_start.year, month_start.month)[1]
            month_end = date(month_start.year, month_start.month, last_day)
            today = date.today()
            default_spent_on = today if month_start <= today <= month_end else month_start

            # Agrupa os campos; eles são enviados juntos ao clicar no botão.
            with st.form("new_expense_form", clear_on_submit=True, border = False):
                spent_on = st.date_input(
                    "Data da compra",
                    value=default_spent_on,
                    min_value=month_start,
                    max_value=month_end,
                    format="DD/MM/YYYY",
                    key=f"new_expense_date_{reference_month}",
                )
                amount = st.number_input("Valor (R$)", min_value=0.01, step=1.0, format="%.2f")
                description = st.text_input("Descrição (opcional)", placeholder="Ex.: lanche depois da aula")
                if st.form_submit_button("Salvar gasto", type="primary"):
                    # Salva a data escolhida no formato ISO, que permite ordenar corretamente no SQLite.
                    stored_date = spent_on.isoformat()
                    with get_write_connection() as connection:
                        connection.execute(
                            "INSERT INTO expenses(amount, category_id, description, spent_on) VALUES (?, ?, ?, ?)",
                            (float(amount), choices[selected_sub_name], description.strip(), stored_date),
                        )
                    st.success(f"Gasto registrado em {spent_on.strftime('%d/%m/%Y')}!")
                    st.rerun()

# ABA 4: definição dos orçamentos mensais.
with tab_budgets:
    st.subheader(f"Orçamentos de {reference_month}")
    st.write(
        "Os limites são definidos nas categorias principais. "
        "Todos os gastos das subcategorias entram automaticamente nessa soma."
    )
    existing_budgets = {
        int(row.category_id): float(row.amount) for _, row in month_budgets.iterrows()
    }
    with st.form("monthly_budgets_form"):
        values = {}
        columns = st.columns(2)
        for index, (_, category) in enumerate(main_categories.iterrows()):
            with columns[index % 2]:
                category_id = int(category.id)
                values[category_id] = st.number_input(
                    f"{category['name']} (R$)",
                    min_value=0.0,
                    step=10.0,
                    value=existing_budgets.get(category_id, 0.0),
                    key=f"budget_{reference_month}_{category_id}",
                )
        if st.form_submit_button("Salvar orçamentos", type="primary"):
            with get_write_connection() as connection:
                for category_id, value in values.items():
                    if value > 0:
                        connection.execute(
                            """
                            INSERT INTO budgets(month, category_id, amount) VALUES (?, ?, ?)
                            ON CONFLICT(month, category_id)
                            DO UPDATE SET amount = excluded.amount
                            """,
                            (reference_month, category_id, float(value)),
                        )
                    else:
                        connection.execute(
                            "DELETE FROM budgets WHERE month = ? AND category_id = ?",
                            (reference_month, category_id),
                        )
            st.success(f"Orçamentos de {reference_month} atualizados!")
            st.rerun()

# ABA 5: histórico, edição e exclusão de lançamentos.
with tab_history:
    st.subheader("Histórico de gastos")
    all_expenses = load_expenses()
    if all_expenses.empty:
        st.info("Seus lançamentos aparecerão aqui.")
    else:
        #Criação dos filtros
        filter_month, filter_main, filter_sub = st.columns(3)

        #Filtro de Mês
        month_options = ["Todos"] + sorted(
            all_expenses.reference_month.unique().tolist(),
            reverse=True
        )
        with filter_month:
            selected_month = st.selectbox(
                "Mês",
                month_options
            )

        #Filtro de Categoria
        main_options = ["Todas"] + main_categories.name.tolist()
        with filter_main:
            selected_main = st.selectbox(
                "Categoria principal",
                main_options
            )

        #Filtro de SubCategoria
        selected_main_id = None
        selected_sub = "Todas"

        with filter_sub:
            if selected_main != "Todas":
                selected_main_id = int(
                    main_categories.loc[
                        main_categories.name == selected_main,
                        "id"
                    ].iloc[0]
                )

                children = subcategories[
                    subcategories.parent_id == selected_main_id
                ]

                sub_options = ["Todas", "Sem subcategoria"] + children.name.tolist()

                selected_sub = st.selectbox(
                    "Subcategoria",
                    sub_options
                )
            else:
                st.selectbox(
                    "Subcategoria",
                    ["Selecione uma categoria principal"],
                    disabled=True
                )

        # Cria uma cópia dos gastos para aplicar os filtros.
        filtered_expenses = all_expenses.copy()

        # Filtra pelo mês selecionado.
        if selected_month != "Todos":
            filtered_expenses = filtered_expenses[
                filtered_expenses.reference_month == selected_month
            ]

        # Filtra pela categoria principal.
        if selected_main != "Todas":
            filtered_expenses = filtered_expenses[
                filtered_expenses.main_category == selected_main
            ]

        # Filtra pela subcategoria.
        if selected_sub != "Todas":
            filtered_expenses = filtered_expenses[
                filtered_expenses.subcategory_name == selected_sub
            ]

        if filtered_expenses.empty:
            st.info("Nenhum gasto encontrado com os filtros selecionados.")
        else:
            # Cria uma cópia para formatar a tabela sem alterar os dados originais.
            history_view = filtered_expenses.copy()
            history_view["Data"] = pd.to_datetime(history_view.spent_on).dt.strftime("%d/%m/%Y")
            history_view["Valor"] = history_view.amount.map(format_money)
            history_view = history_view.rename(
                columns={"id": "ID", "category_path": "Categoria", "description": "Descrição"}
            )
            st.dataframe(
                history_view[["ID", "Data", "Categoria", "Descrição", "Valor"]],
                hide_index=True,
                use_container_width=True,
            )
            st.markdown("#### Editar ou excluir lançamento")
            expense_labels = filtered_expenses.apply(
                lambda row: (
                    f"{int(row.id)} — {datetime.strptime(str(row.spent_on), '%Y-%m-%d').strftime('%d/%m/%Y')} — "
                    f"{row.category_path} — {format_money(row.amount)}"
                ),
                axis=1,
            ).tolist()
            selected_label = st.selectbox("Lançamento", expense_labels)
            # Extrai o ID do começo do rótulo escolhido e converte o texto para inteiro.
            selected_id = int(selected_label.split(" — ")[0])
            selected_row = filtered_expenses[filtered_expenses.id == selected_id].iloc[0]
            # Formulário que permite alterar os dados do lançamento selecionado.
            with st.form("edit_expense_form"):
                edited_amount = st.number_input(
                    "Valor (R$)", min_value=0.01, step=1.0,
                    value=float(selected_row.amount), format="%.2f"
                )
                current_spent_on = datetime.strptime(str(selected_row.spent_on), "%Y-%m-%d").date()
                edited_spent_on = st.date_input(
                    "Data da compra",
                    value=current_spent_on,
                    format="DD/MM/YYYY",
                    key=f"edit_expense_date_{selected_id}",
                )
                parent_default = (
                    selected_row.parent_name
                    if pd.notna(selected_row.parent_name)
                    else selected_row.category
                )
                main_names = main_categories.name.tolist()
                parent_index = main_names.index(parent_default) if parent_default in main_names else 0
                edited_parent_name = st.selectbox(
                    "Categoria principal", main_names, index=parent_index
                )
                edited_parent_id = int(
                    main_categories.loc[main_categories.name == edited_parent_name, "id"].iloc[0]
                )
                edited_choices = get_children_options(subcategories, edited_parent_id)
                current_subcategory = (
                    selected_row.category
                    if pd.notna(selected_row.parent_name)
                    else "— Sem subcategoria —"
                )
                if current_subcategory not in edited_choices:
                    current_subcategory = "— Sem subcategoria —"
                edited_sub_name = st.selectbox(
                    "Subcategoria",
                    list(edited_choices.keys()),
                    index=list(edited_choices.keys()).index(current_subcategory),
                )
                edited_description = st.text_input(
                    "Descrição", value=selected_row.description or ""
                )
                if st.form_submit_button("Salvar alterações", type="primary"):
                    with get_write_connection() as connection:
                        connection.execute(
                            """
                            UPDATE expenses
                            SET amount = ?, category_id = ?, description = ?, spent_on = ?
                            WHERE id = ?
                            """,
                            (
                                float(edited_amount),
                                edited_choices[edited_sub_name],
                                edited_description.strip(),
                                edited_spent_on.isoformat(),
                                selected_id,
                            ),
                        )
                    st.success("Lançamento atualizado!")
                    st.rerun()
            # Ao clicar, executa um DELETE para remover o gasto selecionado.
            if st.button("Excluir lançamento selecionado"):
                with get_write_connection() as connection:
                    connection.execute("DELETE FROM expenses WHERE id = ?", (selected_id,))
                st.success("Lançamento excluído.")
                st.rerun()

# ABA 6: criação, renomeação e exclusão de categorias.
with tab_categories:
    st.subheader("Categorias e subcategorias")
    st.markdown("#### Criar categoria")
    with st.form("create_category_form", clear_on_submit=True):
        category_type = st.radio(
            "Tipo", ["Categoria principal", "Subcategoria"], horizontal=True
        )
        chosen_parent_name = None
        if category_type == "Subcategoria" and not main_categories.empty:
            chosen_parent_name = st.selectbox(
                "Categoria principal", main_categories.name.tolist()
            )
        new_category_name = st.text_input("Nome", placeholder="Ex.: Lanches")
        # Ao enviar o formulário, insere a nova categoria no banco.
        if st.form_submit_button("Criar"):
            clean_name = new_category_name.strip()
            if not clean_name:
                st.error("Digite um nome.")
            elif category_type == "Subcategoria" and chosen_parent_name is None:
                st.error("Crie uma categoria principal primeiro.")
            else:
                parent_id = (
                    None
                    if category_type == "Categoria principal"
                    else int(
                        main_categories.loc[
                            main_categories.name == chosen_parent_name, "id"
                        ].iloc[0]
                    )
                )
                try:
                    with get_write_connection() as connection:
                        connection.execute(
                            "INSERT INTO categories(name, parent_id) VALUES (?, ?)",
                            (clean_name, parent_id),
                        )
                    st.success("Categoria criada!")
                    st.rerun()
                except sqlite3.IntegrityError:
                    if parent_id is None:
                        st.error("Já existe uma categoria principal com esse nome.")
                    else:
                        st.error("Essa subcategoria já existe dentro dessa categoria principal.")
    st.divider()
    st.markdown("#### Estrutura atual")
    for _, parent in main_categories.iterrows():
        st.markdown(f"**{parent['name']}**")
        parent_children = subcategories[subcategories.parent_id == parent.id]
        st.caption(
            " · ".join(parent_children.name.tolist())
            if not parent_children.empty
            else "Sem subcategorias."
        )
    st.divider()
    st.markdown("#### Renomear ou excluir categoria")
    display_labels = category_display_labels(categories)
    if display_labels:
        chosen_id = st.selectbox(
            "Categoria", list(display_labels.keys()),
            format_func=lambda category_id: display_labels[category_id],
        )
        chosen_category = categories[categories.id == chosen_id].iloc[0]
        with st.form("rename_category_form"):
            renamed = st.text_input("Novo nome", value=chosen_category["name"])
            if st.form_submit_button("Salvar nome"):
                clean_renamed = renamed.strip()
                if not clean_renamed:
                    st.error("O nome não pode ficar vazio.")
                else:
                    try:
                        with get_write_connection() as connection:
                            connection.execute(
                                "UPDATE categories SET name = ? WHERE id = ?",
                                (clean_renamed, chosen_id),
                            )
                        st.success("Nome atualizado.")
                        st.rerun()
                    # Trata conflitos como nomes duplicados ou relações inválidas.
                    except sqlite3.IntegrityError:
                        st.error(
                            "Já existe uma categoria com esse nome no mesmo nível ou dentro da mesma categoria principal."
                        )
        with get_connection() as connection:
            linked_records = connection.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM expenses WHERE category_id = ?) +
                    (SELECT COUNT(*) FROM budgets WHERE category_id = ?)
                """,
                (chosen_id, chosen_id),
            ).fetchone()[0]
            child_count = connection.execute(
                "SELECT COUNT(*) FROM categories WHERE parent_id = ?", (chosen_id,)
            ).fetchone()[0]
        if linked_records == 0 and child_count == 0:
            if st.button("Excluir categoria selecionada"):
                with get_write_connection() as connection:
                    connection.execute(
                        "DELETE FROM categories WHERE id = ?", (chosen_id,)
                    )
                st.success("Categoria excluída.")
                st.rerun()
        else:
            st.caption(
                "Não é possível excluir enquanto houver gastos, orçamentos ou subcategorias vinculados. "
                "Você pode renomear normalmente."
            )

st.sidebar.divider()

if st.sidebar.button("Sincronizar agora"):
    try:
        sync_path = create_sync_backup()
        st.sidebar.success("Cópia criada com sucesso!")
        st.sidebar.caption(f"Arquivo: {sync_path.name}")

    except Exception as error:
        st.sidebar.error(f"Falha na sincronização: {error}")

st.sidebar.caption(
    "Dados locais em financas.db. "
    "Backups automáticos ficam na pasta backups/."
)

if st.sidebar.button("Receber dados do Google Drive"):
    try:
        restore_sync_backup()
        st.sidebar.success("Dados recebidos com sucesso!")
        st.rerun()

    except Exception as error:
        st.sidebar.error(f"Falha ao receber os dados: {error}")

st.sidebar.divider()
st.sidebar.markdown("### Estado da sincronização")

sync_status = check_sync_status()

if sync_status == "Tudo sincronizado":
    st.sidebar.success(sync_status)

elif sync_status == "Nova versão disponível no Google Drive":
    st.sidebar.info(sync_status)

elif sync_status == "Alterações locais pendentes":
    st.sidebar.warning(sync_status)

else:
    st.sidebar.error(sync_status)