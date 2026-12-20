/**
 * Extrai o uso da terra (MapBiomas Coleção 11) para cada linha da matriz de
 * carbono, usando o ano da própria linha (propriedade `year`).
 *
 * Saída: id, carbono_gm2, year, uso_c11 (código) e uso_c11_nome.
 * Opcionalmente mantém as colunas de fração de uso que já existem na matriz.
 *
 * Como usar:
 *   1. Abra no Code Editor do Earth Engine.
 *   2. Ajuste os caminhos/parâmetros abaixo.
 *   3. Run. A exportação CSV vai para o Google Drive (pasta padrão do EE).
 *
 * Observação: `sampleRegions` descarta pontos sem dado na imagem; todos os
 * pontos da matriz estão dentro do Brasil, portanto devem ter classificação.
 */

var matriz_path = 'projects/mapbiomas-brazil/assets/SOIL/MATRIX/collection4/carbon/Taciara-MBSolo-c04_2026_11_29_soildata_carbon_modeling_trep';
var lulc_path = 'projects/mapbiomas-public/assets/brazil/lulc/collection11/mapbiomas_brazil_collection11_coverage_v3';

var ANO_INI = 1985;
var ANO_FIM = 2024;        // a matriz vai até 2024; a C11 tem bandas até 2025
var ESCALA = 30;
var MANTER_FRACOES = false; // true = mantém as frações de uso já presentes na matriz
var NOME_EXPORT = 'matriz_uso_c11_por_ano';

var matriz = ee.FeatureCollection(matriz_path);
var lulc = ee.Image(lulc_path);

// Colunas de fração de uso da própria matriz (usadas só se MANTER_FRACOES=true).
var COLUNAS_FRACAO = [
  'formacaoFlorestal', 'formacaoCampestre', 'formacaoSavanica', 'pastagem',
  'lavouras', 'lavourasPerene', 'lavourasTemp', 'mosaicoDeUsos',
  'silvicultura', 'restingas', 'campoAlagadoAreaPantanosa', 'afloramento',
  'outrasFormacoesFlorestais'
];

// Legenda da Coleção 11 (código -> nome).
var NOMES_C11 = ee.Dictionary({
  0: 'Sem dado',
  3: 'Formação Florestal',
  4: 'Formação Savânica',
  5: 'Mangue',
  6: 'Floresta Alagável',
  7: 'Savana Alagada (beta)',
  9: 'Silvicultura',
  11: 'Campo Alagado e Área Pantanosa',
  12: 'Formação Campestre',
  15: 'Pastagem',
  20: 'Cana',
  21: 'Mosaico de usos',
  23: 'Praia, Duna e Areal',
  24: 'Área Urbanizada',
  25: 'Outras Área não Vegetadas',
  29: 'Afloramento Rochoso',
  30: 'Mineração',
  31: 'Aquicultura',
  32: 'Apicum',
  33: 'Rio, Lago e Oceano',
  35: 'Dendê',
  39: 'Soja',
  40: 'Arroz',
  41: 'Outras Lavouras Temporárias',
  46: 'Café',
  47: 'Citrus',
  48: 'Outras Lavouras Perenes',
  49: 'Restinga Arbórea',
  50: 'Restinga Herbácea ou Arbustiva',
  62: 'Algodão (beta)',
  75: 'Usina Fotovoltaica',
  77: 'Formação Herbáceo Arbustiva',
  84: 'Marismas (beta)',
  91: 'Parque eólico (beta)'
});

var PROPRIEDADES = ['id', 'carbono_gm2', 'year'].concat(
  MANTER_FRACOES ? COLUNAS_FRACAO : []
);

var anos = ee.List.sequence(ANO_INI, ANO_FIM);

// Para cada ano, amostra a banda classification_AAAA nos pontos daquele ano.
var partes = anos.map(function (ano) {
  ano = ee.Number(ano);
  var banda = ee.String('classification_').cat(ano.format('%d'));
  var sub = matriz.filter(ee.Filter.eq('year', ano));

  var amostras = lulc.select(ee.List([banda]), ee.List(['uso_c11'])).sampleRegions({
    collection: sub,
    properties: PROPRIEDADES,
    scale: ESCALA,
    geometries: false,
    tileScale: 4
  });

  return amostras.map(function (f) {
    var cod = f.get('uso_c11');
    var props = {
      id: f.get('id'),
      carbono_gm2: f.get('carbono_gm2'),
      year: ee.Number(f.get('year')).toInt(),
      uso_c11: cod,
      uso_c11_nome: NOMES_C11.get(ee.String(ee.Number(cod).toInt()))
    };
    if (MANTER_FRACOES) {
      COLUNAS_FRACAO.forEach(function (c) { props[c] = f.get(c); });
    }
    return ee.Feature(null, props);
  });
});

var tabela = ee.FeatureCollection(partes).flatten();

print('Linhas na matriz:', matriz.size());
print('Linhas extraídas:', tabela.size());
print('Primeiras linhas:', tabela.limit(5));
print('Distribuição das classes (código):', tabela.aggregate_histogram('uso_c11'));

var seletores = ['id', 'carbono_gm2', 'year', 'uso_c11', 'uso_c11_nome'].concat(
  MANTER_FRACOES ? COLUNAS_FRACAO : []
);

Export.table.toDrive({
  collection: tabela,
  description: NOME_EXPORT,
  fileNamePrefix: NOME_EXPORT,
  fileFormat: 'CSV',
  selectors: seletores
});
