# TCC Marcela — Estoque de Carbono Orgânico do Solo (COS) e Uso e Cobertura da Terra (PR)

Pipeline para extrair, agregar e explorar pixels de **uso da terra** (MapBiomas
Coleção 11) e **estoque de carbono orgânico do solo (COS)** (MapBiomas Solo Coleção 4) no Paraná,
1985–2025.

## Dashboard

Abra **`index.html`** no navegador. Ele carrega `dashboard/data.js` e
`dashboard/geo.js` e funciona via `file://` (ECharts e Leaflet vêm de CDN).

O dashboard permite recortar por estado, região intermediária, região imediata
ou município; escolher ano e intervalo; ver composição do uso, estoque de COS médio
por classe, área × estoque de COS, conversões origem→destino, ganho/perda por classe,
mapa municipal e tabela por classe.

Os valores são **brutos**: códigos originais do MapBiomas, estoque de COS em t/ha e
`0 = Sem dado`. Não há reclassificação nem filtro de anomalias.

## Pipeline

1. **Rasterização das malhas do IBGE**
   `python scripts/rasterize_ibge.py` gera os rasters de 30 m alinhados ao
   raster base em `raster/` (não versionado) e as legendas em `rasterizado/`.

2. **Exportação no Google Earth Engine**
   `gee/extracao.js` (Code Editor) lê os assets rasterizados e exporta um
   GeoTIFF por município com 3 bandas de região + 41 de uso + 41 de estoque de COS.

3. **Sincronização e conversão**
   `python scripts/sync_drive_csv.py --watch --intervalo 1800` baixa os
   GeoTIFFs das pastas do Drive, converte para CSV por município e confere a
   contagem de pixels contra a legenda.

4. **Agregação para o dashboard**
   `python scripts/build_dashboard.py` gera `dashboard/data.js` (contagens por
   uso/ano, somas de estoque de COS e transições) e `dashboard/geo.js`.

## Estrutura

```
index.html                  dashboard
dashboard/                  app.js, data.js, geo.js, CSS e README
gee/                        script do GEE, legendas e manifesto de bboxes
scripts/                    rasterização, sync, conversão e agregação
rasterizado/                legendas (os TIFs gerados não são versionados)
index_generic.html          versão genérica original do dashboard
```

## Dados não versionados

Para manter o repositório leve, ficam fora do git (veja `.gitignore`):

- `drive_download/` (GeoTIFFs, ~6,4 GB)
- `csv/` (CSVs por município, ~1,9 GB)
- `raster/` (raster base de 30 m)
- `shp/` (malhas do IBGE)
- `rasterizado/*.tif`, `dashboard/cache/`, `logs/`

O `dashboard/data.js` e o `dashboard/geo.js` **estão versionados** para o
dashboard funcionar direto após o clone. As instruções de reprodução estão em
`gee/README_EXTRACAO.md` e `dashboard/README.md`.

## Observações

- A área de cada município é calibrada pela área oficial do IBGE (`AREA_KM2` do shapefile),
  distribuída proporcionalmente aos pixels; total = 19.929.357 ha. A área exata do pixel varia
  com a latitude (~814,4 m² em média).
- Médias de estoque de COS usam somente pixels com COS válido.
- `analise_areas.csv` compara shapefile, raster (área exata), cobertura MapBiomas e plataforma.
- Fontes: IBGE (malhas 2025), MapBiomas Coleção 11 (uso) e MapBiomas Solo
  Coleção 4 (estoque de COS, 0–30 cm).
