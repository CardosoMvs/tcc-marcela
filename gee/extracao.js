// ============================================================
// TCC-Marcela - extracao pixel a pixel (uso + carbono)
// Google Earth Engine - Code Editor
//
// Saida: um GeoTIFF por municipio, na grade EXATA dos rasters de
// classe (EPSG:4326, 30 m), com 3 + 2*N bandas:
//   1 municipio    (valor 1..399; 0 = fora do municipio)
//   2 imediata     (valor 1..29)
//   3 intermediaria(valor 1..6)
//   4 .. (3+N)         uso_<ano>      (valor cru da classe, MapBiomas C11)
//   (4+N) .. (3+2N)    carbono_<ano>  (valor cru do raster, Solo C4)
//
// Depois baixe a pasta do Drive e rode:
//   python scripts/gee_tif_to_csv.py --entrada <pasta> --saida csv
//   (passe os mesmos --ano-inicio/--ano-fim usados aqui)
// ============================================================

// ---------------- CONFIGURACAO ----------------
var ANO_INICIO = 1985;
var ANO_FIM = 2025;        // inclusive (C11: 1985..2025; Solo C4: 1985..2025)
var PASTA_DRIVE = 'TCC-marcela_stack30m';

// Rode em lotes: LOTE_FIM e exclusivo. Ex.: 0-50, 50-100, ...
var LOTE_INICIO = 0;
var LOTE_FIM = 50;
var INICIAR_TAREFAS = true; // false = apenas cria as tarefas na aba Tasks

var ASSET_BASE = 'projects/laboratorio-de-pedometria/assets/TCC-marcela/';
var ASSET_LULC = 'projects/mapbiomas-public/assets/brazil/lulc/collection11/mapbiomas_brazil_collection11_coverage_v3';
var ASSET_CARB = 'projects/mapbiomas-public/assets/brazil/soil/collection4/mapbiomas_brazil_collection4_soil_carbon_v1';

// Grade exata dos rasters de classe (mesmo transform do raster base)
var CRS = 'EPSG:4326';
var CRS_TRANSFORM = [
  0.00026949458523585647, 0, -54.70335838410033,
  0, -0.00026949458523585647, -22.466416098187175
];

// ---------------- ASSETS ----------------
var mun  = ee.Image(ASSET_BASE + '03_municipios_30m').select([0]).toUint16().rename('municipio');
var ime  = ee.Image(ASSET_BASE + '02_imediatas_30m').select([0]).toUint16().rename('imediata');
var intm = ee.Image(ASSET_BASE + '01_intermediarias_30m').select([0]).toUint16().rename('intermediaria');

var lulcAll = ee.Image(ASSET_LULC);
var carbAll = ee.Image(ASSET_CARB);

// Confira os nomes das bandas no Console antes de rodar os exports.
print('Bandas LULC (C11):', lulcAll.bandNames());
print('Bandas carbono (Solo C4):', carbAll.bandNames());

// Conferencia de alinhamento: a projecao do municipio deve bater com a grade.
print('Projecao do asset municipio:', mun.projection());
print('crsTransform solicitado:', CRS_TRANSFORM);

// ---------------- ANOS 1985..2025 ----------------
var ANOS = [];
for (var a = ANO_INICIO; a <= ANO_FIM; a++) { ANOS.push(a); }
var N_ANOS = ANOS.length;

var bandasUso  = ANOS.map(function (a) { return 'classification_' + a; });
var bandasCarb = ANOS.map(function (a) { return 'carbon_' + a; });
var nomesUso   = ANOS.map(function (a) { return 'uso_' + a; });
var nomesCarb  = ANOS.map(function (a) { return 'carbono_' + a; });

print('Anos:', ANO_INICIO, 'a', ANO_FIM, '| n =', N_ANOS);
print('Tipos LULC:', lulcAll.select(bandasUso).bandTypes());
print('Tipos carbono:', carbAll.select(bandasCarb).bandTypes());

// Valores CRUS: sem escala, sem reclassificacao e sem troca de nodata.
// O GEE ja usa nearest por padrao ao reamostrar para a grade do export
// (a API resample() so aceita 'bilinear' e 'bicubic').
var uso     = lulcAll.select(bandasUso).rename(nomesUso);
var carbono = carbAll.select(bandasCarb).rename(nomesCarb);

// O GEE exige bandas com tipos compativeis no export (UInt16 x Byte falha).
// Float32 uniformiza tudo e preserva os valores inteiros e decimais.
var stack = ee.Image.cat([mun, ime, intm, uso, carbono]).toFloat();
print('Tipos da pilha:', stack.bandTypes());
print('Bandas da pilha (3 regioes + ' + N_ANOS + ' uso + ' + N_ANOS + ' carbono):',
      stack.bandNames());

// As legendas (featureCollections) ja estao nos assets; amostra do esquema:
print('Legenda municipios (amostra):', ee.FeatureCollection(ASSET_BASE + '03_municipios_legenda').limit(3));
print('Legenda imediatas (amostra):', ee.FeatureCollection(ASSET_BASE + '02_imediatas_legenda').limit(3));
print('Legenda intermediarias (amostra):', ee.FeatureCollection(ASSET_BASE + '01_intermediarias_legenda').limit(3));

// ---------------- LISTA DOS MUNICIPIOS ----------------
// v = valor no raster; n = nome; s = slug; b = [xmin, ymin, xmax, ymax] em EPSG:4326
var MUNICIPIOS = [
  {v:   1, n: "Abatiá", s: "Abatia", b: [-50.4830642, -23.3785270, -50.1894679, -23.2224289]},
  {v:   2, n: "Adrianópolis", s: "Adrianopolis", b: [-49.1417597, -24.9464649, -48.4973063, -24.6312389]},
  {v:   3, n: "Agudos do Sul", s: "Agudos_do_Sul", b: [-49.3812291, -26.1408779, -49.2296164, -25.9406025]},
  {v:   4, n: "Almirante Tamandaré", s: "Almirante_Tamandare", b: [-49.4526385, -25.3889504, -49.2275087, -25.2223339]},
  {v:   5, n: "Altamira do Paraná", s: "Altamira_do_Parana", b: [-52.8807689, -24.9340120, -52.5326781, -24.7152646]},
  {v:   6, n: "Alto Paraíso", s: "Alto_Paraiso", b: [-54.0326357, -23.6763550, -53.6490539, -23.3573420]},
  {v:   7, n: "Alto Paraná", s: "Alto_Parana", b: [-52.4234718, -23.2361079, -52.2309901, -22.9046586]},
  {v:   8, n: "Alto Piquiri", s: "Alto_Piquiri", b: [-53.5210666, -24.2550306, -53.3098691, -23.9275626]},
  {v:   9, n: "Altônia", s: "Altonia", b: [-54.1710081, -24.0387205, -53.7368416, -23.7894097]},
  {v:  10, n: "Alvorada do Sul", s: "Alvorada_do_Sul", b: [-51.3578975, -22.9687724, -51.1525931, -22.6642053]},
  {v:  11, n: "Amaporã", s: "Amapora", b: [-52.9406186, -23.2762856, -52.7131893, -23.0017810]},
  {v:  12, n: "Ampére", s: "Ampere", b: [-53.6089569, -26.0225239, -53.3434114, -25.7941832]},
  {v:  13, n: "Anahy", s: "Anahy", b: [-53.2245939, -24.7170822, -53.0815209, -24.5676558]},
  {v:  14, n: "Andirá", s: "Andira", b: [-50.3719866, -23.1239927, -50.1700914, -22.9290013]},
  {v:  15, n: "Ângulo", s: "Angulo", b: [-51.9788633, -23.2660569, -51.8628046, -23.1283417]},
  {v:  16, n: "Antonina", s: "Antonina", b: [-48.8560287, -25.5047939, -48.5522283, -25.0860537]},
  {v:  17, n: "Antônio Olinto", s: "Antonio_Olinto", b: [-50.2704565, -26.0810425, -49.9627084, -25.8137251]},
  {v:  18, n: "Apucarana", s: "Apucarana", b: [-51.6347042, -23.7392136, -51.2122458, -23.4158992]},
  {v:  19, n: "Arapongas", s: "Arapongas", b: [-51.5974848, -23.5514878, -51.2976822, -23.3404767]},
  {v:  20, n: "Arapoti", s: "Arapoti", b: [-50.2228753, -24.3033552, -49.7369471, -23.8417933]},
  {v:  21, n: "Arapuã", s: "Arapua", b: [-51.9217129, -24.4215315, -51.7235652, -24.2323281]},
  {v:  22, n: "Araruna", s: "Araruna", b: [-52.7558258, -24.1061352, -52.4161188, -23.7451144]},
  {v:  23, n: "Araucária", s: "Araucaria", b: [-49.5885811, -25.7906628, -49.3363873, -25.4769839]},
  {v:  24, n: "Ariranha do Ivaí", s: "Ariranha_do_Ivai", b: [-51.6679805, -24.4501940, -51.4201104, -24.3080616]},
  {v:  25, n: "Assaí", s: "Assai", b: [-51.0124018, -23.5569349, -50.7501898, -23.2800815]},
  {v:  26, n: "Assis Chateaubriand", s: "Assis_Chateaubriand", b: [-53.7178445, -24.6916229, -53.4278463, -24.1989376]},
  {v:  27, n: "Astorga", s: "Astorga", b: [-51.8731303, -23.3894181, -51.5880066, -23.0827408]},
  {v:  28, n: "Atalaia", s: "Atalaia", b: [-52.1523390, -23.1953730, -51.9678728, -23.0568631]},
  {v:  29, n: "Balsa Nova", s: "Balsa_Nova", b: [-49.8113990, -25.6227484, -49.5607794, -25.3547745]},
  {v:  30, n: "Bandeirantes", s: "Bandeirantes", b: [-50.4786952, -23.2780284, -50.2071606, -23.0291529]},
  {v:  31, n: "Barbosa Ferraz", s: "Barbosa_Ferraz", b: [-52.2297010, -24.2365005, -51.8871433, -23.9094518]},
  {v:  32, n: "Barra do Jacaré", s: "Barra_do_Jacare", b: [-50.2563362, -23.1515011, -50.0547430, -23.0653016]},
  {v:  33, n: "Barracão", s: "Barracao", b: [-53.6555212, -26.3050406, -53.4288188, -26.1951545]},
  {v:  34, n: "Bela Vista da Caroba", s: "Bela_Vista_da_Caroba", b: [-53.7259529, -25.9579769, -53.5540845, -25.8109272]},
  {v:  35, n: "Bela Vista do Paraíso", s: "Bela_Vista_do_Paraiso", b: [-51.3468149, -23.1200633, -51.1651402, -22.8967513]},
  {v:  36, n: "Bituruna", s: "Bituruna", b: [-51.8236148, -26.3850283, -51.2568956, -25.9128051]},
  {v:  37, n: "Boa Esperança", s: "Boa_Esperanca", b: [-52.8713769, -24.3874328, -52.6244683, -24.1375162]},
  {v:  38, n: "Boa Esperança do Iguaçu", s: "Boa_Esperanca_do_Iguacu", b: [-53.3088443, -25.7068927, -53.1526629, -25.5612422]},
  {v:  39, n: "Boa Ventura de São Roque", s: "Boa_Ventura_de_Sao_Roque", b: [-51.7814248, -25.0168306, -51.4066828, -24.6424071]},
  {v:  40, n: "Boa Vista da Aparecida", s: "Boa_Vista_da_Aparecida", b: [-53.5224898, -25.5384059, -53.3279553, -25.3410158]},
  {v:  41, n: "Bocaiúva do Sul", s: "Bocaiuva_do_Sul", b: [-49.1909632, -25.2846927, -48.5608676, -24.9129242]},
  {v:  42, n: "Bom Jesus do Sul", s: "Bom_Jesus_do_Sul", b: [-53.6740820, -26.2215395, -53.4582727, -26.0872291]},
  {v:  43, n: "Bom Sucesso", s: "Bom_Sucesso", b: [-51.9663711, -23.8086527, -51.6917602, -23.6243477]},
  {v:  44, n: "Bom Sucesso do Sul", s: "Bom_Sucesso_do_Sul", b: [-52.9454304, -26.1695018, -52.7166277, -25.9949931]},
  {v:  45, n: "Borrazópolis", s: "Borrazopolis", b: [-51.7423476, -24.0514141, -51.4555483, -23.8534083]},
  {v:  46, n: "Braganey", s: "Braganey", b: [-53.2047849, -24.9451839, -52.9450457, -24.6336486]},
  {v:  47, n: "Brasilândia do Sul", s: "Brasilandia_do_Sul", b: [-53.6685935, -24.2629620, -53.4342986, -24.0483995]},
  {v:  48, n: "Cafeara", s: "Cafeara", b: [-51.8030968, -22.8902513, -51.6300445, -22.6989971]},
  {v:  49, n: "Cafelândia", s: "Cafelandia", b: [-53.4611228, -24.8098439, -53.2339514, -24.5689082]},
  {v:  50, n: "Cafezal do Sul", s: "Cafezal_do_Sul", b: [-53.6822991, -24.0931650, -53.4559398, -23.8175978]},
  {v:  51, n: "Califórnia", s: "California", b: [-51.4376546, -23.7192477, -51.2363102, -23.6138360]},
  {v:  52, n: "Cambará", s: "Cambara", b: [-50.2123909, -23.0971283, -49.9593778, -22.8947392]},
  {v:  53, n: "Cambé", s: "Cambe", b: [-51.4222739, -23.4008877, -51.1667861, -23.0106662]},
  {v:  54, n: "Cambira", s: "Cambira", b: [-51.6333984, -23.7416699, -51.4740900, -23.4807653]},
  {v:  55, n: "Campina da Lagoa", s: "Campina_da_Lagoa", b: [-52.9884920, -24.7658736, -52.5918490, -24.4709576]},
  {v:  56, n: "Campina do Simão", s: "Campina_do_Simao", b: [-51.8971037, -25.2328997, -51.6323289, -24.9852415]},
  {v:  57, n: "Campina Grande do Sul", s: "Campina_Grande_do_Sul", b: [-49.1377009, -25.3726637, -48.5235774, -24.9944444]},
  {v:  58, n: "Campo Bonito", s: "Campo_Bonito", b: [-53.1114866, -25.1044091, -52.9002492, -24.7001202]},
  {v:  59, n: "Campo do Tenente", s: "Campo_do_Tenente", b: [-49.7941877, -26.0732420, -49.5300015, -25.8875561]},
  {v:  60, n: "Campo Largo", s: "Campo_Largo", b: [-49.8575374, -25.5560876, -49.3698744, -24.9761903]},
  {v:  61, n: "Campo Magro", s: "Campo_Magro", b: [-49.5801043, -25.4207835, -49.3381379, -25.1720858]},
  {v:  62, n: "Campo Mourão", s: "Campo_Mourao", b: [-52.5459258, -24.3000607, -52.1882590, -23.9516081]},
  {v:  63, n: "Cândido de Abreu", s: "Candido_de_Abreu", b: [-51.5045926, -24.9738616, -50.9691907, -24.3916960]},
  {v:  64, n: "Candói", s: "Candoi", b: [-52.4137377, -25.7472346, -51.7358765, -25.2973911]},
  {v:  65, n: "Cantagalo", s: "Cantagalo", b: [-52.2592250, -25.4816926, -51.9935910, -25.1304860]},
  {v:  66, n: "Capanema", s: "Capanema", b: [-53.9932453, -25.7110149, -53.5822689, -25.5024525]},
  {v:  67, n: "Capitão Leônidas Marques", s: "Capitao_Leonidas_Marques", b: [-53.7093320, -25.5671731, -53.4652808, -25.3445792]},
  {v:  68, n: "Carambeí", s: "Carambei", b: [-50.3591409, -25.0268623, -49.9341605, -24.7543372]},
  {v:  69, n: "Carlópolis", s: "Carlopolis", b: [-49.8715401, -23.5664767, -49.5645720, -23.3483137]},
  {v:  70, n: "Cascavel", s: "Cascavel", b: [-53.7256348, -25.3735010, -53.0700854, -24.7410947]},
  {v:  71, n: "Castro", s: "Castro", b: [-50.2466059, -25.0814813, -49.4965940, -24.5382909]},
  {v:  72, n: "Catanduvas", s: "Catanduvas", b: [-53.3292313, -25.3761500, -52.9678118, -25.0909714]},
  {v:  73, n: "Centenário do Sul", s: "Centenario_do_Sul", b: [-51.6545304, -22.9323556, -51.4738706, -22.6561398]},
  {v:  74, n: "Cerro Azul", s: "Cerro_Azul", b: [-49.5729044, -25.1000129, -49.0498293, -24.6693832]},
  {v:  75, n: "Céu Azul", s: "Ceu_Azul", b: [-53.9563606, -25.6090619, -53.6211290, -24.9668338]},
  {v:  76, n: "Chopinzinho", s: "Chopinzinho", b: [-52.7279509, -25.9474369, -52.2076071, -25.6415508]},
  {v:  77, n: "Cianorte", s: "Cianorte", b: [-52.7441789, -23.9554061, -52.4505201, -23.5180830]},
  {v:  78, n: "Cidade Gaúcha", s: "Cidade_Gaucha", b: [-53.0383734, -23.5437835, -52.8448269, -23.2042472]},
  {v:  79, n: "Clevelândia", s: "Clevelandia", b: [-52.5630374, -26.4690431, -52.1446184, -26.1492116]},
  {v:  80, n: "Colombo", s: "Colombo", b: [-49.2703206, -25.3956056, -49.0901732, -25.2237083]},
  {v:  81, n: "Colorado", s: "Colorado", b: [-52.0919354, -22.9599509, -51.8304026, -22.6752964]},
  {v:  82, n: "Congonhinhas", s: "Congonhinhas", b: [-50.6270152, -23.7681456, -50.3819782, -23.4784066]},
  {v:  83, n: "Conselheiro Mairinck", s: "Conselheiro_Mairinck", b: [-50.1975030, -23.6855333, -50.0377765, -23.4860658]},
  {v:  84, n: "Contenda", s: "Contenda", b: [-49.6164124, -25.8082665, -49.3830451, -25.5894226]},
  {v:  85, n: "Corbélia", s: "Corbelia", b: [-53.4099611, -24.9523161, -53.1049926, -24.5184002]},
  {v:  86, n: "Cornélio Procópio", s: "Cornelio_Procopio", b: [-50.8158003, -23.3773256, -50.4630713, -23.0122767]},
  {v:  87, n: "Coronel Domingos Soares", s: "Coronel_Domingos_Soares", b: [-52.1948187, -26.4128891, -51.6932618, -25.9342115]},
  {v:  88, n: "Coronel Vivida", s: "Coronel_Vivida", b: [-52.8234010, -26.1201068, -52.3563587, -25.8674205]},
  {v:  89, n: "Corumbataí do Sul", s: "Corumbatai_do_Sul", b: [-52.2350953, -24.2077858, -52.0488554, -24.0408579]},
  {v:  90, n: "Cruz Machado", s: "Cruz_Machado", b: [-51.6223712, -26.1258941, -50.9335972, -25.6641342]},
  {v:  91, n: "Cruzeiro do Iguaçu", s: "Cruzeiro_do_Iguacu", b: [-53.2034062, -25.6857616, -53.0452069, -25.5069446]},
  {v:  92, n: "Cruzeiro do Oeste", s: "Cruzeiro_do_Oeste", b: [-53.2256919, -23.9781178, -52.9485017, -23.4910394]},
  {v:  93, n: "Cruzeiro do Sul", s: "Cruzeiro_do_Sul", b: [-52.2864131, -23.0668551, -52.0216869, -22.8949566]},
  {v:  94, n: "Cruzmaltina", s: "Cruzmaltina", b: [-51.6230190, -24.1223390, -51.3772990, -23.8813186]},
  {v:  95, n: "Curitiba", s: "Curitiba", b: [-49.3913386, -25.6473862, -49.1823889, -25.3429638]},
  {v:  96, n: "Curiúva", s: "Curiuva", b: [-50.7048334, -24.1245945, -50.2858031, -23.8572496]},
  {v:  97, n: "Diamante D'Oeste", s: "Diamante_D_Oeste", b: [-54.2252495, -25.0806812, -53.9635389, -24.8573251]},
  {v:  98, n: "Diamante do Norte", s: "Diamante_do_Norte", b: [-53.0136730, -22.7113662, -52.7764075, -22.5636240]},
  {v:  99, n: "Diamante do Sul", s: "Diamante_do_Sul", b: [-52.8052558, -25.1347654, -52.5824104, -24.8525898]},
  {v: 100, n: "Dois Vizinhos", s: "Dois_Vizinhos", b: [-53.2619568, -25.8795917, -52.9497396, -25.6057408]},
  {v: 101, n: "Douradina", s: "Douradina", b: [-53.3832159, -23.5055355, -53.1933628, -23.1962614]},
  {v: 102, n: "Doutor Camargo", s: "Doutor_Camargo", b: [-52.3068266, -23.6286429, -52.0980170, -23.5094734]},
  {v: 103, n: "Doutor Ulysses", s: "Doutor_Ulysses", b: [-49.6494809, -24.8004348, -49.1997782, -24.4147871]},
  {v: 104, n: "Enéas Marques", s: "Eneas_Marques", b: [-53.2451550, -25.9922410, -53.0671694, -25.7717389]},
  {v: 105, n: "Engenheiro Beltrão", s: "Engenheiro_Beltrao", b: [-52.4476605, -23.8911264, -52.1095409, -23.6328078]},
  {v: 106, n: "Entre Rios do Oeste", s: "Entre_Rios_do_Oeste", b: [-54.3345280, -24.7575906, -54.0924152, -24.6574956]},
  {v: 107, n: "Esperança Nova", s: "Esperanca_Nova", b: [-53.8834234, -23.7877286, -53.7214825, -23.6581402]},
  {v: 108, n: "Espigão Alto do Iguaçu", s: "Espigao_Alto_do_Iguacu", b: [-52.9211007, -25.5055499, -52.6597777, -25.2629508]},
  {v: 109, n: "Farol", s: "Farol", b: [-52.7686729, -24.2260091, -52.5041609, -24.0220467]},
  {v: 110, n: "Faxinal", s: "Faxinal", b: [-51.4629875, -24.1605407, -51.0792702, -23.8466935]},
  {v: 111, n: "Fazenda Rio Grande", s: "Fazenda_Rio_Grande", b: [-49.3675057, -25.7563200, -49.2386757, -25.6089829]},
  {v: 112, n: "Fênix", s: "Fenix", b: [-52.1481218, -23.9954419, -51.9344663, -23.7878639]},
  {v: 113, n: "Fernandes Pinheiro", s: "Fernandes_Pinheiro", b: [-50.6247541, -25.6574645, -50.3545991, -25.3068389]},
  {v: 114, n: "Figueira", s: "Figueira", b: [-50.4869101, -23.9630370, -50.3751217, -23.7515242]},
  {v: 115, n: "Flor da Serra do Sul", s: "Flor_da_Serra_do_Sul", b: [-53.4778010, -26.3512351, -53.1508020, -26.1591963]},
  {v: 116, n: "Floraí", s: "Florai", b: [-52.4232406, -23.4157222, -52.2169006, -23.2473567]},
  {v: 117, n: "Floresta", s: "Floresta", b: [-52.1905368, -23.6928840, -51.9978438, -23.5176633]},
  {v: 118, n: "Florestópolis", s: "Florestopolis", b: [-51.4895420, -22.9964134, -51.3060158, -22.7926202]},
  {v: 119, n: "Flórida", s: "Florida", b: [-52.0203234, -23.1639708, -51.9124493, -23.0467058]},
  {v: 120, n: "Formosa do Oeste", s: "Formosa_do_Oeste", b: [-53.4725990, -24.4310638, -53.2369318, -24.1606871]},
  {v: 121, n: "Foz do Iguaçu", s: "Foz_do_Iguacu", b: [-54.6222133, -25.6991061, -54.2943499, -25.2094940]},
  {v: 122, n: "Foz do Jordão", s: "Foz_do_Jordao", b: [-52.2322467, -25.7771852, -51.9630104, -25.6094624]},
  {v: 123, n: "Francisco Alves", s: "Francisco_Alves", b: [-53.9942337, -24.1933871, -53.7642849, -24.0044194]},
  {v: 124, n: "Francisco Beltrão", s: "Francisco_Beltrao", b: [-53.3797809, -26.1990272, -52.8826725, -25.9345267]},
  {v: 125, n: "General Carneiro", s: "General_Carneiro", b: [-51.6078012, -26.7191220, -51.2126840, -26.2399099]},
  {v: 126, n: "Godoy Moreira", s: "Godoy_Moreira", b: [-52.0126495, -24.2416299, -51.8152095, -24.0662213]},
  {v: 127, n: "Goioerê", s: "Goioere", b: [-53.2664826, -24.2849331, -52.8527670, -24.0599916]},
  {v: 128, n: "Goioxim", s: "Goioxim", b: [-52.1905528, -25.3190871, -51.8607101, -24.9575918]},
  {v: 129, n: "Grandes Rios", s: "Grandes_Rios", b: [-51.5821746, -24.3027401, -51.3308193, -24.0810446]},
  {v: 130, n: "Guaíra", s: "Guaira", b: [-54.3475788, -24.3891833, -54.0957410, -23.9969943]},
  {v: 131, n: "Guairaçá", s: "Guairaca", b: [-52.8933872, -23.0606927, -52.5885894, -22.7796192]},
  {v: 132, n: "Guamiranga", s: "Guamiranga", b: [-50.9525904, -25.2806413, -50.7211512, -25.0671106]},
  {v: 133, n: "Guapirama", s: "Guapirama", b: [-50.1805255, -23.5539893, -49.9816447, -23.3909461]},
  {v: 134, n: "Guaporema", s: "Guaporema", b: [-52.9408649, -23.4028095, -52.7187456, -23.2606545]},
  {v: 135, n: "Guaraci", s: "Guaraci", b: [-51.7966538, -23.0348262, -51.5744818, -22.8855784]},
  {v: 136, n: "Guaraniaçu", s: "Guaraniacu", b: [-53.0589775, -25.3445441, -52.6524688, -24.7492768]},
  {v: 137, n: "Guarapuava", s: "Guarapuava", b: [-52.0249262, -25.6840519, -51.0872935, -24.9844333]},
  {v: 138, n: "Guaraqueçaba", s: "Guaraquecaba", b: [-48.6642191, -25.4952784, -48.0215374, -24.9754178]},
  {v: 139, n: "Guaratuba", s: "Guaratuba", b: [-48.9948433, -25.9862492, -48.5476276, -25.5951403]},
  {v: 140, n: "Honório Serpa", s: "Honorio_Serpa", b: [-52.5779858, -26.2828622, -52.2071270, -26.0384517]},
  {v: 141, n: "Ibaiti", s: "Ibaiti", b: [-50.4780541, -23.9993998, -50.1133032, -23.5745668]},
  {v: 142, n: "Ibema", s: "Ibema", b: [-53.1059291, -25.2108206, -52.9480155, -25.0949959]},
  {v: 143, n: "Ibiporã", s: "Ibipora", b: [-51.1731027, -23.3485447, -50.9455899, -23.1043801]},
  {v: 144, n: "Icaraíma", s: "Icaraima", b: [-53.7642435, -23.5379121, -53.4402231, -23.2089785]},
  {v: 145, n: "Iguaraçu", s: "Iguaracu", b: [-51.9451099, -23.3068767, -51.7315130, -23.1289376]},
  {v: 146, n: "Iguatu", s: "Iguatu", b: [-53.1498651, -24.7561687, -53.0331720, -24.6048240]},
  {v: 147, n: "Imbaú", s: "Imbau", b: [-50.8907946, -24.5677389, -50.6039726, -24.3107750]},
  {v: 148, n: "Imbituva", s: "Imbituva", b: [-50.8188825, -25.4129692, -50.4449786, -25.0359559]},
  {v: 149, n: "Inácio Martins", s: "Inacio_Martins", b: [-51.4116904, -25.8369547, -50.9561430, -25.4510033]},
  {v: 150, n: "Inajá", s: "Inaja", b: [-52.2943017, -22.8221070, -52.1599067, -22.6134264]},
  {v: 151, n: "Indianópolis", s: "Indianopolis", b: [-52.7499181, -23.5691258, -52.5933488, -23.3957842]},
  {v: 152, n: "Ipiranga", s: "Ipiranga", b: [-50.8516269, -25.2202758, -50.3665022, -24.7956080]},
  {v: 153, n: "Iporã", s: "Ipora", b: [-53.9701806, -24.2108423, -53.5533868, -23.9087537]},
  {v: 154, n: "Iracema do Oeste", s: "Iracema_do_Oeste", b: [-53.3986844, -24.5023949, -53.3030392, -24.3632679]},
  {v: 155, n: "Irati", s: "Irati", b: [-51.1473622, -25.6235378, -50.5776843, -25.3527568]},
  {v: 156, n: "Iretama", s: "Iretama", b: [-52.2799777, -24.5161771, -51.9447448, -24.2011708]},
  {v: 157, n: "Itaguajé", s: "Itaguaje", b: [-52.0354043, -22.8056417, -51.9035497, -22.5375129]},
  {v: 158, n: "Itaipulândia", s: "Itaipulandia", b: [-54.4756229, -25.2502567, -54.1906231, -25.0321412]},
  {v: 159, n: "Itambaracá", s: "Itambaraca", b: [-50.5438013, -23.0713148, -50.3336909, -22.9034056]},
  {v: 160, n: "Itambé", s: "Itambe", b: [-52.1212430, -23.8201493, -51.9143406, -23.6100427]},
  {v: 161, n: "Itapejara d'Oeste", s: "Itapejara_d_Oeste", b: [-52.9676928, -26.1126010, -52.7207847, -25.8545701]},
  {v: 162, n: "Itaperuçu", s: "Itaperucu", b: [-49.6076608, -25.2653640, -49.3190815, -24.9576166]},
  {v: 163, n: "Itaúna do Sul", s: "Itauna_do_Sul", b: [-52.9682064, -22.7835196, -52.8137360, -22.6763742]},
  {v: 164, n: "Ivaí", s: "Ivai", b: [-51.0202355, -25.1628816, -50.6972403, -24.8276468]},
  {v: 165, n: "Ivaiporã", s: "Ivaipora", b: [-51.7786832, -24.4062841, -51.4579591, -24.1547174]},
  {v: 166, n: "Ivaté", s: "Ivate", b: [-53.5593587, -23.5667933, -53.3283869, -23.1849973]},
  {v: 167, n: "Ivatuba", s: "Ivatuba", b: [-52.2717737, -23.6573650, -52.0899103, -23.5265079]},
  {v: 168, n: "Jaboti", s: "Jaboti", b: [-50.1784039, -23.7931986, -49.9962994, -23.6451403]},
  {v: 169, n: "Jacarezinho", s: "Jacarezinho", b: [-50.1417852, -23.3403738, -49.8065266, -22.9524968]},
  {v: 170, n: "Jaguapitã", s: "Jaguapita", b: [-51.7550652, -23.2152353, -51.3933575, -22.8847955]},
  {v: 171, n: "Jaguariaíva", s: "Jaguariaiva", b: [-49.9877646, -24.6165527, -49.4526622, -24.0630213]},
  {v: 172, n: "Jandaia do Sul", s: "Jandaia_do_Sul", b: [-51.8012397, -23.7063600, -51.5986355, -23.5475390]},
  {v: 173, n: "Janiópolis", s: "Janiopolis", b: [-52.8878950, -24.3195284, -52.6987779, -23.9868215]},
  {v: 174, n: "Japira", s: "Japira", b: [-50.2462070, -23.8595307, -50.0740139, -23.5624760]},
  {v: 175, n: "Japurá", s: "Japura", b: [-52.6220337, -23.5104972, -52.4625225, -23.3636588]},
  {v: 176, n: "Jardim Alegre", s: "Jardim_Alegre", b: [-51.9621583, -24.3291287, -51.5364002, -24.0898719]},
  {v: 177, n: "Jardim Olinda", s: "Jardim_Olinda", b: [-52.1543362, -22.6437894, -52.0017091, -22.5142952]},
  {v: 178, n: "Jataizinho", s: "Jataizinho", b: [-50.9901639, -23.3525942, -50.8436258, -23.1453441]},
  {v: 179, n: "Jesuítas", s: "Jesuitas", b: [-53.4832612, -24.5443976, -53.3388878, -24.2801807]},
  {v: 180, n: "Joaquim Távora", s: "Joaquim_Tavora", b: [-50.0289353, -23.5737621, -49.8102216, -23.3032834]},
  {v: 181, n: "Jundiaí do Sul", s: "Jundiai_do_Sul", b: [-50.3012224, -23.5862685, -50.1126941, -23.3524858]},
  {v: 182, n: "Juranda", s: "Juranda", b: [-52.9772066, -24.5165643, -52.6994324, -24.2955982]},
  {v: 183, n: "Jussara", s: "Jussara", b: [-52.5499718, -23.7782133, -52.3281937, -23.5336153]},
  {v: 184, n: "Kaloré", s: "Kalore", b: [-51.7978976, -23.9479839, -51.5844105, -23.7711655]},
  {v: 185, n: "Lapa", s: "Lapa", b: [-50.2414321, -26.0603921, -49.5166035, -25.5420909]},
  {v: 186, n: "Laranjal", s: "Laranjal", b: [-52.6649131, -25.0524113, -52.3677794, -24.7321188]},
  {v: 187, n: "Laranjeiras do Sul", s: "Laranjeiras_do_Sul", b: [-52.5677626, -25.5065241, -52.2439427, -25.1123909]},
  {v: 188, n: "Leópolis", s: "Leopolis", b: [-50.8446705, -23.1431212, -50.6070840, -22.8934775]},
  {v: 189, n: "Lidianópolis", s: "Lidianopolis", b: [-51.7140710, -24.1534662, -51.5447318, -23.9918284]},
  {v: 190, n: "Lindoeste", s: "Lindoeste", b: [-53.6669645, -25.3536649, -53.4194891, -25.1410483]},
  {v: 191, n: "Loanda", s: "Loanda", b: [-53.2866080, -23.1079337, -52.8678333, -22.8341429]},
  {v: 192, n: "Lobato", s: "Lobato", b: [-52.1052344, -23.0831775, -51.8899932, -22.8746780]},
  {v: 193, n: "Londrina", s: "Londrina", b: [-51.3232639, -23.7819415, -50.8742503, -23.1701548]},
  {v: 194, n: "Luiziana", s: "Luiziana", b: [-52.5215319, -24.5387124, -52.0921792, -24.1519818]},
  {v: 195, n: "Lunardelli", s: "Lunardelli", b: [-51.8980410, -24.1724329, -51.6677456, -23.9740343]},
  {v: 196, n: "Lupionópolis", s: "Lupionopolis", b: [-51.7281798, -22.8327714, -51.6255726, -22.6543411]},
  {v: 197, n: "Mallet", s: "Mallet", b: [-51.0425697, -26.0542558, -50.6555133, -25.6829220]},
  {v: 198, n: "Mamborê", s: "Mambore", b: [-52.7810364, -24.5310264, -52.4239913, -24.1692931]},
  {v: 199, n: "Mandaguaçu", s: "Mandaguacu", b: [-52.1804037, -23.4199016, -51.9548721, -23.1527781]},
  {v: 200, n: "Mandaguari", s: "Mandaguari", b: [-51.8389557, -23.6505616, -51.6041584, -23.3276391]},
  {v: 201, n: "Mandirituba", s: "Mandirituba", b: [-49.4508093, -25.9591608, -49.2031958, -25.6712605]},
  {v: 202, n: "Manfrinópolis", s: "Manfrinopolis", b: [-53.4971076, -26.1937095, -53.2401317, -26.0137494]},
  {v: 203, n: "Mangueirinha", s: "Mangueirinha", b: [-52.3887730, -26.3279096, -52.0756960, -25.7446394]},
  {v: 204, n: "Manoel Ribas", s: "Manoel_Ribas", b: [-51.8490270, -24.6060534, -51.4484897, -24.3841647]},
  {v: 205, n: "Marechal Cândido Rondon", s: "Marechal_Candido_Rondon", b: [-54.3381051, -24.7687558, -53.9832541, -24.4083338]},
  {v: 206, n: "Maria Helena", s: "Maria_Helena", b: [-53.3537630, -23.7301466, -53.1143878, -23.4519231]},
  {v: 207, n: "Marialva", s: "Marialva", b: [-52.0637257, -23.6795068, -51.7076749, -23.3132687]},
  {v: 208, n: "Marilândia do Sul", s: "Marilandia_do_Sul", b: [-51.4440501, -23.9015447, -51.1438376, -23.5837936]},
  {v: 209, n: "Marilena", s: "Marilena", b: [-53.1298795, -22.8571706, -52.9910162, -22.6199296]},
  {v: 210, n: "Mariluz", s: "Mariluz", b: [-53.3305593, -24.2004424, -53.1094084, -23.9100165]},
  {v: 211, n: "Maringá", s: "Maringa", b: [-52.1020868, -23.5603336, -51.8338065, -23.2519787]},
  {v: 212, n: "Mariópolis", s: "Mariopolis", b: [-52.7028522, -26.4180624, -52.4895422, -26.2336806]},
  {v: 213, n: "Maripá", s: "Maripa", b: [-53.9126990, -24.5795874, -53.7128525, -24.3675358]},
  {v: 214, n: "Marmeleiro", s: "Marmeleiro", b: [-53.1922937, -26.3940221, -52.9825431, -26.0969660]},
  {v: 215, n: "Marquinho", s: "Marquinho", b: [-52.4228336, -25.2588077, -52.0717816, -24.9746735]},
  {v: 216, n: "Marumbi", s: "Marumbi", b: [-51.7868294, -23.8428659, -51.5589316, -23.6648601]},
  {v: 217, n: "Matelândia", s: "Matelandia", b: [-54.0229494, -25.5970950, -53.7722402, -25.0699378]},
  {v: 218, n: "Matinhos", s: "Matinhos", b: [-48.6402670, -25.8552282, -48.3618069, -25.6941543]},
  {v: 219, n: "Mato Rico", s: "Mato_Rico", b: [-52.3967002, -24.7990004, -52.0666651, -24.5937264]},
  {v: 220, n: "Mauá da Serra", s: "Maua_da_Serra", b: [-51.2791264, -23.9950260, -51.0778005, -23.8375334]},
  {v: 221, n: "Medianeira", s: "Medianeira", b: [-54.2058919, -25.3683495, -53.9905410, -25.1626982]},
  {v: 222, n: "Mercedes", s: "Mercedes", b: [-54.2976308, -24.4984614, -54.0881712, -24.3691984]},
  {v: 223, n: "Mirador", s: "Mirador", b: [-52.8649879, -23.2982124, -52.6478328, -23.1064832]},
  {v: 224, n: "Miraselva", s: "Miraselva", b: [-51.5353176, -23.0687257, -51.4341802, -22.9127791]},
  {v: 225, n: "Missal", s: "Missal", b: [-54.4143253, -25.1988904, -54.0960987, -25.0142738]},
  {v: 226, n: "Moreira Sales", s: "Moreira_Sales", b: [-53.1339441, -24.1194663, -52.8517742, -23.9256675]},
  {v: 227, n: "Morretes", s: "Morretes", b: [-48.9798974, -25.7284976, -48.6784023, -25.2882590]},
  {v: 228, n: "Munhoz de Melo", s: "Munhoz_de_Melo", b: [-51.7999394, -23.2261462, -51.6701533, -23.0371586]},
  {v: 229, n: "Nossa Senhora das Graças", s: "Nossa_Senhora_das_Gracas", b: [-51.8754326, -23.0108961, -51.7126003, -22.8278690]},
  {v: 230, n: "Nova Aliança do Ivaí", s: "Nova_Alianca_do_Ivai", b: [-52.7030664, -23.2333116, -52.5446918, -23.1072143]},
  {v: 231, n: "Nova América da Colina", s: "Nova_America_da_Colina", b: [-50.7694245, -23.4221187, -50.6270887, -23.2488999]},
  {v: 232, n: "Nova Aurora", s: "Nova_Aurora", b: [-53.4497645, -24.6546772, -53.1499572, -24.3270071]},
  {v: 233, n: "Nova Cantu", s: "Nova_Cantu", b: [-52.7155308, -24.7862830, -52.4126386, -24.4764732]},
  {v: 234, n: "Nova Esperança", s: "Nova_Esperanca", b: [-52.4227491, -23.3021775, -52.0965778, -23.0243447]},
  {v: 235, n: "Nova Esperança do Sudoeste", s: "Nova_Esperanca_do_Sudoeste", b: [-53.3657944, -26.0004130, -53.1653276, -25.7788959]},
  {v: 236, n: "Nova Fátima", s: "Nova_Fatima", b: [-50.6667630, -23.4961703, -50.4098086, -23.3236253]},
  {v: 237, n: "Nova Laranjeiras", s: "Nova_Laranjeiras", b: [-52.8454136, -25.4908509, -52.3892559, -24.9612317]},
  {v: 238, n: "Nova Londrina", s: "Nova_Londrina", b: [-53.0475055, -22.9050352, -52.8469904, -22.5967950]},
  {v: 239, n: "Nova Olímpia", s: "Nova_Olimpia", b: [-53.1214621, -23.5053913, -53.0213489, -23.3410580]},
  {v: 240, n: "Nova Prata do Iguaçu", s: "Nova_Prata_do_Iguacu", b: [-53.5073765, -25.6983303, -53.2522903, -25.4745378]},
  {v: 241, n: "Nova Santa Bárbara", s: "Nova_Santa_Barbara", b: [-50.8597317, -23.6328213, -50.6380952, -23.5497739]},
  {v: 242, n: "Nova Santa Rosa", s: "Nova_Santa_Rosa", b: [-54.1259574, -24.5295279, -53.8521673, -24.3678247]},
  {v: 243, n: "Nova Tebas", s: "Nova_Tebas", b: [-52.0540055, -24.6226566, -51.8228337, -24.2408535]},
  {v: 244, n: "Novo Itacolomi", s: "Novo_Itacolomi", b: [-51.5989807, -23.8747881, -51.4696809, -23.6895925]},
  {v: 245, n: "Ortigueira", s: "Ortigueira", b: [-51.3765402, -24.4158058, -50.6750949, -23.7936018]},
  {v: 246, n: "Ourizona", s: "Ourizona", b: [-52.3266659, -23.5753457, -52.1420609, -23.3473542]},
  {v: 247, n: "Ouro Verde do Oeste", s: "Ouro_Verde_do_Oeste", b: [-54.0652474, -24.8866438, -53.7814130, -24.7104592]},
  {v: 248, n: "Paiçandu", s: "Paicandu", b: [-52.2294676, -23.5249643, -52.0028315, -23.3980066]},
  {v: 249, n: "Palmas", s: "Palmas", b: [-52.1800759, -26.6013625, -51.5088896, -26.2413173]},
  {v: 250, n: "Palmeira", s: "Palmeira", b: [-50.3610153, -25.6539642, -49.7383926, -25.2488840]},
  {v: 251, n: "Palmital", s: "Palmital", b: [-52.4560687, -25.0772930, -52.0261781, -24.7011918]},
  {v: 252, n: "Palotina", s: "Palotina", b: [-53.9685747, -24.4694819, -53.6613064, -24.1177814]},
  {v: 253, n: "Paraíso do Norte", s: "Paraiso_do_Norte", b: [-52.7657045, -23.3341586, -52.5448817, -23.1771952]},
  {v: 254, n: "Paranacity", s: "Paranacity", b: [-52.2591582, -22.9560046, -52.0506818, -22.7097505]},
  {v: 255, n: "Paranaguá", s: "Paranagua", b: [-48.7061148, -25.7361226, -48.2749121, -25.3729663]},
  {v: 256, n: "Paranapoema", s: "Paranapoema", b: [-52.1874937, -22.7323006, -51.9949045, -22.5672334]},
  {v: 257, n: "Paranavaí", s: "Paranavai", b: [-52.7515956, -23.1418051, -52.3449799, -22.6048487]},
  {v: 258, n: "Pato Bragado", s: "Pato_Bragado", b: [-54.3288817, -24.6996172, -54.1689028, -24.5784553]},
  {v: 259, n: "Pato Branco", s: "Pato_Branco", b: [-52.8151541, -26.3098377, -52.5284536, -25.9942923]},
  {v: 260, n: "Paula Freitas", s: "Paula_Freitas", b: [-50.9954505, -26.2913321, -50.6949521, -26.0563826]},
  {v: 261, n: "Paulo Frontin", s: "Paulo_Frontin", b: [-50.9023036, -26.1831703, -50.6187905, -25.9650331]},
  {v: 262, n: "Peabiru", s: "Peabiru", b: [-52.5115699, -24.0582553, -52.1129484, -23.8057119]},
  {v: 263, n: "Perobal", s: "Perobal", b: [-53.5335259, -24.0934203, -53.2303372, -23.8211263]},
  {v: 264, n: "Pérola", s: "Perola", b: [-53.7919172, -23.9542375, -53.6168342, -23.7076848]},
  {v: 265, n: "Pérola d'Oeste", s: "Perola_d_Oeste", b: [-53.8519691, -25.9308770, -53.5943762, -25.7604048]},
  {v: 266, n: "Piên", s: "Pien", b: [-49.5536664, -26.1886693, -49.3452687, -25.9440627]},
  {v: 267, n: "Pinhais", s: "Pinhais", b: [-49.2054817, -25.4739360, -49.1019079, -25.3760580]},
  {v: 268, n: "Pinhal de São Bento", s: "Pinhal_de_Sao_Bento", b: [-53.5757848, -26.0673508, -53.3628361, -25.9574044]},
  {v: 269, n: "Pinhalão", s: "Pinhalao", b: [-50.1643535, -23.9940957, -49.9616890, -23.7363210]},
  {v: 270, n: "Pinhão", s: "Pinhao", b: [-52.0318395, -26.0132032, -51.2990722, -25.5858749]},
  {v: 271, n: "Piraí do Sul", s: "Pirai_do_Sul", b: [-50.2119726, -24.6487798, -49.5654230, -24.2374511]},
  {v: 272, n: "Piraquara", s: "Piraquara", b: [-49.1776357, -25.5521010, -48.9389814, -25.3844251]},
  {v: 273, n: "Pitanga", s: "Pitanga", b: [-52.1219726, -24.9031329, -51.4483521, -24.4461676]},
  {v: 274, n: "Pitangueiras", s: "Pitangueiras", b: [-51.6250913, -23.2906487, -51.5175987, -23.1257767]},
  {v: 275, n: "Planaltina do Paraná", s: "Planaltina_do_Parana", b: [-53.0381767, -23.2434469, -52.7859188, -22.9388190]},
  {v: 276, n: "Planalto", s: "Planalto", b: [-53.8814928, -25.8218567, -53.5644360, -25.6388926]},
  {v: 277, n: "Ponta Grossa", s: "Ponta_Grossa", b: [-50.4586449, -25.3885717, -49.6781556, -24.8900101]},
  {v: 278, n: "Pontal do Paraná", s: "Pontal_do_Parana", b: [-48.5926302, -25.7549995, -48.3445337, -25.5414501]},
  {v: 279, n: "Porecatu", s: "Porecatu", b: [-51.5210930, -22.8390087, -51.3054226, -22.6500842]},
  {v: 280, n: "Porto Amazonas", s: "Porto_Amazonas", b: [-49.9945258, -25.6132594, -49.7645963, -25.4414749]},
  {v: 281, n: "Porto Barreiro", s: "Porto_Barreiro", b: [-52.5306826, -25.7032962, -52.2536618, -25.4782884]},
  {v: 282, n: "Porto Rico", s: "Porto_Rico", b: [-53.4124066, -22.9371792, -53.2338126, -22.7314709]},
  {v: 283, n: "Porto Vitória", s: "Porto_Vitoria", b: [-51.2949279, -26.3535052, -51.1217574, -26.1283031]},
  {v: 284, n: "Prado Ferreira", s: "Prado_Ferreira", b: [-51.4940788, -23.0956467, -51.3096705, -22.9593016]},
  {v: 285, n: "Pranchita", s: "Pranchita", b: [-53.8448524, -26.0470766, -53.5436267, -25.8990204]},
  {v: 286, n: "Presidente Castelo Branco", s: "Presidente_Castelo_Branco", b: [-52.2460298, -23.3519797, -52.0531749, -23.1757810]},
  {v: 287, n: "Primeiro de Maio", s: "Primeiro_de_Maio", b: [-51.1860769, -22.9726928, -50.9288838, -22.7368064]},
  {v: 288, n: "Prudentópolis", s: "Prudentopolis", b: [-51.4127244, -25.5234619, -50.7785182, -24.7508099]},
  {v: 289, n: "Quarto Centenário", s: "Quarto_Centenario", b: [-53.2917378, -24.4094408, -53.0063915, -24.2223157]},
  {v: 290, n: "Quatiguá", s: "Quatigua", b: [-50.0411628, -23.6106038, -49.8432012, -23.5031485]},
  {v: 291, n: "Quatro Barras", s: "Quatro_Barras", b: [-49.1258535, -25.4460757, -48.8971786, -25.3006919]},
  {v: 292, n: "Quatro Pontes", s: "Quatro_Pontes", b: [-54.0276907, -24.6664406, -53.9155955, -24.4806163]},
  {v: 293, n: "Quedas do Iguaçu", s: "Quedas_do_Iguacu", b: [-53.1545724, -25.6160026, -52.7630741, -25.2764732]},
  {v: 294, n: "Querência do Norte", s: "Querencia_do_Norte", b: [-53.7169077, -23.3079547, -53.3156338, -22.8118696]},
  {v: 295, n: "Quinta do Sol", s: "Quinta_do_Sol", b: [-52.2701281, -23.9483552, -52.0318537, -23.7035228]},
  {v: 296, n: "Quitandinha", s: "Quitandinha", b: [-49.6826381, -26.0594257, -49.3584014, -25.7815707]},
  {v: 297, n: "Ramilândia", s: "Ramilandia", b: [-54.1965185, -25.1778604, -53.9754869, -25.0167021]},
  {v: 298, n: "Rancho Alegre", s: "Rancho_Alegre", b: [-50.9954073, -23.1510990, -50.8391586, -22.9767535]},
  {v: 299, n: "Rancho Alegre D'Oeste", s: "Rancho_Alegre_D_Oeste", b: [-53.0804169, -24.4079683, -52.8613864, -24.1363990]},
  {v: 300, n: "Realeza", s: "Realeza", b: [-53.6409626, -25.8378009, -53.4614356, -25.5045322]},
  {v: 301, n: "Rebouças", s: "Reboucas", b: [-50.7928363, -25.7895251, -50.4535980, -25.5474655]},
  {v: 302, n: "Renascença", s: "Renascenca", b: [-53.0701801, -26.3721685, -52.8095269, -26.0688172]},
  {v: 303, n: "Reserva", s: "Reserva", b: [-51.1991752, -24.8665549, -50.7177517, -24.3213870]},
  {v: 304, n: "Reserva do Iguaçu", s: "Reserva_do_Iguacu", b: [-52.1705833, -26.0287465, -51.7934402, -25.7179737]},
  {v: 305, n: "Ribeirão Claro", s: "Ribeirao_Claro", b: [-49.8938132, -23.4433504, -49.6195952, -23.0858938]},
  {v: 306, n: "Ribeirão do Pinhal", s: "Ribeirao_do_Pinhal", b: [-50.5090617, -23.6009151, -50.2961443, -23.2467037]},
  {v: 307, n: "Rio Azul", s: "Rio_Azul", b: [-51.0090573, -25.8803067, -50.5966097, -25.5827985]},
  {v: 308, n: "Rio Bom", s: "Rio_Bom", b: [-51.5162120, -23.8854276, -51.3462912, -23.7068161]},
  {v: 309, n: "Rio Bonito do Iguaçu", s: "Rio_Bonito_do_Iguacu", b: [-52.7902752, -25.7008675, -52.4097650, -25.4165065]},
  {v: 310, n: "Rio Branco do Ivaí", s: "Rio_Branco_do_Ivai", b: [-51.4910849, -24.4410372, -51.1671801, -24.2460140]},
  {v: 311, n: "Rio Branco do Sul", s: "Rio_Branco_do_Sul", b: [-49.5820744, -25.2365984, -49.0582903, -24.8738534]},
  {v: 312, n: "Rio Negro", s: "Rio_Negro", b: [-49.9426144, -26.2393530, -49.4844891, -25.9409624]},
  {v: 313, n: "Rolândia", s: "Rolandia", b: [-51.5431200, -23.3968772, -51.2879163, -23.1651784]},
  {v: 314, n: "Roncador", s: "Roncador", b: [-52.5195290, -24.7318037, -52.0115466, -24.4121404]},
  {v: 315, n: "Rondon", s: "Rondon", b: [-52.9886726, -23.6219158, -52.6359834, -23.3090020]},
  {v: 316, n: "Rosário do Ivaí", s: "Rosario_do_Ivai", b: [-51.3523811, -24.4701073, -51.0759277, -24.1568977]},
  {v: 317, n: "Sabáudia", s: "Sabaudia", b: [-51.6922062, -23.4362806, -51.4951774, -23.2606414]},
  {v: 318, n: "Salgado Filho", s: "Salgado_Filho", b: [-53.5478641, -26.2154623, -53.2964822, -26.0501076]},
  {v: 319, n: "Salto do Itararé", s: "Salto_do_Itarare", b: [-49.8330976, -23.7203598, -49.5967438, -23.5213026]},
  {v: 320, n: "Salto do Lontra", s: "Salto_do_Lontra", b: [-53.3955992, -25.8826711, -53.1373097, -25.6657866]},
  {v: 321, n: "Santa Amélia", s: "Santa_Amelia", b: [-50.4787724, -23.3000875, -50.3022439, -23.2064396]},
  {v: 322, n: "Santa Cecília do Pavão", s: "Santa_Cecilia_do_Pavao", b: [-50.8863373, -23.5875702, -50.6953480, -23.4845846]},
  {v: 323, n: "Santa Cruz de Monte Castelo", s: "Santa_Cruz_de_Monte_Castelo", b: [-53.5174073, -23.2530227, -53.2274863, -22.9096205]},
  {v: 324, n: "Santa Fé", s: "Santa_Fe", b: [-51.9170333, -23.1774622, -51.7473770, -22.9433617]},
  {v: 325, n: "Santa Helena", s: "Santa_Helena", b: [-54.4573756, -25.0432734, -54.1433309, -24.6931647]},
  {v: 326, n: "Santa Inês", s: "Santa_Ines", b: [-51.9602411, -22.8381783, -51.8532234, -22.5962681]},
  {v: 327, n: "Santa Isabel do Ivaí", s: "Santa_Isabel_do_Ivai", b: [-53.3522515, -23.2488635, -53.1281187, -22.9710511]},
  {v: 328, n: "Santa Izabel do Oeste", s: "Santa_Izabel_do_Oeste", b: [-53.5129236, -25.9296543, -53.3238085, -25.6262009]},
  {v: 329, n: "Santa Lúcia", s: "Santa_Lucia", b: [-53.6289235, -25.4446032, -53.4725968, -25.3309878]},
  {v: 330, n: "Santa Maria do Oeste", s: "Santa_Maria_do_Oeste", b: [-52.1543286, -25.0551311, -51.6560720, -24.7507856]},
  {v: 331, n: "Santa Mariana", s: "Santa_Mariana", b: [-50.6392967, -23.2091957, -50.4349669, -22.9019445]},
  {v: 332, n: "Santa Mônica", s: "Santa_Monica", b: [-53.2108013, -23.2463015, -53.0194322, -23.0406613]},
  {v: 333, n: "Santa Tereza do Oeste", s: "Santa_Tereza_do_Oeste", b: [-53.7345389, -25.1739241, -53.5015952, -24.8696860]},
  {v: 334, n: "Santa Terezinha de Itaipu", s: "Santa_Terezinha_de_Itaipu", b: [-54.5093448, -25.5546693, -54.3249092, -25.3225309]},
  {v: 335, n: "Santana do Itararé", s: "Santana_do_Itarare", b: [-49.7691841, -23.8488639, -49.5464334, -23.6501161]},
  {v: 336, n: "Santo Antônio da Platina", s: "Santo_Antonio_da_Platina", b: [-50.2448244, -23.4546503, -49.9231069, -23.1205597]},
  {v: 337, n: "Santo Antônio do Caiuá", s: "Santo_Antonio_do_Caiua", b: [-52.4249300, -22.7792678, -52.2728254, -22.6081298]},
  {v: 338, n: "Santo Antônio do Paraíso", s: "Santo_Antonio_do_Paraiso", b: [-50.6936590, -23.7139871, -50.5611692, -23.4501937]},
  {v: 339, n: "Santo Antônio do Sudoeste", s: "Santo_Antonio_do_Sudoeste", b: [-53.7451237, -26.1785551, -53.5101393, -25.9521229]},
  {v: 340, n: "Santo Inácio", s: "Santo_Inacio", b: [-51.8707811, -22.8330155, -51.7155755, -22.6121269]},
  {v: 341, n: "São Carlos do Ivaí", s: "Sao_Carlos_do_Ivai", b: [-52.5814500, -23.4717028, -52.4187004, -23.2640741]},
  {v: 342, n: "São Jerônimo da Serra", s: "Sao_Jeronimo_da_Serra", b: [-50.9553545, -23.8966939, -50.5444967, -23.5177407]},
  {v: 343, n: "São João", s: "Sao_Joao", b: [-52.9465520, -25.9194143, -52.6714509, -25.5641474]},
  {v: 344, n: "São João do Caiuá", s: "Sao_Joao_do_Caiua", b: [-52.4249936, -22.9342668, -52.2266608, -22.7263522]},
  {v: 345, n: "São João do Ivaí", s: "Sao_Joao_do_Ivai", b: [-51.9700096, -24.1051462, -51.6739321, -23.8988006]},
  {v: 346, n: "São João do Triunfo", s: "Sao_Joao_do_Triunfo", b: [-50.4920000, -25.8431845, -50.0840385, -25.5257753]},
  {v: 347, n: "São Jorge d'Oeste", s: "Sao_Jorge_d_Oeste", b: [-53.1179529, -25.7892933, -52.8109448, -25.5325340]},
  {v: 348, n: "São Jorge do Ivaí", s: "Sao_Jorge_do_Ivai", b: [-52.4239737, -23.5596387, -52.1770145, -23.3121307]},
  {v: 349, n: "São Jorge do Patrocínio", s: "Sao_Jorge_do_Patrocinio", b: [-54.0849703, -23.8234002, -53.7566805, -23.6262490]},
  {v: 350, n: "São José da Boa Vista", s: "Sao_Jose_da_Boa_Vista", b: [-49.7973528, -24.0847443, -49.5345057, -23.8242798]},
  {v: 351, n: "São José das Palmeiras", s: "Sao_Jose_das_Palmeiras", b: [-54.2166219, -24.8806790, -54.0307454, -24.7529205]},
  {v: 352, n: "São José dos Pinhais", s: "Sao_Jose_dos_Pinhais", b: [-49.2775776, -25.8339785, -48.8405611, -25.4603848]},
  {v: 353, n: "São Manoel do Paraná", s: "Sao_Manoel_do_Parana", b: [-52.6716552, -23.4422673, -52.5368158, -23.3151395]},
  {v: 354, n: "São Mateus do Sul", s: "Sao_Mateus_do_Sul", b: [-50.6801603, -26.1372799, -50.2124669, -25.7179939]},
  {v: 355, n: "São Miguel do Iguaçu", s: "Sao_Miguel_do_Iguacu", b: [-54.4019125, -25.5995636, -54.1049881, -25.1972143]},
  {v: 356, n: "São Pedro do Iguaçu", s: "Sao_Pedro_do_Iguacu", b: [-54.0681167, -25.0015746, -53.6723915, -24.7728653]},
  {v: 357, n: "São Pedro do Ivaí", s: "Sao_Pedro_do_Ivai", b: [-52.0105718, -23.9358321, -51.7325304, -23.7221189]},
  {v: 358, n: "São Pedro do Paraná", s: "Sao_Pedro_do_Parana", b: [-53.2905665, -22.8981623, -53.0970509, -22.6501241]},
  {v: 359, n: "São Sebastião da Amoreira", s: "Sao_Sebastiao_da_Amoreira", b: [-50.8079296, -23.5587687, -50.6224863, -23.3453573]},
  {v: 360, n: "São Tomé", s: "Sao_Tome", b: [-52.6737456, -23.5969322, -52.3881868, -23.4508819]},
  {v: 361, n: "Sapopema", s: "Sapopema", b: [-50.8060366, -24.0320916, -50.4163456, -23.7334592]},
  {v: 362, n: "Sarandi", s: "Sarandi", b: [-51.9306571, -23.5629817, -51.7952283, -23.3903574]},
  {v: 363, n: "Saudade do Iguaçu", s: "Saudade_do_Iguacu", b: [-52.6793378, -25.8033201, -52.5376981, -25.6062829]},
  {v: 364, n: "Sengés", s: "Senges", b: [-49.6358075, -24.6142802, -49.1986785, -23.9142336]},
  {v: 365, n: "Serranópolis do Iguaçu", s: "Serranopolis_do_Iguacu", b: [-54.1561046, -25.6215796, -53.8891355, -25.3342516]},
  {v: 366, n: "Sertaneja", s: "Sertaneja", b: [-51.0097210, -23.1231588, -50.7688189, -22.7801003]},
  {v: 367, n: "Sertanópolis", s: "Sertanopolis", b: [-51.1725280, -23.2028715, -50.9392680, -22.9302404]},
  {v: 368, n: "Siqueira Campos", s: "Siqueira_Campos", b: [-49.9106381, -23.7676205, -49.6488514, -23.5443176]},
  {v: 369, n: "Sulina", s: "Sulina", b: [-52.7852167, -25.7674357, -52.6139930, -25.5680298]},
  {v: 370, n: "Tamarana", s: "Tamarana", b: [-51.1924271, -23.9315150, -50.8735761, -23.7005486]},
  {v: 371, n: "Tamboara", s: "Tamboara", b: [-52.5489431, -23.2698295, -52.4185196, -23.1285112]},
  {v: 372, n: "Tapejara", s: "Tapejara", b: [-53.0501688, -23.8097422, -52.6940174, -23.4740097]},
  {v: 373, n: "Tapira", s: "Tapira", b: [-53.2360880, -23.4843963, -52.9947094, -23.1920687]},
  {v: 374, n: "Teixeira Soares", s: "Teixeira_Soares", b: [-50.5779985, -25.5331301, -50.2580069, -25.0889155]},
  {v: 375, n: "Telêmaco Borba", s: "Telemaco_Borba", b: [-50.7433969, -24.4732022, -50.2668338, -24.0343883]},
  {v: 376, n: "Terra Boa", s: "Terra_Boa", b: [-52.5209170, -23.8398585, -52.2578426, -23.5498307]},
  {v: 377, n: "Terra Rica", s: "Terra_Rica", b: [-52.8513572, -22.8752830, -52.5358105, -22.5639332]},
  {v: 378, n: "Terra Roxa", s: "Terra_Roxa", b: [-54.1792916, -24.3986808, -53.9566069, -23.9794057]},
  {v: 379, n: "Tibagi", s: "Tibagi", b: [-50.8789558, -25.0103477, -50.0840027, -24.3602399]},
  {v: 380, n: "Tijucas do Sul", s: "Tijucas_do_Sul", b: [-49.3076423, -26.0332704, -48.9483619, -25.7375067]},
  {v: 381, n: "Toledo", s: "Toledo", b: [-54.0446095, -24.9443268, -53.5331305, -24.4509740]},
  {v: 382, n: "Tomazina", s: "Tomazina", b: [-50.0963365, -23.9067755, -49.8280913, -23.5350897]},
  {v: 383, n: "Três Barras do Paraná", s: "Tres_Barras_do_Parana", b: [-53.3737375, -25.5938848, -53.0787800, -25.3001805]},
  {v: 384, n: "Tunas do Paraná", s: "Tunas_do_Parana", b: [-49.1294025, -25.0541839, -48.6485608, -24.8250434]},
  {v: 385, n: "Tuneiras do Oeste", s: "Tuneiras_do_Oeste", b: [-53.0291829, -24.0318852, -52.6822047, -23.6871779]},
  {v: 386, n: "Tupãssi", s: "Tupassi", b: [-53.6031509, -24.7498412, -53.4138693, -24.5289117]},
  {v: 387, n: "Turvo", s: "Turvo", b: [-51.7876761, -25.1791767, -51.2901070, -24.7527957]},
  {v: 388, n: "Ubiratã", s: "Ubirata", b: [-53.1845115, -24.6759798, -52.8711594, -24.3448366]},
  {v: 389, n: "Umuarama", s: "Umuarama", b: [-53.6678952, -23.9671597, -53.1644055, -23.4467584]},
  {v: 390, n: "União da Vitória", s: "Uniao_da_Vitoria", b: [-51.2870990, -26.3038261, -50.8905720, -25.9357706]},
  {v: 391, n: "Uniflor", s: "Uniflor", b: [-52.1926355, -23.1166085, -52.0154350, -23.0171302]},
  {v: 392, n: "Uraí", s: "Urai", b: [-50.9065517, -23.3071715, -50.7261644, -23.1078048]},
  {v: 393, n: "Ventania", s: "Ventania", b: [-50.3663995, -24.4327470, -50.0923986, -23.9522555]},
  {v: 394, n: "Vera Cruz do Oeste", s: "Vera_Cruz_do_Oeste", b: [-54.0471057, -25.1046893, -53.8060063, -24.8875026]},
  {v: 395, n: "Verê", s: "Vere", b: [-53.0957513, -25.9538605, -52.8407590, -25.7427309]},
  {v: 396, n: "Virmond", s: "Virmond", b: [-52.3097812, -25.5793431, -52.1618609, -25.2520649]},
  {v: 397, n: "Vitorino", s: "Vitorino", b: [-52.9447901, -26.3630411, -52.6582438, -26.1453048]},
  {v: 398, n: "Wenceslau Braz", s: "Wenceslau_Braz", b: [-49.9256357, -24.0085921, -49.6705788, -23.7315345]},
  {v: 399, n: "Xambrê", s: "Xambre", b: [-53.7503273, -23.8500627, -53.4522211, -23.6495437]}
];

print('Total de municipios:', MUNICIPIOS.length,
      '| lote:', LOTE_INICIO, 'a', Math.min(LOTE_FIM, MUNICIPIOS.length));

// ---------------- EXPORTS ----------------
function pad3(v) {
  return ('000' + v).slice(-3);
}

var iniciadas = 0;
MUNICIPIOS.forEach(function (m, i) {
  if (i < LOTE_INICIO || i >= LOTE_FIM) return;

  // mascara: apenas os pixels deste municipio (demais ficam 0/nodata)
  var img = stack.updateMask(mun.eq(m.v));

  var tarefa = Export.image.toDrive({
    image: img,
    description: 'mun_' + pad3(m.v) + '_' + m.s,
    folder: PASTA_DRIVE,
    region: ee.Geometry.Rectangle(m.b, CRS, false),
    crs: CRS,
    crsTransform: CRS_TRANSFORM,
    maxPixels: 1e10,
    fileFormat: 'GeoTIFF'
  });

  if (!tarefa) {
    print('[ERRO] tarefa nao criada para ' + m.n + ' (valor ' + m.v + ')');
    return;
  }
  if (INICIAR_TAREFAS) {
    tarefa.start();
    iniciadas += 1;
  }
  print('[' + (i + 1) + '/' + MUNICIPIOS.length + '] ' + m.n +
        ' (valor ' + m.v + ') -> ' + 'mun_' + pad3(m.v) + '_' + m.s);
});

print('Tarefas disparadas neste lote:', iniciadas,
      '| Para o proximo lote, altere LOTE_INICIO/LOTE_FIM e rode de novo.');
print('Cada GeoTIFF tera', 3 + 2 * N_ANOS, 'bandas (3 regioes +',
      N_ANOS, 'uso +', N_ANOS, 'carbono).');

// Sugestao de lotes (50 por execucao):
//   0-50, 50-100, 100-150, 150-200, 200-250, 250-300, 300-350, 350-399
