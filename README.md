# Collector — coletores web reutilizáveis

Versão 0.1.0. Motor Python configurado por YAML, independente de IA. Cada monitor tem fontes, campos e workflow próprio. O primeiro é Eagle VE144 4/4.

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

O painel web e notificações próprias são melhorias futuras. A análise pode ser feita pelo ChatGPT lendo os arquivos do GitHub; não depende de uma assinatura de API de IA.
