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

var CLASSES_C11 = [3, 6, 4, 7, 5, 49, 12, 77, 11, 84, 50, 32, 29, 15, 39, 20, 40, 62, 41, 46, 47, 35, 48, 9, 21, 23, 24, 30, 75, 91, 25, 33, 31];
var PALETA_C11 = ["#1f8d49", "#007785", "#7dc975", "#228c70", "#04381d", "#02d659", "#d6bc74", "#86b074", "#519799", "#81dbbf", "#ffaa5f", "#fc8114", "#ad5100", "#edde8e", "#f5b3c8", "#db7093", "#c71585", "#ff69b4", "#f54ca9", "#d68fe2", "#9932cc", "#9065d0", "#e6ccff", "#7a5900", "#ffefc3", "#ffa07a", "#d4271e", "#9c0027", "#757272", "#403d3e", "#db4d4f", "#2532e4", "#091077"];
var PALETA_COS = ['#ffffe5', '#fff7bc', '#fee391', '#fec44f', '#fe9929',
                  '#ec7014', '#cc4c02', '#993404', '#662506'];
var STATS = {"1985":{"n":41700,"area":3614,"cos":40.57},"1986":{"n":41037,"area":3556,"cos":40.56},"1987":{"n":39937,"area":3460,"cos":40.58},"1988":{"n":38552,"area":3340,"cos":40.52},"1989":{"n":37817,"area":3275,"cos":40.61},"1990":{"n":36949,"area":3199,"cos":40.59},"1991":{"n":35921,"area":3110,"cos":40.6},"1992":{"n":34683,"area":3002,"cos":40.56},"1993":{"n":33766,"area":2922,"cos":40.58},"1994":{"n":31999,"area":2769,"cos":40.58},"1995":{"n":30011,"area":2597,"cos":40.59},"1996":{"n":29160,"area":2524,"cos":40.53},"1997":{"n":28365,"area":2455,"cos":40.6},"1998":{"n":26971,"area":2334,"cos":40.57},"1999":{"n":25918,"area":2242,"cos":40.57},"2000":{"n":25367,"area":2194,"cos":40.59},"2001":{"n":23674,"area":2047,"cos":40.66},"2002":{"n":22126,"area":1914,"cos":40.88},"2003":{"n":20686,"area":1789,"cos":40.85},"2004":{"n":20260,"area":1752,"cos":40.97},"2005":{"n":19691,"area":1703,"cos":41.02},"2006":{"n":19239,"area":1663,"cos":41.05},"2007":{"n":18889,"area":1633,"cos":40.94},"2008":{"n":18626,"area":1609,"cos":40.73},"2009":{"n":18025,"area":1557,"cos":40.83},"2010":{"n":17588,"area":1520,"cos":40.95},"2011":{"n":17119,"area":1479,"cos":41.01},"2012":{"n":16907,"area":1462,"cos":41.16},"2013":{"n":17018,"area":1471,"cos":41.22},"2014":{"n":17147,"area":1482,"cos":41.31},"2015":{"n":17083,"area":1476,"cos":41.45},"2016":{"n":17169,"area":1484,"cos":41.53},"2017":{"n":16993,"area":1469,"cos":41.64},"2018":{"n":16453,"area":1422,"cos":41.59},"2019":{"n":15769,"area":1363,"cos":41.59},"2020":{"n":15632,"area":1351,"cos":41.57},"2021":{"n":15378,"area":1329,"cos":41.5},"2022":{"n":15263,"area":1319,"cos":41.43},"2023":{"n":14860,"area":1284,"cos":41.46},"2024":{"n":14650,"area":1266,"cos":41.43},"2025":{"n":14328,"area":1238,"cos":41.4}};
var CLUSTERS = [{"nome":"Pantanal/SO MT","n":8601,"cos":42.37,"bbox":[-59.279,-16.662,-56.75,-14.519],"top":"MT/Cáceres (6516); MT/Porto Esperidião (812); MT/Curvelândia (287)"},{"nome":"Norte/Noroeste MT","n":1913,"cos":36.05,"bbox":[-60.059,-14.487,-56.52,-11.831],"top":"MT/Juína (416); MT/Comodoro (367); MT/Diamantino (233)"},{"nome":"Centro MT","n":516,"cos":38.1,"bbox":[-56.4,-13.797,-54.012,-12.393],"top":"MT/Nova Mutum (120); MT/Paranatinga (106); MT/Sorriso (94)"},{"nome":"Nordeste MT/Araguaia","n":1243,"cos":44.23,"bbox":[-53.947,-13.662,-50.347,-9.838],"top":"MT/Santa Terezinha (371); MT/Gaúcha do Norte (172); MT/Canabrava do Norte (119)"},{"nome":"PA — Araguaia","n":383,"cos":49.69,"bbox":[-50.305,-9.773,-49.415,-7.882],"top":"PA/Santana do Araguaia (188); PA/Santa Maria das Barreiras (85); PA/Conceição do Araguaia (83)"},{"nome":"MA — Norte","n":366,"cos":46.62,"bbox":[-44.599,-3.959,-43.74,-2.552],"top":"MA/Presidente Vargas (98); MA/Cachoeira Grande (63); MA/Itapecuru Mirim (41)"},{"nome":"MA — Centro","n":229,"cos":38.71,"bbox":[-47.309,-5.46,-44.733,-4.139],"top":"MA/Amarante do Maranhão (59); MA/Arame (44); MA/Lago da Pedra (39)"},{"nome":"TO","n":161,"cos":38.47,"bbox":[-48.789,-8.995,-48.052,-5.536],"top":"TO/Colméia (35); TO/Piraquê (23); TO/Wanderlândia (16)"},{"nome":"MG — Limeira do Oeste","n":711,"cos":37.29,"bbox":[-50.718,-19.415,-50.71,-19.404],"top":"MG/Limeira do Oeste (711)"},{"nome":"RO — Vilhena","n":198,"cos":36.42,"bbox":[-60.451,-12.875,-59.995,-12.074],"top":"RO/Vilhena (198)"},{"nome":"MS — Corumbá","n":7,"cos":46.43,"bbox":[-57.562,-19.245,-57.43,-18.076],"top":"MS/Corumbá (7)"}];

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
