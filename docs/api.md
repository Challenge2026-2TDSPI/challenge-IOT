# API

Base padrão: `http://127.0.0.1:8000`. Requisições POST usam `Content-Type: application/json`, com limite de 128 KB.

| Método | Rota | Função |
|---|---|---|
| GET | `/api/health` | Verificar o servidor |
| GET / POST | `/api/pets` | Listar ou cadastrar/atualizar prontuário |
| GET / POST | `/api/pets/{id}/ambiente` | Consultar ou registrar leituras ambientais |
| GET / POST | `/api/pets/{id}/comportamento` | Consultar ou registrar observações comportamentais |
| GET | `/api/pets/{id}/contexto` | Consultar contexto consolidado |
| GET / POST | `/api/pets/{id}/recomendacoes` | Consultar histórico ou gerar recomendação |

## Prontuário

```json
{
  "pet_id": "PET-001",
  "nome": "Luna",
  "especie": "canina",
  "idade_anos": 6,
  "condicoes": ["sobrepeso em acompanhamento"],
  "medicamentos": [],
  "vacinas": [{"tipo": "polivalente", "proxima_dose": "2027-06-15"}],
  "ultima_consulta": {"data": "2026-09-01"}
}
```

POST substitui o prontuário inteiro, preservando leituras e recomendações. `condicoes` e `medicamentos` são listas de textos. Vacinas aceitam `ultima_aplicacao` opcional. A última consulta e a aplicação não podem estar no futuro. IDs aceitam letras, números, hífen e sublinhado.

## Ambiente

```json
{
  "temperatura_c": 25,
  "umidade_percentual": 60,
  "luminosidade": 1800,
  "timestamp": "2026-10-29T10:00:00-03:00",
  "origem": "esp32_mqtt"
}
```

Faixas aceitas: temperatura de -40 a 80 °C, umidade de 0 a 100% e luminosidade inteira de 0 a 4095 (ADC, não lux). São limites do contrato, não parâmetros de saúde. O timestamp deve informar o fuso; tolera até cinco minutos de desvio futuro.

## Comportamento

```json
{
  "classe": "baixa_atividade",
  "timestamp": "2026-10-29T10:00:00-03:00",
  "origem": "webcam_opencv_sklearn",
  "metricas": {"movimentos": 2, "tempo_parado_seg": 45}
}
```

Classes: `normal`, `baixa_atividade`, `agitacao`. Métricas opcionais: `movimentos`, `tempo_parado_seg`, `tempo_agua_seg`, `tempo_racao_seg`, `tempo_cama_seg`, `visitas_agua`, `visitas_racao`, `visitas_cama`. Valores devem ser finitos e não negativos. `dias_persistentes` é calculado pelo servidor, não pelo dispositivo.

## Recomendações e erros

Envie `{}` em POST para gerar a recomendação. A resposta contém prioridade, regras acionadas, evidências, ação, orientações por regra, mensagem, origem (`groq` ou `motor_regras`), motivo de fallback, avisos e contexto utilizado. O histórico inclui o horário de geração.

Listagens retornam até 100 leituras ou 50 recomendações, das mais recentes para as antigas. Outros registros permanecem no banco.

Cadastro retorna 200; coleta e geração retornam 201. Erros usam `{ "erro": "descrição" }`: 400 para entrada inválida, 404 para pet/rota inexistente, 413 para corpo excessivo e 415 para tipo de conteúdo incompatível. A API não usa autenticação.

`orientacoes` relaciona cada regra à sua categoria, evidência, prioridade e ação. A prioridade global é a maior das regras; ela não define uma ação clínica genérica.
