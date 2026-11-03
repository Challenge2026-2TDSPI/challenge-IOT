# Arquitetura

```mermaid
flowchart TD
    ESP["ESP32 + sensores"] --> MQTT["Broker e ponte MQTT"]
    CAM["Webcam + OpenCV + classificador"] --> API["API Python"]
    MQTT --> API
    PAINEL["Painel Streamlit"] <--> API
    API <--> DB["SQLite"]
    API --> REGRAS["Motor de regras"]
    REGRAS --> GROQ["Groq: redação da orientação"]
    GROQ --> API
    REGRAS -->|"Mensagem padrão"| API
```

## Fluxo de recomendação

1. O prontuário é cadastrado no painel ou na API.
2. MQTT e câmera enviam observações com pet, origem e instante de coleta.
3. A API valida e persiste os registros no SQLite.
4. Ao gerar uma recomendação, o serviço consolida prontuário e últimas leituras válidas.
5. O motor avalia comportamento, vacinação, última consulta e condições ambientais, retornando prioridade, evidências e ações específicas por regra.
6. A Groq recebe apenas prioridade, evidências e ação para redigir a mensagem. O prontuário completo e as imagens não são transmitidos.
7. O resultado e o contexto analisado são salvos e apresentados no painel.

## Persistência e validade

- O banco mantém prontuários, leituras e recomendações. Atualizar um prontuário preserva o histórico.
- Eventos com o mesmo pet, tipo e timestamp não são duplicados. Leituras fora de ordem são ordenadas pelo instante de coleta em UTC.
- Ambiente com mais de 15 minutos e comportamento com mais de 24 horas são sinalizados e excluídos da análise atual.
- Dias persistentes são calculados pela última classe de cada dia UTC consecutivo. Um dia sem registro ou com outra classe interrompe a sequência. Essa contagem não comprova cobertura contínua do comportamento.
- Banco, CSVs da câmera, modelo treinado e avaliação são gerados em `data/`. O dataset de treino é mantido em `ia/dados/treino.csv`.

## Falhas e limites operacionais

Sem chave, timeout ou resposta inválida da Groq, o serviço retorna a mensagem do motor com origem e motivo identificados. Prioridade e ação permanecem definidas pelas regras. Os filtros do texto generativo não garantem fidelidade clínica ou semântica.

Falhas de envio dos dispositivos são registradas no terminal; não há fila persistente de reenvio. A câmera mantém o CSV local. O broker público de exemplo deve transportar apenas dados fictícios de demonstração.

O servidor HTTP é local e usa a biblioteca padrão do Python. O acesso à Groq usa seu SDK oficial. Ela não possui autenticação e não integra o banco de outros projetos. Ausência de alertas não comprova saúde do animal.

## Ações por situação

A prioridade indica atenção ao ponto identificado, não necessidade automática de atendimento clínico. Cada regra fornece sua própria ação, e alertas simultâneos mantêm as orientações separadas:

- Calor ambiental: conferir sensor/leitura, reduzir a exposição ao calor, melhorar ventilação, manter água disponível e observar o pet. O sensor não mede temperatura corporal.
- Alteração comportamental persistente com condição registrada: contato com a clínica para avaliar o comportamento e o histórico.
- Vacina atrasada: agendamento para regularizar a vacinação.
- Consulta preventiva: agendamento de rotina.

Os limiares ambientais continuam sendo parâmetros acadêmicos do protótipo. Eles não diagnosticam febre ou doença. As medidas ambientais gerais seguem as recomendações de [AVMA](https://avma.org/resources/pet-owners/petcare/warm-weather-pet-safety) e [BVA](https://www.bva.co.uk/pet-owners-and-breeders/caring-for-animals-in-hot-weather/); não representam validação clínica dos limiares do software.

O cliente Groq recebe as orientações estruturadas. Em alertas exclusivamente ambientais, um texto gerado que mencione clínica ou veterinário é descartado em favor da mensagem determinística. O filtro é conservador e não garante a correção de toda afirmação generativa.

## Inicialização local

`iniciar.py` coordena API, ponte MQTT e painel como subprocessos e aguarda a disponibilidade HTTP antes de abrir o navegador. A webcam é opcional. O processo principal reúne os logs e encerra seus próprios filhos ao receber Ctrl+C. Falhas de API ou painel encerram o conjunto; a indisponibilidade do broker não bloqueia o painel, e a ponte tenta reconectar.

O painel consulta as leituras a cada cinco segundos usando um fragmento Streamlit. A recomendação é gerada apenas por ação do usuário.

## Cliente da Groq

A integração usa o SDK oficial `groq` e identifica o aplicativo pelo cabeçalho `User-Agent: ClyvoMonitor/1.0`. O endpoint permanece no domínio oficial da Groq. O cliente limita o tempo de espera, não repete chamadas automaticamente e fecha as conexões após cada uso.

Os motivos de fallback distinguem ausência de chave, HTTP 401/403/429, bloqueio HTTP 1010, timeout, conexão e resposta inválida. O corpo bruto de erros e a chave não são enviados ao painel. `groq_bloqueio_http_1010` indica que o bloqueio de acesso persistiu: nesse caso é necessário consultar o suporte da Groq, sem tentar contornar a proteção.
