/**
 * Dashboard — Carbono no solo onde o uso é nodata
 * Coleção 11 (uso e cobertura) × Coleção 4 (COS 0–30 cm)
 *
 * COMO USAR
 *   1. Abra o Code Editor do Earth Engine.
 *   2. Cole este script e clique em Run.
 *   3. Escolha o ano e, se quiser, um agrupamento no painel.
 *
 * O mapa calcula a máscara diretamente nos assets:
 *   uso = nodata (classe 0/mascarado) E COS > 0.
 *
 * Os números do painel e os retângulos dos agrupamentos vêm da análise local
 * de 30 m (2025) usada como referência. O asset de uso mascara o valor 0,
 * por isso o script usa uso.unmask(0).eq(0) para identificar o nodata.
 *
 * O asset com os 14.328 pontos da análise local está configurado em PONTOS_ASSET.
 * Se quiser trocar, suba outro CSV/tabela e atualize o ID.
 */

var LULC_ID = 'projects/mapbiomas-public/assets/brazil/lulc/collection11/mapbiomas_brazil_collection11_coverage_v3';
var SOLO_ID = 'projects/mapbiomas-public/assets/brazil/soil/collection4/mapbiomas_brazil_collection4_soil_carbon_v1';
var ANO_INI = 1985;
var ANO_FIM = 2025;
var ANO_INICIAL = 2025;
var PONTOS_ASSET = 'projects/cardosomvs/assets/nodata_pontos_2025';

var lulc = ee.Image(LULC_ID);
var solo = ee.Image(SOLO_ID);

var CLASSES_C11 = __CLASSES_C11__;
var PALETA_C11 = __PALETA_C11__;
var PALETA_COS = ['#ffffe5', '#fff7bc', '#fee391', '#fec44f', '#fe9929',
                  '#ec7014', '#cc4c02', '#993404', '#662506'];
var STATS = __STATS__;
var CLUSTERS = __CLUSTERS__;

var clustersFc = ee.FeatureCollection(CLUSTERS.map(function (c) {
  return ee.Feature(ee.Geometry.Rectangle(c.bbox), {
    nome: c.nome, n: c.n, cos: c.cos, top: c.top
  });
}));

Map.setOptions('HYBRID');
Map.setCenter(-52.5, -12, 4);

/* ------------------------------- painel ------------------------------- */
var painel = ui.Panel({style: {position: 'top-left', width: '390px', padding: '10px'}});
var titulo = ui.Label('Carbono no solo onde o uso é nodata',
  {fontWeight: 'bold', fontSize: '17px', margin: '0 0 2px 0'});
var sub = ui.Label('Coleção 11 (uso) × Coleção 4 (COS 0–30 cm)',
  {fontSize: '11px', color: '#666', margin: '0 0 8px 0'});

var anos = [];
for (var a = ANO_INI; a <= ANO_FIM; a++) anos.push(String(a));
var seletorAno = ui.Select({
  items: anos,
  value: String(ANO_INICIAL),
  style: {width: '105px'},
  onChange: function (a) { desenha(parseInt(a, 10)); }
});
var seletorGrupo = ui.Select({
  items: ['Brasil'].concat(CLUSTERS.map(function (c) { return c.nome; })),
  value: 'Brasil',
  style: {width: '235px'},
  onChange: function (g) { atualizaGrupo(g); }
});
var linhaAno = ui.Panel({
  layout: ui.Panel.Layout.flow('horizontal'),
  widgets: [ui.Label('Ano', {fontSize: '11px', color: '#666'}), seletorAno]
});
var linhaGrupo = ui.Panel({
  layout: ui.Panel.Layout.flow('horizontal'),
  widgets: [ui.Label('Agrupamento', {fontSize: '11px', color: '#666'}), seletorGrupo]
});
var statsLabel = ui.Label('', {fontSize: '12px', margin: '8px 0 0 0', whiteSpace: 'pre-wrap'});
var grupoLabel = ui.Label('', {fontSize: '11px', color: '#444', margin: '4px 0 0 0', whiteSpace: 'pre-wrap'});

var legenda = ui.Panel({layout: ui.Panel.Layout.flow('horizontal'), style: {margin: '7px 0 0 0'}});
legenda.add(ui.Label('■', {color: '#cc4c02', fontSize: '14px', margin: '0 4px 0 0'}));
legenda.add(ui.Label('uso 0 + COS > 0', {fontSize: '10px', margin: '0 10px 0 0'}));
legenda.add(ui.Label('■', {color: '#9e9e9e', fontSize: '14px', margin: '0 4px 0 0'}));
legenda.add(ui.Label('uso nodata (todos)', {fontSize: '10px'}));

var nota = ui.Label(
  'A máscara laranja é calculada nos assets: uso = nodata (classe 0) e COS > 0. ' +
  'Densidade (1 km) mostra os agrupamentos em zoom amplo; a camada de 30 m mostra os pixels no zoom local. ' +
  'Os pontos vermelhos são os 14.328 pontos da análise local. ' +
  'Ative a camada COS na lista de layers para ver o carbono; cinza = uso nodata (todos).',
  {fontSize: '10px', color: '#666', margin: '8px 0 0 0'}
);

painel.add(titulo);
painel.add(sub);
painel.add(linhaAno);
painel.add(linhaGrupo);
painel.add(statsLabel);
painel.add(grupoLabel);
painel.add(legenda);
painel.add(nota);
Map.add(painel);

/* ------------------------------- camadas ------------------------------- */
function limparCamadas() {
  var n = Map.layers().length();
  for (var i = n - 1; i >= 1; i--) Map.layers().remove(Map.layers().get(i));
}

function fmt(n) { return Number(n).toLocaleString('pt-BR'); }

function atualizaStats(ano) {
  var s = STATS[String(ano)];
  if (!s || !s.n) {
    statsLabel.setValue('Ano ' + ano + ': sem pixels de uso 0 com COS > 0.');
    return;
  }
  statsLabel.setValue(
    'Ano ' + ano +
    '\nPixels: ' + fmt(s.n) +
    '\nÁrea: ' + fmt(s.area) + ' ha' +
    '\nCOS médio: ' + Number(s.cos).toLocaleString('pt-BR',
      {minimumFractionDigits: 1, maximumFractionDigits: 1}) + ' t/ha'
  );
}

function limpaNome(s) {
  return String(s).replace(/—/g, '-');
}

function atualizaGrupo(nome) {
  if (nome === 'Brasil') {
    Map.setCenter(-52.5, -12, 4);
    grupoLabel.setValue('Selecione um agrupamento para aproximar.');
    return;
  }
  var c = CLUSTERS.filter(function (x) { return x.nome === nome; })[0];
  if (!c) return;
  var span = Math.max(c.bbox[2] - c.bbox[0], c.bbox[3] - c.bbox[1]);
  var zoom = span < 0.05 ? 12 : span < 0.2 ? 11 : span < 1 ? 9 : 7;
  Map.centerObject(ee.Geometry.Rectangle(c.bbox), zoom);
  grupoLabel.setValue(limpaNome(c.nome) + ' — ' + fmt(c.n) +
    ' px; COS ' + Number(c.cos).toLocaleString('pt-BR',
      {minimumFractionDigits: 1, maximumFractionDigits: 1}) + ' t/ha\n' + c.top);
}

function desenha(ano) {
  limparCamadas();
  var uso = lulc.select('classification_' + ano);
  var carb = solo.select('carbon_' + ano);

  // Uso C11: remapeia os códigos para índices e aplica a paleta oficial.
  // O nodata (0) está mascarado no asset e fica transparente.
  var idx = uso.remap(CLASSES_C11, ee.List.sequence(0, CLASSES_C11.length - 1));
  Map.addLayer(
    idx.visualize({min: 0, max: CLASSES_C11.length - 1, palette: PALETA_C11}),
    {}, 'Uso C11 ' + ano, true, 0.78
  );

  // COS (t/ha) - começa desligado para não cobrir o uso.
  Map.addLayer(carb, {min: 0, max: 120, palette: PALETA_COS},
    'COS ' + ano + ' (t/ha)', false, 0.85);

  // nodata de uso (todos) e a interseção uso=0 & COS>0.
  var nodata = uso.unmask(0).eq(0);
  Map.addLayer(nodata.selfMask(), {palette: ['#9e9e9e']},
    'Uso nodata (todos)', false, 0.55);

  var alvo = nodata.and(carb.gt(0));

  // Densidade em 1 km: torna os agrupamentos visíveis em zoom amplo.
  var dens = alvo.unmask(0).reduceResolution({
    reducer: ee.Reducer.mean(),
    maxPixels: 4096
  }).reproject({crs: 'EPSG:4326', scale: 1000});
  Map.addLayer(dens.selfMask(), {min: 0.002, max: 0.15,
    palette: ['#fee0b6', '#fec44f', '#cc4c02', '#662506']},
    'Densidade (1 km) — uso 0 + COS>0', true, 0.85);

  // Pixels de 30 m (mais visíveis no zoom local).
  Map.addLayer(alvo.selfMask(), {palette: ['#cc4c02']},
    'Uso 0 + COS > 0 (30 m)', true, 0.95);

  // Agrupamentos da análise local (retângulos).
  Map.addLayer(clustersFc.style({color: '#111111', fillColor: '00000000', width: 1.3}),
    {}, 'Agrupamentos (análise local)', true);

  if (PONTOS_ASSET) {
    var pts = ee.FeatureCollection(PONTOS_ASSET);
    Map.addLayer(pts.style({color: '#a50f15', pointSize: 2, fillColor: '#a50f15'}),
      {}, 'Pontos da análise local (14.328)', true);
  }

  atualizaStats(ano);
}

desenha(ANO_INICIAL);
atualizaGrupo('Brasil');
