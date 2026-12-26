# Radar dos Hunters 🌳

Monitoramento 24h do status das transmissões públicas de **@renatogarcia** na Kick.

## Primeira versão

- Consulta a API pública oficial da Kick a cada 60 segundos (ajustável).
- Detecta quando uma live começa ou termina.
- Registra eventos em banco SQLite.
- Exibe painel de status e histórico.
- Não baixa, grava ou retransmite lives e não gera cortes. O Cut.Pro continua separado.

## Configuração

Requisitos: Python 3.11 ou superior.

1. Copie `.env.example` para `.env`.
2. Configure `KICK_CLIENT_ID` e `KICK_CLIENT_SECRET` como variáveis de ambiente no computador/servidor. **Nunca coloque credenciais reais no GitHub.**
3. Instale: `pip install -r requirements.txt`.
4. Inicie: `uvicorn app:app --host 0.0.0.0 --port 8000`.

Abra `/` para o painel, `/health` para saúde do serviço e `/events` para o histórico.

## Hospedagem 24h

O repositório guarda o código, mas não mantém o monitor ligado. Para funcionar 24h, será necessário implantar em um servidor/host que mantenha o processo ativo e configurar as variáveis de ambiente.

## API

Usa OAuth Client Credentials da Kick e endpoints públicos de canais e transmissões. A aplicação consulta somente informações públicas do canal configurado.
