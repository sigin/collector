# Fontes indiretas — experimento 0.4.0

- Descontinho: https://descontinho.app/api/v1 e https://descontinho.app/openapi.json. REST público sem chave, uso livre com atribuição. O filtro q não busca todo o catálogo: filtra a página lida. A consulta por itemId permite testar um anúncio Shopee conhecido. Limite 60/min por IP. Fonte de preço: última leitura da API de afiliados, não checkout. Citar pageUrl e lastReadAt. Não seguir buyUrl automaticamente.
- cloo.be: https://cloo.be/mcp/ e https://cloo.be/termos/. MCP público somente leitura sem login; consultas pontuais, sem buscas em massa. Teste limitado a três buscas de modelos e até dois detalhes. Citar página da oferta e verified_at; a resposta não garante identificação da loja. Não confundir desconto anunciado com histórico. Não copiar código de terceiros.
- Ofertag, PuxaPena, Zoom, Buscapé, Promobit e Pelando: não ativados; interface automatizada autorizada e cobertura específica não confirmadas. A busca do Ofertag pelo VE144 não pôde ser aberta no teste via ferramenta web.
- API do Descontinho foi documentada, mas as consultas de produto via ferramenta web não abriram. O workflow fará a validação real por HTTP.
- Nenhum resultado experimental é uma oferta de compra confirmada. Não registrar estoque, vendedor, frete, cupom ou regulagem por inferência. A série original não é alterada.
- Relatórios em experiments/indirect/latest.json e history.jsonl. Workflow manual ou disparado por alterações do experimento. Sem agendamento recorrente até avaliar resultados e condições de uso.

## Segunda rodada: cobertura e controles positivos

A primeira rodada (14/12/2026 21:41 UTC) não retornou candidatos: Descontinho item 23393282851 HTTP 404, busca de catálogo vazia; cloo.be três buscas vazias. Não confundir ausência no catálogo com ausência no marketplace.

- FarejaPreço: https://farejapreco.com.br/dados-abertos e https://farejapreco.com.br/dados-abertos/termos. API GET pública, consultas pontuais, até 10 buscas/min/IP. Preço apenas publicado, BRL e conferido há até três dias; atribuição obrigatória ao FarejaPreço com data e product_url. Sem preço de checkout ou link da loja; não copiar catálogo, não revender dados.
- Mundo do Desconto: https://mundododesconto.com.br/dados-abertos e https://mundododesconto.com.br/dados-abertos/termos. API pública de descoberta de páginas. Por restrição contratual, NÃO importar preços, histórico ou descrições de suas páginas. Slug é pista, não confirmação de identidade. Atribuir link de origem.
- Testes de controle: página não filtrada (Descontinho), air fryer (cloo.be), iPhone 17 (FarejaPreço e Mundo do Desconto). Só contagens e nomes dos campos são registrados, sem salvar preços de controles.
- Sem agendamento recorrente. A segunda rodada é limitada a consultas específicas, com espera de 1s entre chamadas e interrupção da fonte aberta em 429. Não interpretar resposta vazia como falha técnica.
