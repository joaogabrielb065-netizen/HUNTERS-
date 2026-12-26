# Radar dos Hunters 🌳

Monitoramento do status das transmissões públicas de **@renatogarcia** na Kick.

## Como funciona

- **Offline:** consulta leve a cada 5 minutos (padrão).
- **Ao vivo:** consulta a cada 30 segundos (padrão).
- Detecta início e fim da live e registra eventos em SQLite.
- Exibe painel de status e histórico.
- Não baixa, grava ou retransmite lives e não gera cortes. O Cut.Pro continua separado.

Os intervalos podem ser alterados pelas variáveis `OFFLINE_POLL_SECONDS` e `LIVE_POLL_SECONDS`.

## Configuração

Requisitos: Python 3.11 ou superior.

1. Copie `.env.example` para `.env`.
2. Configure `KICK_CLIENT_ID` e `KICK_CLIENT_SECRET` como variáveis de ambiente no computador/servidor. **Nunca coloque credenciais reais no GitHub.**
3. Instale: `pip install -r requirements.txt`.
4. Inicie: `uvicorn app:app --host 0.0.0.0 --port 8000`.

Abra `/` para o painel, `/health` para saúde do serviço e `/events` para o histórico.

## Hospedagem

O repositório guarda o código, mas não mantém o monitor ligado. Para funcionar continuamente, será necessário implantar em um servidor/host que mantenha o processo ativo e configurar as variáveis de ambiente. Serviços gratuitos podem ter limites ou suspender processos; não há monitoramento ativo até concluir e testar a implantação.

## API

Usa OAuth Client Credentials da Kick e endpoints públicos de canais e transmissões. A aplicação consulta somente informações públicas do canal configurado.
