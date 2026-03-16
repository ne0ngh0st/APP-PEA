import streamlit as st
import pandas as pd
import requests
import plotly.express as px
import plotly.graph_objects as go
import io

ESTADOS_BR = {
    "11": "Rondônia", "12": "Acre", "13": "Amazonas", "14": "Roraima",
    "15": "Pará", "16": "Amapá", "17": "Tocantins", "21": "Maranhão",
    "22": "Piauí", "23": "Ceará", "24": "Rio Grande do Norte",
    "25": "Paraíba", "26": "Pernambuco", "27": "Alagoas", "28": "Sergipe",
    "29": "Bahia", "31": "Minas Gerais", "32": "Espírito Santo",
    "33": "Rio de Janeiro", "35": "São Paulo", "41": "Paraná",
    "42": "Santa Catarina", "43": "Rio Grande do Sul",
    "50": "Mato Grosso do Sul", "51": "Mato Grosso", "52": "Goiás",
    "53": "Distrito Federal",
}

REGIOES = {
    "Norte": ["11", "12", "13", "14", "15", "16", "17"],
    "Nordeste": ["21", "22", "23", "24", "25", "26", "27", "28", "29"],
    "Sudeste": ["31", "32", "33", "35"],
    "Sul": ["41", "42", "43"],
    "Centro-Oeste": ["50", "51", "52", "53"],
}

UF_SIGLA = {
    "11": "RO", "12": "AC", "13": "AM", "14": "RR", "15": "PA", "16": "AP",
    "17": "TO", "21": "MA", "22": "PI", "23": "CE", "24": "RN", "25": "PB",
    "26": "PE", "27": "AL", "28": "SE", "29": "BA", "31": "MG", "32": "ES",
    "33": "RJ", "35": "SP", "41": "PR", "42": "SC", "43": "RS", "50": "MS",
    "51": "MT", "52": "GO", "53": "DF",
}

ANO_BASE_PEA = 2010
ANO_BASE_POP = 2022
ANO_BASE_PIB_PC = 2021


st.set_page_config(
    page_title="PEA + Poder de Compra (Proxy) - Brasil",
    page_icon="📊",
    layout="wide",
)


def normalizar_0_100(series):
    s = pd.to_numeric(series, errors="coerce")
    s_min = s.min()
    s_max = s.max()
    if pd.isna(s_min) or pd.isna(s_max) or s_max == s_min:
        return pd.Series(0, index=s.index, dtype=float)
    return ((s - s_min) / (s_max - s_min)) * 100


def aplicar_indexador(df_base, ano_referencia, indice_anual_pct):
    indice_decimal = indice_anual_pct / 100
    fator_pea = (1 + indice_decimal) ** (ano_referencia - ANO_BASE_PEA)
    fator_pop = (1 + indice_decimal) ** (ano_referencia - ANO_BASE_POP)
    fator_pib_pc = (1 + indice_decimal) ** (ano_referencia - ANO_BASE_PIB_PC)

    df_ajustado = df_base.copy()
    df_ajustado["pea_total"] = df_ajustado["pea_total"] * fator_pea
    df_ajustado["populacao"] = df_ajustado["populacao"] * fator_pop
    df_ajustado["pib_per_capita"] = df_ajustado["pib_per_capita"] * fator_pib_pc
    df_ajustado["pib_total_proxy"] = (
        df_ajustado["pib_per_capita"] * df_ajustado["populacao"]
    )

    populacao_sem_zero = df_ajustado["populacao"].replace(0, pd.NA)
    df_ajustado["pea_per_capita"] = (
        df_ajustado["pea_total"] / populacao_sem_zero
    )
    df_ajustado["indice_poder_compra_proxy"] = (
        0.8 * normalizar_0_100(df_ajustado["pib_per_capita"]) +
        0.2 * normalizar_0_100(df_ajustado["pea_per_capita"])
    )
    return df_ajustado, fator_pea, fator_pop, fator_pib_pc


def calcular_proxy_estado(df_base):
    df_uf_proxy = (
        df_base.groupby(["uf", "sigla_uf", "regiao"], as_index=False)
        .agg(
            populacao_uf=("populacao", "sum"),
            pib_total_proxy_uf=("pib_total_proxy", "sum"),
            pea_total_uf=("pea_total", "sum"),
        )
    )
    df_uf_proxy["pib_per_capita_uf"] = (
        df_uf_proxy["pib_total_proxy_uf"] / df_uf_proxy["populacao_uf"]
    )
    df_uf_proxy["pea_per_capita_uf"] = (
        df_uf_proxy["pea_total_uf"] / df_uf_proxy["populacao_uf"]
    )
    df_uf_proxy["indice_poder_compra_proxy_uf"] = (
        0.8 * normalizar_0_100(df_uf_proxy["pib_per_capita_uf"]) +
        0.2 * normalizar_0_100(df_uf_proxy["pea_per_capita_uf"])
    )
    return df_uf_proxy.sort_values("indice_poder_compra_proxy_uf", ascending=False)


def gerar_excel_bytes(df_base, ano_referencia, indice_anual_pct):
    df_mun_export = (
        df_base[
            [
                "cod_municipio",
                "municipio",
                "uf",
                "sigla_uf",
                "regiao",
                "pea_total",
                "populacao",
                "pib_per_capita",
                "indice_poder_compra_proxy",
            ]
        ]
        .sort_values(["uf", "municipio"])
        .reset_index(drop=True)
        .rename(
            columns={
                "cod_municipio": "codigo_ibge",
                "sigla_uf": "uf_sigla",
                "pea_total": "pea_total_indexado",
                "populacao": "populacao_indexada",
                "pib_per_capita": "pib_per_capita_indexado",
                "indice_poder_compra_proxy": "indice_poder_compra_proxy_0_100",
            }
        )
    )
    df_mun_export["ano_referencia"] = ano_referencia
    df_mun_export["indice_anual_pct"] = indice_anual_pct

    df_uf_export = (
        calcular_proxy_estado(df_base)[
            [
                "uf",
                "sigla_uf",
                "regiao",
                "populacao_uf",
                "pib_per_capita_uf",
                "indice_poder_compra_proxy_uf",
            ]
        ]
        .rename(
            columns={
                "sigla_uf": "uf_sigla",
                "populacao_uf": "populacao_total",
                "pib_per_capita_uf": "pib_per_capita_ponderado_indexado",
                "indice_poder_compra_proxy_uf": "indice_poder_compra_proxy_uf_0_100",
            }
        )
    )
    df_uf_export["ano_referencia"] = ano_referencia
    df_uf_export["indice_anual_pct"] = indice_anual_pct

    # Normaliza casas decimais para facilitar uso em Excel/BI.
    for col in ["pea_total_indexado", "populacao_indexada", "pib_per_capita_indexado"]:
        df_mun_export[col] = pd.to_numeric(df_mun_export[col], errors="coerce").round(0)
    df_mun_export["indice_poder_compra_proxy_0_100"] = pd.to_numeric(
        df_mun_export["indice_poder_compra_proxy_0_100"], errors="coerce"
    ).round(2)

    for col in ["populacao_total", "pib_per_capita_ponderado_indexado"]:
        df_uf_export[col] = pd.to_numeric(df_uf_export[col], errors="coerce").round(0)
    df_uf_export["indice_poder_compra_proxy_uf_0_100"] = pd.to_numeric(
        df_uf_export["indice_poder_compra_proxy_uf_0_100"], errors="coerce"
    ).round(2)

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df_mun_export.to_excel(writer, sheet_name="Municipios", index=False)
        df_uf_export.to_excel(writer, sheet_name="Estados", index=False)

    output.seek(0)
    return output.getvalue()


@st.cache_data(show_spinner=False)
def carregar_dados():
    # PEA municipal (Censo 2010)
    url_pea = "https://apisidra.ibge.gov.br/values/t/616/n6/all/v/140/p/2010/c90/3287"
    r_pea = requests.get(url_pea, timeout=120)
    r_pea.raise_for_status()
    data_pea = r_pea.json()
    df_pea = pd.DataFrame(data_pea[1:])[["D1C", "D1N", "V"]].copy()
    df_pea.columns = ["cod_municipio", "municipio", "pea_total"]
    df_pea["pea_total"] = pd.to_numeric(df_pea["pea_total"], errors="coerce")

    # População residente municipal (Censo 2022)
    url_pop = "https://apisidra.ibge.gov.br/values/t/4709/n6/all/v/93/p/2022"
    r_pop = requests.get(url_pop, timeout=120)
    r_pop.raise_for_status()
    data_pop = r_pop.json()
    df_pop = pd.DataFrame(data_pop[1:])[["D1C", "V"]].copy()
    df_pop.columns = ["cod_municipio", "populacao"]
    df_pop["populacao"] = pd.to_numeric(df_pop["populacao"], errors="coerce")

    # PIB per capita municipal (mais recente consolidado disponível na SIDRA)
    url_pib = "https://apisidra.ibge.gov.br/values/t/5938/n6/all/v/37/p/2021"
    r_pib = requests.get(url_pib, timeout=120)
    r_pib.raise_for_status()
    data_pib = r_pib.json()
    df_pib = pd.DataFrame(data_pib[1:])[["D1C", "V"]].copy()
    df_pib.columns = ["cod_municipio", "pib_per_capita"]
    df_pib["pib_per_capita"] = pd.to_numeric(df_pib["pib_per_capita"], errors="coerce")

    df = df_pea.merge(df_pop, on="cod_municipio", how="left").merge(
        df_pib, on="cod_municipio", how="left"
    )
    df["cod_uf"] = df["cod_municipio"].str[:2]
    df["uf"] = df["cod_uf"].map(ESTADOS_BR)
    df["sigla_uf"] = df["cod_uf"].map(UF_SIGLA)
    df["regiao"] = df["cod_uf"].map(
        {uf: reg for reg, ufs in REGIOES.items() for uf in ufs}
    )
    df["nome_municipio"] = df["municipio"].str.replace(
        r"\s*\(.*\)$", "", regex=True
    )

    # Proxy gratuito de poder de compra (massa econômica local aproximada)
    df["pib_total_proxy"] = df["pib_per_capita"] * df["populacao"]
    df["pea_per_capita"] = df["pea_total"] / df["populacao"]

    # Peso maior no PIB per capita; PEA per capita complementa dinamismo econômico local.
    df["indice_poder_compra_proxy"] = (
        0.8 * normalizar_0_100(df["pib_per_capita"]) +
        0.2 * normalizar_0_100(df["pea_per_capita"])
    )

    return df.dropna(subset=["pea_total"]).reset_index(drop=True)


# ── Header ───────────────────────────────────────────────────────────────────

st.markdown(
    """
    <h1 style='text-align:center; margin-bottom:0'>
        PEA + Proxy de Poder de Compra Municipal
    </h1>
    <p style='text-align:center; color:#888; font-size:1.05rem; margin-top:0.2rem'>
        Dados por município · Fontes: IBGE / SIDRA (Tabelas 616, 4709 e 5938)
    </p>
    <hr style='margin-top:0.5rem; margin-bottom:1.5rem'>
    """,
    unsafe_allow_html=True,
)

with st.spinner("Carregando dados da API SIDRA/IBGE..."):
    df = carregar_dados()

# ── Indexador temporal ───────────────────────────────────────────────────────

st.markdown("### Indexador temporal dos dados")
idx_col1, idx_col2 = st.columns(2)
ano_referencia = idx_col1.slider("Ano de referência do painel", 2010, 2035, 2024, 1)
indice_anual_pct = idx_col2.number_input(
    "Índice anual de ajuste (%)",
    min_value=-50.0,
    max_value=100.0,
    value=0.0,
    step=0.5,
    help=(
        "Aplica crescimento/deflação anual composto para trazer os dados-base "
        "de anos diferentes para o ano de referência selecionado."
    ),
)

df_indexado, fator_pea, fator_pop, fator_pib_pc = aplicar_indexador(
    df, ano_referencia, indice_anual_pct
)
st.caption(
    f"Fatores aplicados para {ano_referencia}: "
    f"PEA {ANO_BASE_PEA}×{fator_pea:.3f}, "
    f"População {ANO_BASE_POP}×{fator_pop:.3f}, "
    f"PIB per capita {ANO_BASE_PIB_PC}×{fator_pib_pc:.3f}."
)

# ── Sidebar filters ─────────────────────────────────────────────────────────

st.sidebar.header("Filtros")

regioes_sel = st.sidebar.multiselect(
    "Região", sorted(REGIOES.keys()), default=[]
)

ufs_disponiveis = sorted(df_indexado["uf"].unique())
if regioes_sel:
    ufs_da_regiao = []
    for r in regioes_sel:
        ufs_da_regiao += [ESTADOS_BR[c] for c in REGIOES[r]]
    ufs_disponiveis = sorted(set(ufs_disponiveis) & set(ufs_da_regiao))

ufs_sel = st.sidebar.multiselect("Estado (UF)", ufs_disponiveis, default=[])

df_filtrado = df_indexado.copy()
if regioes_sel:
    df_filtrado = df_filtrado[df_filtrado["regiao"].isin(regioes_sel)]
if ufs_sel:
    df_filtrado = df_filtrado[df_filtrado["uf"].isin(ufs_sel)]

busca = st.sidebar.text_input("Buscar município", "")
if busca:
    df_filtrado = df_filtrado[
        df_filtrado["municipio"].str.contains(busca, case=False, na=False)
    ]

top_n = st.sidebar.slider("Top N municípios nos gráficos", 5, 50, 15)

# ── KPIs ─────────────────────────────────────────────────────────────────────

col1, col2, col3, col4 = st.columns(4)
col1.metric(f"Total PEA (aj. {ano_referencia})", f"{df_filtrado['pea_total'].sum():,.0f}".replace(",", "."))
col2.metric("Municípios", f"{len(df_filtrado):,}".replace(",", "."))
col3.metric(f"PIB per capita médio (R$, aj. {ano_referencia})", f"{df_filtrado['pib_per_capita'].mean():,.0f}".replace(",", "."))
col4.metric("Proxy médio (0-100)", f"{df_filtrado['indice_poder_compra_proxy'].mean():.1f}".replace(",", "."))

st.markdown("")

# ── Tabs ─────────────────────────────────────────────────────────────────────

tab_tabela, tab_ranking, tab_estado, tab_proxy, tab_mapa = st.tabs(
    ["Tabela de Dados", "Ranking", "Visão por Estado", "Poder de Compra (Proxy)", "Distribuição"]
)

# ── Tab: Tabela ──────────────────────────────────────────────────────────────

with tab_tabela:
    st.markdown("#### Dados dos municípios")

    df_exibir = (
        df_filtrado[
            [
                "cod_municipio",
                "municipio",
                "uf",
                "regiao",
                "pea_total",
                "populacao",
                "pib_per_capita",
                "indice_poder_compra_proxy",
            ]
        ]
        .sort_values("pea_total", ascending=False)
        .reset_index(drop=True)
    )
    df_exibir.index += 1
    df_exibir.columns = [
        "Código IBGE",
        "Município",
        "Estado",
        "Região",
        f"PEA Total (aj. {ano_referencia})",
        f"População (aj. {ano_referencia})",
        f"PIB per capita (R$, aj. {ano_referencia})",
        "Índice Poder de Compra Proxy (0-100)",
    ]

    # Tabela já normalizada para não exibir muitas casas decimais.
    st.dataframe(
        df_exibir.style.format(
            {
                "PEA Total": "{:,.0f}",
                "População (2022)": "{:,.0f}",
                "PIB per capita (R$)": "{:,.0f}",
                "Índice Poder de Compra Proxy (0-100)": "{:.1f}",
            }
        ),
        use_container_width=True,
        height=500,
    )

    df_csv = df_filtrado[
        [
            "cod_municipio",
            "municipio",
            "uf",
            "regiao",
            "pea_total",
            "populacao",
            "pib_per_capita",
            "indice_poder_compra_proxy",
        ]
    ].copy()
    df_csv["pea_total"] = pd.to_numeric(df_csv["pea_total"], errors="coerce").round(0)
    df_csv["populacao"] = pd.to_numeric(df_csv["populacao"], errors="coerce").round(0)
    df_csv["pib_per_capita"] = pd.to_numeric(df_csv["pib_per_capita"], errors="coerce").round(0)
    df_csv["indice_poder_compra_proxy"] = pd.to_numeric(
        df_csv["indice_poder_compra_proxy"], errors="coerce"
    ).round(2)
    csv = df_csv.to_csv(index=False)
    st.download_button(
        "Baixar CSV filtrado",
        csv,
        f"painel_municipios_ajustado_{ano_referencia}.csv",
        "text/csv",
    )

    excel_bytes = gerar_excel_bytes(df_filtrado, ano_referencia, indice_anual_pct)
    st.download_button(
        "Baixar Excel (municípios + estados)",
        excel_bytes,
        f"painel_poder_compra_proxy_{ano_referencia}.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

# ── Tab: Ranking ─────────────────────────────────────────────────────────────

with tab_ranking:
    st.markdown(f"#### Top {top_n} municípios — Maior PEA ajustada ({ano_referencia})")
    top = df_filtrado.nlargest(top_n, "pea_total")

    fig_top = px.bar(
        top.sort_values("pea_total"),
        x="pea_total",
        y="municipio",
        orientation="h",
        color="regiao",
        labels={"pea_total": f"PEA Total (aj. {ano_referencia})", "municipio": "", "regiao": "Região"},
        color_discrete_sequence=px.colors.qualitative.Set2,
    )
    fig_top.update_layout(
        height=max(400, top_n * 30),
        margin=dict(l=10, r=10, t=10, b=10),
        yaxis=dict(tickfont=dict(size=11)),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5),
    )
    st.plotly_chart(fig_top, use_container_width=True)

    st.markdown(f"#### Top {top_n} municípios — Menor PEA ajustada ({ano_referencia})")
    bottom = df_filtrado.nsmallest(top_n, "pea_total")
    fig_bot = px.bar(
        bottom.sort_values("pea_total", ascending=False),
        x="pea_total",
        y="municipio",
        orientation="h",
        color="regiao",
        labels={"pea_total": f"PEA Total (aj. {ano_referencia})", "municipio": "", "regiao": "Região"},
        color_discrete_sequence=px.colors.qualitative.Pastel,
    )
    fig_bot.update_layout(
        height=max(400, top_n * 30),
        margin=dict(l=10, r=10, t=10, b=10),
        yaxis=dict(tickfont=dict(size=11)),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5),
    )
    st.plotly_chart(fig_bot, use_container_width=True)

# ── Tab: Estado ──────────────────────────────────────────────────────────────

with tab_estado:
    st.markdown(f"#### PEA agregada por Estado (ajustada para {ano_referencia})")

    df_uf = (
        df_filtrado.groupby(["uf", "sigla_uf", "regiao"], as_index=False)["pea_total"]
        .sum()
        .sort_values("pea_total", ascending=False)
    )

    fig_uf = px.bar(
        df_uf.sort_values("pea_total"),
        x="pea_total",
        y="uf",
        orientation="h",
        color="regiao",
        labels={"pea_total": f"PEA Total (aj. {ano_referencia})", "uf": "", "regiao": "Região"},
        color_discrete_sequence=px.colors.qualitative.Bold,
    )
    fig_uf.update_layout(
        height=max(500, len(df_uf) * 22),
        margin=dict(l=10, r=10, t=10, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5),
    )
    st.plotly_chart(fig_uf, use_container_width=True)

    st.markdown(f"#### PEA agregada por Região (ajustada para {ano_referencia})")
    df_reg = (
        df_filtrado.groupby("regiao", as_index=False)["pea_total"]
        .sum()
        .sort_values("pea_total", ascending=False)
    )
    fig_reg = px.pie(
        df_reg,
        values="pea_total",
        names="regiao",
        color_discrete_sequence=px.colors.qualitative.Bold,
        hole=0.4,
    )
    fig_reg.update_traces(textinfo="label+percent", textfont_size=13)
    fig_reg.update_layout(
        height=420,
        margin=dict(l=10, r=10, t=10, b=10),
        showlegend=False,
    )
    st.plotly_chart(fig_reg, use_container_width=True)

# ── Tab: Proxy Poder de Compra ───────────────────────────────────────────────

with tab_proxy:
    st.markdown("#### Poder de compra (proxy gratuito) por município e estado")
    st.caption(
        "Metodologia: índice de 0 a 100 calculado com 80% PIB per capita (SIDRA 5938, 2021) "
        "e 20% PEA per capita (PEA 2010 / população 2022), ajustados pelo indexador temporal."
    )

    top_proxy = df_filtrado.nlargest(top_n, "indice_poder_compra_proxy")
    fig_proxy_mun = px.bar(
        top_proxy.sort_values("indice_poder_compra_proxy"),
        x="indice_poder_compra_proxy",
        y="municipio",
        orientation="h",
        color="regiao",
        labels={
            "indice_poder_compra_proxy": "Índice Proxy (0-100)",
            "municipio": "",
            "regiao": "Região",
        },
        color_discrete_sequence=px.colors.qualitative.Set2,
    )
    fig_proxy_mun.update_layout(
        height=max(400, top_n * 30),
        margin=dict(l=10, r=10, t=10, b=10),
        yaxis=dict(tickfont=dict(size=11)),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5),
    )
    st.plotly_chart(fig_proxy_mun, use_container_width=True)

    df_uf_proxy = calcular_proxy_estado(df_filtrado)

    fig_proxy_uf = px.bar(
        df_uf_proxy.sort_values("indice_poder_compra_proxy_uf"),
        x="indice_poder_compra_proxy_uf",
        y="uf",
        orientation="h",
        color="regiao",
        labels={
            "indice_poder_compra_proxy_uf": "Índice Proxy Estadual (0-100)",
            "uf": "",
            "regiao": "Região",
        },
        color_discrete_sequence=px.colors.qualitative.Bold,
    )
    fig_proxy_uf.update_layout(
        height=max(500, len(df_uf_proxy) * 22),
        margin=dict(l=10, r=10, t=10, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5),
    )
    st.plotly_chart(fig_proxy_uf, use_container_width=True)

    st.dataframe(
        df_uf_proxy[
            [
                "uf",
                "sigla_uf",
                "regiao",
                "populacao_uf",
                "pib_per_capita_uf",
                "indice_poder_compra_proxy_uf",
            ]
        ].style.format(
            {
                "populacao_uf": "{:,.0f}",
                "pib_per_capita_uf": "{:,.0f}",
                "indice_poder_compra_proxy_uf": "{:.1f}",
            }
        ),
        use_container_width=True,
        height=420,
    )

# ── Tab: Distribuição ────────────────────────────────────────────────────────

with tab_mapa:
    st.markdown(f"#### Distribuição da PEA municipal (ajustada para {ano_referencia})")

    fig_hist = px.histogram(
        df_filtrado,
        x="pea_total",
        nbins=80,
        color="regiao",
        labels={"pea_total": f"PEA Total (aj. {ano_referencia})", "regiao": "Região"},
        color_discrete_sequence=px.colors.qualitative.Set2,
    )
    fig_hist.update_layout(
        height=400,
        margin=dict(l=10, r=10, t=10, b=10),
        bargap=0.05,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5),
    )
    st.plotly_chart(fig_hist, use_container_width=True)

    st.markdown("#### Box-plot por Região")
    fig_box = px.box(
        df_filtrado,
        x="regiao",
        y="pea_total",
        color="regiao",
        labels={"pea_total": f"PEA Total (aj. {ano_referencia})", "regiao": "Região"},
        color_discrete_sequence=px.colors.qualitative.Bold,
        points=False,
    )
    fig_box.update_layout(
        height=450,
        margin=dict(l=10, r=10, t=10, b=10),
        showlegend=False,
    )
    st.plotly_chart(fig_box, use_container_width=True)

# ── Footer ───────────────────────────────────────────────────────────────────

st.markdown(
    """
    <hr>
    <p style='text-align:center; color:#aaa; font-size:0.85rem'>
        Dados: IBGE · API SIDRA · Tabela 616 (PEA, 2010), Tabela 4709 (População, 2022),
        Tabela 5938 (PIB per capita municipal, 2021). Resultados ajustados por indexador temporal.
    </p>
    """,
    unsafe_allow_html=True,
)
