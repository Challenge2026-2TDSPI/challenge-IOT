# Clyvo Monitor

Sistema de acompanhamento ambiental e comportamental de pets, com recomendações baseadas em prontuário, motor de regras e inteligência artificial generativa.

O projeto reúne leituras de sensores, observações de comportamento e histórico de cuidados para identificar pontos de atenção. Cada recomendação apresenta a prioridade, os motivos e as ações sugeridas ao tutor.

## Funcionalidades

- Coleta de temperatura, umidade e luminosidade com ESP32, DHT22 e LDR, via MQTT.
- Análise de movimento e classificação comportamental com OpenCV e scikit-learn.
- Cadastro de prontuário com vacinas, última consulta e condições registradas.
- Regras para comportamento persistente, vacinação, consulta preventiva e ambiente.
- Redação de orientações pela Groq, usando seu SDK oficial Python.
- Histórico de leituras e recomendações em SQLite.
- Painel Streamlit com atualização das leituras a cada cinco segundos.
- Cenários simulados para execução sem sensores ou câmera.
- Inicialização dos serviços com um único arquivo Python.

## Como funciona

A API recebe e valida os dados dos dispositivos e do prontuário. Ao solicitar uma recomendação, o serviço consulta o contexto do pet, executa as regras e encaminha o resultado à Groq para redigir a mensagem.

**O motor de regras define a prioridade e a ação; a Groq ajuda a explicar o resultado.** Cada situação tem uma orientação própria: calor ambiental leva a ajustes no ambiente, enquanto uma vacina atrasada leva à regularização da vacinação. A prioridade geral não gera uma ação clínica automática.

Se a geração externa falhar, o sistema usa a mensagem do motor de regras e identifica essa origem no painel. Os dados utilizados na análise são salvos junto à recomendação.

## Tecnologias

| Tecnologia | Aplicação |
|---|---|
| Python | API, integrações, análise e inicialização |
| Streamlit | Interface de acompanhamento |
| SQLite | Persistência local |
| Groq SDK | Acesso ao modelo de linguagem |
| OpenCV e scikit-learn | Métricas visuais e classificação de comportamento |
| Paho MQTT | Comunicação com o broker |
| ESP32, DHT22 e LDR | Coleta ambiental real ou simulada no Wokwi |

## Instalação

Requisitos: **Python 3.11 ou 3.12**, acesso à internet para instalar as dependências e uma chave Groq para usar a geração de texto externa.

Entre na raiz do repositório, onde estão `requirements.txt` e `iniciar.py`. Use o executável do Python 3.11 ou 3.12 para criar o ambiente:

```bash
python -m venv .venv
```

Instale as dependências no Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

No Linux/macOS:

```bash
.venv/bin/python -m pip install -r requirements.txt
```

## Configuração

Crie um arquivo `.env` na raiz a partir de `.env.example`. Preencha a chave e configure o modelo:

```dotenv
GROQ_API_KEY=sua_chave_aqui
GROQ_MODEL=openai/gpt-oss-20b
GROQ_TIMEOUT=15

CLYVO_API_URL=http://127.0.0.1:8000
CLYVO_PET_ID=PET-001
CLYVO_ENVIAR_API=1

MQTT_BROKER=broker.hivemq.com
MQTT_PORT=1883
MQTT_TOPIC=clyvo/pet/ambiente
```

`openai/gpt-oss-20b` é o modelo utilizado nesta configuração. O acesso depende da disponibilidade e das permissões da conta Groq. Configure `GROQ_MODEL` explicitamente ao copiar o exemplo.

Sem chave, o sistema continua funcionando com as mensagens do motor de regras. Reinicie o inicializador após alterar o `.env`.

`CLYVO_PET_ID` identifica o pet associado aos dados dos dispositivos. `CLYVO_ENVIAR_API=0` mantém a captura da câmera apenas no CSV local. O caminho do banco pode ser alterado pela variável opcional `CLYVO_DB_PATH`.

## Execução

Na raiz do projeto, execute:

```bash
python iniciar.py
```

O inicializador usa o Python da `.venv` quando disponível, inicia API, ponte MQTT e painel e abre o navegador. Não é necessário ativar a `.venv` ou manter vários terminais. **Ctrl+C encerra os serviços iniciados por ele.**

- Painel: http://127.0.0.1:8501
- Verificação da API: http://127.0.0.1:8000/api/health

| Opção | Efeito |
|---|---|
| `--camera` | Inclui a webcam e treina o modelo se ele ainda não existir |
| `--sem-mqtt` | Executa somente API e painel para usar as demos |
| `--sem-navegador` | Inicia os serviços sem abrir o navegador |
| `--porta-api 8001` | Altera a porta da API |
| `--porta-painel 8502` | Altera a porta do painel |

Exemplos:

```bash
python iniciar.py --camera
python iniciar.py --sem-mqtt
```

O inicializador define `CLYVO_API_URL` nos processos filhos conforme a porta local escolhida. A geração de recomendações ocorre pelo botão do painel; a atualização das leituras não faz chamadas automáticas à Groq.

## Sensores, câmera e simulação

**ESP32/Wokwi:** configure Wi-Fi, broker e tópico em `iot/esp32/sketch.ino`. O circuito utiliza DHT22 no GPIO 15 e LDR no GPIO 34. Inicie o dispositivo ou a simulação no Wokwi; a ponte MQTT já é iniciada pelo `iniciar.py`.

Cadastre no painel o pet correspondente a `CLYVO_PET_ID`. O firmware publica temperatura, umidade e luminosidade. Se não houver timestamp no payload, a ponte registra o instante de recebimento. Para vários pets, use identificação no payload ou tópicos separados.

**Webcam:** execute com `--camera`. O módulo registra as métricas e envia as observações à API a cada cinco segundos. Ajuste câmera, regiões e intervalo em `ia/visao/config.py`. Pressione **q** para encerrar apenas a captura. Para retreinar um modelo existente:

```bash
python -m ia.visao.ia_model
```

Use o Python da `.venv` ou ative o ambiente antes desse comando de treinamento.

**Demos:** a barra lateral permite carregar cenários de rotina, baixa atividade persistente, vacina atrasada e calor. Eles utilizam pets com prefixo `DEMO-`, datas relativas à execução e dados identificados como simulados.

## Estrutura do projeto

| Caminho | Responsabilidade |
|---|---|
| `api/` | Servidor HTTP, validação, banco e serviço de recomendações |
| `dashboard/` | Interface Streamlit |
| `ia/motor_regras.py` | Avaliação das situações, prioridades, evidências e ações |
| `ia/groq_client.py` | Chamada ao SDK Groq, validação da resposta e fallback |
| `ia/visao/` | Captura, movimento, métricas, treinamento e classificação |
| `ia/dados/` | Dataset de treinamento |
| `integracao/` | Cliente HTTP, adaptadores MQTT/câmera e cenários simulados |
| `iot/esp32/` | Firmware, circuito e bibliotecas do dispositivo |
| `docs/` | Documentação da API e da arquitetura |
| `tests/` | Testes automatizados |
| `iniciar.py` | Inicialização conjunta e encerramento dos serviços |
| `config.py` | Carregamento do ambiente e caminhos compartilhados |
| `data/` | Banco, CSVs, modelo e avaliação gerados em execução |

Documentação complementar: [API](docs/api.md), [arquitetura](docs/arquitetura.md) e [ESP32](iot/esp32/README.md).

## Testes

No Windows:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

No Linux/macOS:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Os testes verificam regras, validação, persistência, HTTP, adaptadores, painel e inicialização. O cliente oficial da Groq é testado com respostas HTTP simuladas, incluindo sucesso, bloqueio 1010, erros de acesso, timeout e respostas inválidas. A suíte não exige chave, câmera, ESP32 ou broker externo.

## Limitações

Protótipo acadêmico local, sem autenticação. O dataset comportamental contém 35 amostras e não demonstra validade clínica. A câmera detecta movimento e permanência estimada em regiões; não identifica o animal nem comprova consumo de água ou ração.

Leituras ambientais com mais de 15 minutos e comportamentais com mais de 24 horas são excluídas da análise atual. A persistência usa a última classe de cada dia UTC consecutivo, sem comprovar observação contínua.

Os limiares são parâmetros do protótipo. A temperatura medida é ambiental, não corporal. As orientações e os textos gerados podem conter limitações e não substituem avaliação veterinária.

`.env`, `.venv` e `data` são arquivos locais e ficam fora do Git. Use dados fictícios na demonstração.

## Integrantes

| Integrante | RM |
|---|---|
| Pedro Henrique dos Santos Costa | 562156 |
| Eduardo Augusto de Oliveira Souza | 565269 |
| Fellipe Costa de Oliveira | 564673 |
| Felype Ferreira Maschio | 563009 |
| Gustavo Vieira de Matos | 563304 |
