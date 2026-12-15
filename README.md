# Collector — coletores web reutilizáveis

Versão 0.3.0. Motor Python configurado por YAML, independente de IA. Cada monitor tem fontes, campos e workflow próprio. O primeiro é Eagle VE144 4/4.

## Uso

- Instale Python 3.12 e execute `pip install -r requirements.txt`.
- Execute `python -m collector.engine violino`.
- No GitHub, abra Actions > Monitor - Eagle VE144 > Run workflow.
- A coleta agendada roda às 13:15 UTC (10:15 em Brasília), sujeita a atrasos do GitHub. Também roda quando a configuração ou motor muda. Desative a Action quando não precisar mais dela.
- O GitHub Actions precisa de permissão de escrita no conteúdo do repositório. O workflow registra falhas antes de sinalizar erro quando não há observações úteis (para produtos, nenhum preço extraído).

## Dados

Em `data/<monitor>/`:
- `latest.json`: última execução, inclusive erros e campos desconhecidos.
- `history.jsonl`: uma linha por execução, com observações, fontes, evidências, data e erros.
- `history.csv`: série tabular de candidatos, incluindo execuções sem dados.
- `summary.md`: resumo humano.

Preço em JSON-LD significa preço publicado pelo site, não checkout. Não se infere frete, desconto Pix, cupom, entrega ou estoque. Nenhum anúncio é automaticamente aprovado como ajustado por luthier: a evidência textual precisa de revisão, inclusive identidade e reputação do vendedor, tamanho, condição, ajuste individual e acessórios. Menção não equivale a inclusão. Preços relatados pelo usuário são referências separadas. Não há compra ou autenticação em marketplaces.

## Novos monitores

Copie `monitors/example.yaml` para um novo ID. Tipos: html (seletores CSS), json (path de chaves/índices), product (JSON-LD/meta e evidências), listing (descoberta de links de produtos), rss (RSS 2.0). Para produtos, configure product.title_regex, currency, description_selectors e padrões de evidência. Defina allowed_domains explicitamente. Crie um workflow próprio chamando collect.yml com o ID do monitor. Não copie o motor.

## Busca ampla opcional

URLs e listagens configuradas são consultadas sem chave externa, respeitando robots.txt, HTTPS e domínio permitido. Para descobrir novos resultados na web, adicione o secret BRAVE_SEARCH_API_KEY em Settings > Secrets and variables > Actions. A API Brave tem termos e condições de preço próprios; não é obrigatória. Resultados de busca são apenas candidatos; o coletor abre a página original antes de registrar preços.

Bloqueios, páginas dinâmicas e URLs encurtadas podem impedir a coleta na Shopee e Mercado Livre; não há contorno de CAPTCHA ou autenticação. A descoberta sem chave fica limitada às fontes e listagens configuradas. APIs oficiais adicionais podem ser integradas futuramente. Consulte os termos de uso das fontes antes de ativá-las; retire fontes que não autorizem coleta. Nenhuma chave ou credencial deve entrar no YAML ou nos dados públicos. Não registre dados privados em repositórios públicos.

## Testes

`python -m unittest discover -s tests -v`

O painel web está em https://sigin.github.io/collector/ após habilitar GitHub Pages. Notificações próprias são uma melhoria futura. A análise pode ser feita pelo ChatGPT lendo os arquivos do GitHub; não depende de uma assinatura de API de IA.

## Novidades 0.2.0

Cinco novas fontes diretas para o monitor do violino. São candidatas: não assumimos luteria ou reputação. A coleta separa erros de acesso, falhas de extração, listagens vazias não verificadas e ausência de preço; não trata resultados vazios como inexistência de ofertas. Acessórios com declaração explícita são diferenciados de menções; a validação final permanece humana. O campo Pix só é extraído de uma área de compra configurada e identificada, não de números encontrados na página inteira.

### APIs opcionais

- Brave Search: configure BRAVE_SEARCH_API_KEY. Os créditos mensais e preços dependem do plano vigente; consulte https://brave.com/search/api/. Busca fornecida por Brave Search API. URLs descobertas aparecem como evidência de descoberta, sem converter snippets em preços atuais.
- Mercado Livre: configure MELI_ACCESS_TOKEN apenas se possuir uma aplicação autorizada e token válido conforme https://developers.mercadolivre.com.br/pt_br/autenticacao-e-autorizacao. O token expira; a versão 0.2 não implementa renovação automática. Resultados da API de busca ficam em events.candidates, separados de observações diretas; preço da API não prova regulagem, estoque, frete ou cupom. Nenhuma tentativa de contornar robots.txt ou autenticação.
- Sem secrets, as lojas diretas continuam sendo consultadas.

## Monitor secundário de violinos

`violino_alternativas` roda às 13:35 UTC (10h35 no Rio), com histórico separado e perfis/limites sugeridos em YAML. Veja [comparativo e fontes](docs/violinos-comparativo.md). O monitor VE144 permanece prioritário. As avaliações estruturadas são declarações da página, não prova de reputação ou de luteria.

## Recuperação e saúde dos agendamentos (0.3.0)

- Coletas normais: 10h15 (VE144) e 10h35 (alternativas), horário de Brasília.
- Recuperação: 12h45 e 16h15. Executa somente monitores sem dados úteis do dia; coleta parcial com preço conta como útil. Uma execução manual do workflow Recuperação faz a mesma checagem.
- Auditoria: 17h45. Falha a Action se faltar coleta útil após a tolerância de 60 minutos; relatório no resumo da execução. Notificações GitHub dependem das preferências da conta e do ator associado ao cron.
- Horários sujeitos a atrasos ou descarte no GitHub. Redundância não garante operação durante uma indisponibilidade geral da plataforma.
- Cada monitor possui sua própria chave de concorrência; tentativas de push simultâneas são reconciliadas por rebase com retry, sem force push.
- O painel distingue espera, dados atuais, coleta parcial, coleta sem resultado útil e dados antigos. Não modifica datas históricas.
- Para adicionar um monitor à recuperação, registre-o em monitors/schedule.json com id, name, due, grace_minutes e require_price. Mantenha o workflow específico. Novos monitores fora do registro não são auditados.
- Teste local: python -m collector.health --monitor violino ou python -m collector.health --audit.
- Não há promessa de recuperação dos preços de um dia perdido; a nova coleta recebe seu horário real.

## Fontes indiretas (experimento 0.4.0)

Veja [documentação e limites](docs/indirect-providers.md). Action experimental sem credenciais, para Descontinho REST e cloo.be MCP. Resultados em `experiments/indirect/`, separados das séries principais. Disparo manual ou por alteração; não agendado até validar cobertura.

O monitor secundário também acompanha Antoni Marsale HV110, HV320 e HV380, incluindo reposição de estoque. Consulte os preços-alvo e as fichas comerciais no comparativo.
