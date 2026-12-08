# Dashboard — carbono × uso da terra (PR, 1985–2025)

Abra **`index.html`** (na raiz do projeto) diretamente no navegador. Ele carrega
`dashboard/data.js` e `dashboard/geo.js` por `<script>`, então funciona via
`file://` — não precisa de servidor. ECharts e Leaflet vêm de CDN, então é
necessária conexão com a internet.

## O que é

Explorador dos **valores brutos** dos CSVs pixel a pixel:

- uso da terra: códigos originais da MapBiomas Coleção 11 (classes + `0 = Sem dado`);
- carbono do solo: valores originais do MapBiomas Solo Coleção 4 (t/ha, 0–30 cm);
- recortes: estado total, região intermediária, região imediata e município;
- anos: 1985–2025;
- conversões: maiores fluxos origem → destino e ganho/perda por classe.

Não há reclassificação, escala ou filtro de anomalias. As médias de carbono usam
somente pixels com valor válido; a área usa todos os pixels de uso (inclusive
`0 = Sem dado`).

## Como atualizar os dados

Os CSVs são gerados pelo sincronizador do Drive:

```bash
python scripts/sync_drive_csv.py --watch --intervalo 1800
```

Quando houver CSVs novos, reagregue:

```bash
python scripts/build_dashboard.py
```

O script:

- lê `csv/*.csv.gz`;
- grava cache por município em `dashboard/cache/` (só reprocessa CSV novo/mais novo);
- gera `dashboard/data.js` (e `dashboard/geo.js` na primeira vez);
- atualiza `data.js` a cada 20 municípios durante a execução (`--parcial-cada 20`).

Depois é só recarregar o `index.html` no navegador.

## Cobertura

O dashboard mostra no topo e na barra lateral quantos dos 399 municípios já foram
agregados. Enquanto os downloads do GEE não terminam, os totais são parciais
(indicados em laranja).

## Cálculos

- Área: `pixels × 0,0819 ha` (pixel ~30 m × 27,3 m ≈ 819 m²; 1 ha = 10.000 m²). Exibida em hectares.
  É uma aproximação; o valor exato varia com a latitude.
- Carbono médio: `Σ carbono / nº de pixels com carbono válido`.
- Estoque: `Σ carbono (t/ha) × 0,0819 ha / 10⁶` → Mt (aproximado).
- Transições: contagem de pixels com classe A em `ano_a` e classe B em `ano_b`,
  comparadas na mesma grade. A diagonal (permanência) não entra nos gráficos de conversão.

## Arquivos

- `data.js` — agregados por município (contagens por uso/ano, somas de carbono, transições).
- `geo.js` — GeoJSON simplificado dos 399 municípios para o mapa.
- `cache/` — agregados por município (reaproveitados nas próximas execuções).
- `style.css` / `extra.css` — visual reaproveitado do `index.html` genérico.
- `app.js` — lógica do dashboard.

O `index.html` genérico original foi preservado em `index_generic.html`.
