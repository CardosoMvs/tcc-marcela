# Extração pixel a pixel — uso e cobertura + estoque de COS 1985–2025

## Arquitetura

```
GEE (gee/extracao.js)
  ├─ assets de classe (01/02/03) já rasterizados e alinhados
  ├─ MapBiomas C11  → classification_1985..2025   (uso)
  ├─ MapBiomas Solo C4 → carbon_1985..2025        (estoque de COS, t/ha, 0–30 cm)
  └─ exporta 1 GeoTIFF por município (3 + 82 bandas, grade exata de 30 m)
        ↓  baixar do Drive
scripts/gee_tif_to_csv.py
  └─ 1 CSV por município, com TODOS os pixels válidos
```

**Por que GeoTIFF e não CSV direto no GEE?** Para 244.719.631 pixels × 41 anos
seriam ~10 bilhões de valores. Exportar isso como tabela via
`ee.Image.sample` + `Export.table` não é viável (um *feature* por pixel,
limites de amostragem e custo computacional proibitivo). O GeoTIFF é exato,
paralelizável e o CSV é gerado localmente sem perda.

**Formato do CSV: largo** — uma linha por pixel e uma coluna por ano
(`uso_1985`…`uso_2025`, `carbono_1985`…`carbono_2025`). O formato longo
(uma linha por pixel-ano) daria ~10 bilhões de linhas e não é prático.

## 1) Rodar no GEE

Abra o Code Editor e cole `gee/extracao.js`. No topo, ajuste:

```js
var ANO_INICIO = 1985;
var ANO_FIM = 2025;        // inclusive
var PASTA_DRIVE = 'TCC-marcela_stack30m';
var LOTE_INICIO = 0;       // 0, 50, 100, ... (lotes de 50)
var LOTE_FIM = 50;
var INICIAR_TAREFAS = true;
```

O script:

- lê os assets `projects/laboratorio-de-pedometria/assets/TCC-marcela/...`;
- monta a pilha de **3 + 2×41 = 85 bandas** na grade exata dos rasters de
  classe (`crsTransform` igual ao raster base);
- mascara cada export para um município (`mun.eq(valor)`);
- cria/dispara as tarefas do lote atual.

Rode os lotes alterando `LOTE_INICIO`/`LOTE_FIM`:
`0–50, 50–100, 100–150, 150–200, 200–250, 250–300, 300–350, 350–399`.
Não repita o mesmo lote (evita tarefas duplicadas).

Cada tarefa gera `mun_001_Abatia.tif` etc. na pasta do Drive.

### Bandas exportadas

| # | banda | conteúdo | nodata |
|---:|---|---|---|
| 1 | `municipio` | valor 1..399 (0 = fora do município) | 0 |
| 2 | `imediata` | valor 1..29 | 0 |
| 3 | `intermediaria` | valor 1..6 | 0 |
| 4..44 | `uso_1985` … `uso_2025` | **valor cru** da classe (MapBiomas C11) | 0 |
| 45..85 | `carbono_1985` … `carbono_2025` | **valor cru** do raster (Solo C4) | 0 (export) |

> Os valores são gravados **exatamente como estão nos rasters do MapBiomas**:
> sem escala, sem reclassificação e sem conversão de nodata. O GEE reamostra
> por `nearest` por padrão ao ajustar a grade, o que só alinha e mantém o
> valor do pixel (a API `resample()` só aceita `bilinear`/`bicubic`).
> O GEE exige um tipo único no export (UInt16 x Byte falha), então a pilha é
> gravada em **Float32**; os valores são preservados e o conversor imprime
> `75` em vez de `75.0`, mantendo `75.25` quando houver decimal.
> Uso `0` = sem dado, como na Coleção 11.

## 2) Baixar e converter para CSV

Baixe a pasta do Drive e descompacte em `gee_export/` (ou aponte `--entrada`).

```bash
python scripts/gee_tif_to_csv.py --entrada gee_export --saida csv
```

Se você mudou os anos no GEE, passe os mesmos limites:

```bash
python scripts/gee_tif_to_csv.py --entrada gee_export --saida csv \
  --ano-inicio 1985 --ano-fim 2025
```

Opções úteis:

```bash
# nomes de município/imediata/intermediária em cada linha
python scripts/gee_tif_to_csv.py --entrada gee_export --saida csv --com-nomes

# comprime a saída (.csv.gz) — bastante recomendado para 41 anos
python scripts/gee_tif_to_csv.py --entrada gee_export --saida csv --gzip

# inclui coordenada do centro do pixel
python scripts/gee_tif_to_csv.py --entrada gee_export --saida csv --xy

# processa só alguns arquivos (teste)
python scripts/gee_tif_to_csv.py --entrada gee_export --saida csv --limite 3
```

Saída padrão (códigos, separador `;`):

```csv
municipio;imediata;intermediaria;uso_1985;...;uso_2025;carbono_1985;...;carbono_2025
1;25;4;33;...;15;75;...;73
```

Uma linha por pixel válido, com os números crus das bandas (se o estoque de COS for
decimal no asset, sai decimal; se inteiro, sai inteiro).
Com `--com-nomes` entram apenas `municipio_nome`, `imediata_nome` e
`intermediaria_nome` (nomes de uso repetidos 41 vezes aumentariam demais o
arquivo; use a legenda salva).

## 3) Volume esperado

| Saída | Linhas | Colunas | Tamanho aprox. |
|---|---:|---:|---:|
| CSV códigos | 244.719.631 | 85 | ~70 GB |
| CSV + nomes de região | 244.719.631 | 88 | ~72 GB |
| CSV.gz | 244.719.631 | 85 | ~10–20 GB |
| GeoTIFF por município (GEE) | — | 85 bandas Float32 | ~30–60 GB no total |

O GeoTIFF usa Float32 em todas as bandas (exigência de tipo único do GEE);
se o volume for problema, rode um intervalo menor de anos.

Arquivos maiores: Cascavel (~12,5M pixels) pode passar de 3 GB em CSV puro.
Se o volume for demais, rode o GEE/conversor com um intervalo menor de anos
(`--ano-inicio/--ano-fim`) ou use `--gzip`.

## 4) Controle de qualidade

O conversor gera `csv/_qc.csv` comparando, município por município, os
pixels exportados com os `n_pixels` da legenda
(`rasterizado/03_municipios_legenda.csv`). O total esperado é
**244.719.631** pixels.

Status possíveis: `OK`, `DIVERGENTE`, `AUSENTE` (export não baixado).

- `AUSENTE`: falta rodar/baixar aquele lote no GEE.
- `DIVERGENTE`: confira se a exportação usou a grade correta
  (`CRS_TRANSFORM`) e se o arquivo está completo.

## Legendas

- Uso: `gee/legendas/legenda_uso_mapbiomas_col11.csv` (código → nome PT/EN,
  oficial MapBiomas Coleção 11). Código `0` = sem dado.
- Intermediárias: `rasterizado/01_intermediarias_legenda.csv` (`NM_RGINT`).
- Imediatas: `rasterizado/02_imediatas_legenda.csv` (`NM_RGI`).
- Municípios: `rasterizado/03_municipios_legenda.csv` (`NM_MUN`).

## Observações

- **Estoque de COS:** estoque orgânico do solo em t/ha, camada 0–30 cm
  (MapBiomas Solo Coleção 4), com os valores exatamente como no asset
  (inteiros ou decimais, sem escala).
- **Anos:** a Coleção 11 e a Coleção 4 cobrem 1985–2025. O script imprime as
  bandas disponíveis no Console; se algum ano não existir no asset, ajuste
  `ANO_FIM` (e passe o mesmo intervalo ao conversor).
- **Reprodutibilidade:** `scripts/gen_gee_extracao.py` regenera
  `gee/extracao.js` e `gee/municipios_bbox.csv` a partir dos shapefiles.
