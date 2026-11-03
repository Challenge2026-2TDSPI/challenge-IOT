"""Painel integrado; todos os dados passam pela API e pelo SQLite."""

from pathlib import Path
import sys
import json
from datetime import date, timedelta

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from integracao.api_client import APIClient
from integracao.demo import CENARIOS, carregar_cenario
import streamlit as st
import pandas as pd

st.set_page_config(
    page_title="Clyvo Monitor | Saúde conectada", page_icon="🐾", layout="wide"
)
st.title("🐾 Clyvo Monitor")
st.caption("Ambiente, comportamento e cuidados preventivos em um só lugar.")
api = APIClient()

with st.sidebar:
    st.header("Demonstração")
    cenario = st.selectbox("Cenário simulado", list(CENARIOS), format_func=CENARIOS.get)
    if st.button("Carregar cenário", width="stretch"):
        try:
            st.session_state["pet_selecionado"] = carregar_cenario(cenario, api)
            st.session_state.pop("ultima_recomendacao", None)
            st.success("Dados simulados registrados.")
        except RuntimeError as exc:
            st.error(str(exc))
    st.caption(
        "Os cenários usam pets identificados como DEMO. As leituras não vêm de dispositivos reais."
    )
    st.button("Atualizar dados", width="stretch")

try:
    pets = api.chamar("GET", "/api/pets")
except RuntimeError as exc:
    st.error(str(exc))
    st.code("python -m api.server")
    st.stop()

with st.expander("Cadastrar ou atualizar prontuário", expanded=not bool(pets)):
    st.caption(
        "Use dados fictícios nesta demonstração local. Reenviar um ID atualiza seu prontuário."
    )
    with st.form("cadastro"):
        pet_id = st.text_input("Identificador", "PET-001")
        nome = st.text_input("Nome do pet", "Luna")
        especie = st.selectbox("Espécie", ["canina", "felina", "outra"])
        idade = st.number_input("Idade em anos", 0.0, 100.0, 6.0)
        condicoes = st.text_input(
            "Condições registradas (separadas por ponto e vírgula)"
        )
        consulta = st.date_input(
            "Última consulta", date.today() - timedelta(days=40), max_value=date.today()
        )
        vacina = st.text_input("Vacina acompanhada", "polivalente")
        dose = st.date_input("Próxima dose prevista", date.today() + timedelta(days=90))
        if st.form_submit_button("Salvar prontuário"):
            try:
                api.chamar(
                    "POST",
                    "/api/pets",
                    {
                        "pet_id": pet_id,
                        "nome": nome,
                        "especie": especie,
                        "idade_anos": idade,
                        "condicoes": [
                            x.strip() for x in condicoes.split(";") if x.strip()
                        ],
                        "medicamentos": [],
                        "ultima_consulta": {"data": consulta.isoformat()},
                        "vacinas": [{"tipo": vacina, "proxima_dose": dose.isoformat()}]
                        if vacina.strip()
                        else [],
                    },
                )
                st.session_state["pet_selecionado"] = pet_id
                st.rerun()
            except RuntimeError as exc:
                st.error(str(exc))

if not pets:
    st.info("Cadastre um pet ou carregue um cenário na barra lateral para começar.")
    st.stop()

ids = [p["pet_id"] for p in pets]
selected = st.session_state.get("pet_selecionado")
selected = selected if selected in ids else ids[0]
pet_id = st.selectbox(
    "Pet acompanhado",
    ids,
    index=ids.index(selected),
    format_func=lambda x: next(f"{p['nome']} · {x}" for p in pets if p["pet_id"] == x),
)
st.session_state["pet_selecionado"] = pet_id


@st.fragment(run_every=5)
def painel_pet(pet_id):
    prefix = f"/api/pets/{pet_id}"
    try:
        context = api.chamar("GET", prefix + "/contexto")
        ambiente = api.chamar("GET", prefix + "/ambiente")
        comportamento = api.chamar("GET", prefix + "/comportamento")
        historico = api.chamar("GET", prefix + "/recomendacoes")
    except RuntimeError as exc:
        st.error(str(exc))
        st.stop()

    if pet_id.startswith("DEMO-"):
        st.info("Cenário de demonstração com dados simulados.")
    for aviso in context["avisos_dados"]:
        st.warning(aviso)

    a = context["ambiente"]
    b = context["comportamento"]
    cols = st.columns(4)
    cols[0].metric(
        "Temperatura ambiente", f"{a['temperatura_c']:.1f} °C" if a else "Sem dados"
    )
    cols[1].metric("Umidade", f"{a['umidade_percentual']:.0f}%" if a else "Sem dados")
    cols[2].metric("Luminosidade (ADC)", a.get("luminosidade", "Sem dados"))
    cols[3].metric("Comportamento", b.get("classe", "Sem dados").replace("_", " "))
    if b:
        st.caption(
            f"Sequência observada: {b['dias_persistentes']} dia(s) UTC · Origem: {b['origem']} · Coleta: {b['timestamp']}"
        )
    if a:
        st.caption(f"Ambiente · Origem: {a['origem']} · Coleta: {a['timestamp']}")

    resumo, registros, ficha = st.tabs(
        ["Orientações", "Histórico de leituras", "Prontuário"]
    )
    with resumo:
        st.subheader("Cuidados recomendados")
        st.write(
            "Gere uma orientação a partir do prontuário e das últimas leituras válidas."
        )
        if st.button("Gerar recomendação", type="primary"):
            try:
                with st.spinner("Analisando os dados do pet…"):
                    result = api.chamar("POST", prefix + "/recomendacoes", {})
                st.session_state["ultima_recomendacao"] = result
                historico = api.chamar("GET", prefix + "/recomendacoes")
            except RuntimeError as exc:
                st.error(str(exc))
        result = st.session_state.get("ultima_recomendacao")
        if not result or result.get("pet_id") != pet_id:
            result = historico[0] if historico else None
        if result:
            st.subheader(f"Prioridade: {result['prioridade'].upper()}")
            st.write(result["mensagem"])
            st.caption(
                "Texto gerado pela Groq"
                if result["fonte_mensagem"] == "groq"
                else "Mensagem do motor de regras · IA generativa não utilizada nesta recomendação"
            )
            if result.get("motivo_fallback"):
                st.caption(f"Modo alternativo: {result['motivo_fallback']}")
            with st.expander("Entenda os motivos"):
                if result.get("orientacoes"):
                    for item in result["orientacoes"]:
                        st.write("• " + item["evidencia"])
                        st.write("Ação: " + item["acao_sugerida"])
                else:
                    for evidencia in result["evidencias"]:
                        st.write("• " + evidencia)
                    st.write("Ação sugerida: " + result["acao_sugerida"])
                for aviso in result["avisos_dados"]:
                    st.warning(aviso)
            st.download_button(
                "Baixar recomendação JSON",
                json.dumps(result, ensure_ascii=False, indent=2),
                file_name=f"recomendacao_{pet_id}.json",
                mime="application/json",
            )
        if historico:
            st.subheader("Recomendações anteriores")
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Data": r["gerada_em"],
                            "Prioridade": r["prioridade"],
                            "Origem da mensagem": r["fonte_mensagem"],
                            "ID": r["id"],
                        }
                        for r in historico
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
    with registros:
        if ambiente:
            frame = pd.DataFrame(ambiente).sort_values("timestamp")
            st.line_chart(frame.set_index("timestamp")[["temperatura_c"]])
            st.dataframe(frame, hide_index=True, width="stretch")
        else:
            st.info("Aguardando leituras ambientais.")
        st.subheader("Observações comportamentais")
        if comportamento:
            st.dataframe(pd.DataFrame(comportamento), hide_index=True, width="stretch")
        else:
            st.info("Aguardando observações da webcam.")
    with ficha:
        st.json(
            {
                k: v
                for k, v in context.items()
                if k not in ("ambiente", "comportamento", "avisos_dados")
            }
        )
    st.caption(
        "Protótipo acadêmico. As orientações auxiliam o acompanhamento e não substituem avaliação veterinária."
    )


painel_pet(pet_id)
