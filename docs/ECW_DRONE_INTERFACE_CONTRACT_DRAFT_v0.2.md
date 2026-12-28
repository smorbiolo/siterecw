# SITER ECW -> SITER Drone
## Proposta de contrato local de handoff - versao 0.2

ROADMAP: R3.4 / Roadmap_ID 165
RESPONSAVEL: ECW
REVISORES: Drone e Transversal
CONTRATO_AFETADO: ECW->Drone
ESTADO: RASCUNHO
SINCRONIZACAO: PENDENTE
DATA: 2026-10-12

VERSAO ANTERIOR: v0.1
SHA256_V01: f3c67439a96398d7c24398a00d2f770fd30213ab3bc4228fc23cd66f9fd36fae

PARECERES SOBRE V0.1:
- Drone: AJUSTES SOLICITADOS / AAACIlhe8ek
- Transversal: AJUSTES SOLICITADOS / AAACIlhe8eo

IMPORTANTE: este documento define uma PROPOSTA de interface.
Nao autoriza execucao, integracao, mudanca no projeto Drone,
publicacao, distribuicao ou homologacao.

## 1. Fronteiras e responsabilidades

ECW:
- Recebe ou referencia ECW de origem autorizado.
- Valida formato, metadados e evidencia do CRS.
- Produz GeoTIFF intermediario com CRS incorporado.
- Valida a saida, preserva proveniencia e registra erros.
- Disponibiliza o produto por canal local acordado.

Drone:
- Decide a admissao do GeoTIFF.
- Preserva o original recebido e cria seu proprio item_id.
- Diagnostica o raster, controla lifecycle e prepara COG.
- Prepara e encaminha a unidade de entrega segundo
  os contratos homologados do Drone.

Storage:
- Recebe, valida, persiste, versiona e publica produtos
  conforme seus proprios contratos e controles.

OGC:
- Le produtos publicados no Storage e serve WMS/WMTS.
- Nao realiza conversao ECW nem ETL.

ECW nao altera codigo, estado ou diretorios exclusivos
do Drone. Nao publica diretamente no Storage ou OGC.

ECW e opcional. Sua ausencia nao interrompe
GeoTIFF -> Drone -> Storage -> OGC.

## 2. Interface existente de admissao Drone

Referencia documental/codigo para revisao:
smorbiolo/siterdrone, branch main, R4.2.

Interface observada:
src/admitir_arquivo.py --arquivo <caminho_absoluto.tif>

A implementacao Drone atualmente produz:
- schema siter.drone.admissao.v1;
- item_id proprio;
- copia preservada na entrada controlada;
- integridade por bytes e SHA256.

O diagnostico e a preparacao subsequentes continuam
sob autoridade Drone, incluindo siter.drone.entrega.v1.

O ECW nao substitui esses schemas e nao deve chamar
a interface Drone autonomamente antes de autorizacao.

A operacao de admissao sera acionada pelo processo
ou operador autorizado do projeto Drone, somente
sobre uma entrega ECW marcada como pronta.

## 3. Diretorios e permissoes propostos

Base de staging candidata:
  /srv/siter/work/ecw_staging

Esta base e apenas uma PROPOSTA para uso do volume
de trabalho. Criacao e permissao fisica dependem
de aceite previo do Drone e da governanca.

O ECW NAO criara nem escrevera unilateralmente em:
- /srv/siter/work/entrada
- /srv/siter/work/temporario
- /srv/siter/work/saida
- /srv/siter/work/estado
- /srv/siter/work/swap

O diretorio proposto de staging sera segregado desses
papeis e nao alterara o contrato workspace_local.py.

Permissoes propostas para staging ECW:
- usuario executor: sig, sem sudo/root;
- diretorio raiz do staging: modo 0700;
- diretorio unico por job: modo 0700;
- arquivos intermediarios: modo 0600;
- transferencia para Drone: leitura explicitamente
  permitida pelo canal acordado, sem endpoint publico.

OBSERVACAO: ECW e Drone compartilham a conta sig.
Permissoes Unix, sozinhas, nao asseguram separacao
entre processos com o mesmo UID. Respeitar isolamento
por autoridade, codigo, caminhos e validacoes.

Se a base candidata nao for aprovada, os revisores
indicarao outro caminho no volume medido e autorizado.
Nenhum caminho fisico e implantado por este contrato.

## 4. Protocolo de entrega atomica

Identificar cada job ECW por UUIDv4 independente.

Layout logico proposto na base aprovada:
  jobs/<job_id>/working/
  jobs/<job_id>/ready/
  jobs/<job_id>/failed/

Um job usa caminho exclusivo, criado atomicamente
e nunca reutilizado para outra entrada.

O conversor ecw2tiff v0.1.1 usa File::create, que
pode sobrescrever um caminho preexistente. Portanto:

1. Reservar o diretorio do job por criacao exclusiva.
2. Criar o nome temporario usando O_CREAT|O_EXCL
   e O_NOFOLLOW (ou equivalente seguro).
3. Abrir diretorios por descritores controlados.
   Nao seguir symlinks nem aceitar path traversal.
4. Converter apenas dentro do espaco exclusivo.
5. Conferir integridade, CRS, GeoTransform, dimensoes,
   bandas e ausencia de erro/saida incompleta.
6. Finalizar dados e manifesto; sincronizar conteudo
   e diretorio com fsync quando aplicavel.
7. Tornar visivel a entrega estavel sem sobrescrever,
   por operacao atomica no mesmo filesystem.
8. Publicar READY somente apos o arquivo e manifesto
   estarem completos, estaveis e verificaveis.

Para nomes finais, usar link atomico sem substituicao
ou renameat2(RENAME_NOREPLACE) onde disponivel.
os.replace ou simples teste de existencia seguido
de File::create NAO sao suficientes contra corrida.

A existencia de arquivos temporarios nao equivale
a entrega disponivel.

Um marcador READY, criado atomicamente por ultimo,
indicara a versao do manifesto e seu SHA256.

O Drone devera ler somente a entrega READY e validar
novamente bytes, SHA256 e dados raster na admissao.

Repeticao do mesmo job_id com mesma entrada e hash:
retornar referencia ja concluida, apos conferir
integridade e idempotencia, sem nova sobrescrita.

Mesmo job_id com entrada/hash diferente:
ERROR / COLLISION, sem substituir qualquer artefato.

A semantica READY, transporte e uso do canal de
admissao sao propostas dependentes de aceite Drone.

## 5. Manifesto ECW versionado - proposta

Schema candidato: siter.ecw.handoff.v0.2

Um manifesto e UTF-8 JSON, com campos e tipos:
- schema: string obrigatoria, valor fixo acima;
- contract_version: string obrigatoria, "0.2";
- job_id: string obrigatoria, UUIDv4;
- status: string obrigatoria, SUCCESS ou ERROR;
- created_at_utc: string ISO8601 obrigatoria;
- decoder: object obrigatorio com name, version,
  binary_sha256, args; args e array de strings;
- source: object obrigatorio com ref (string),
  bytes (integer), sha256 (string), ecw_version
  (integer), prj_sha256 e eww_sha256
  (string ou null quando legitimamente ausentes);
- output: object ou null, com ref (string), bytes
  (integer), sha256 (string), width e height
  (integer), bands (integer), dtype (string),
  crs_epsg (integer), geotransform (array de
  seis numeros), bounds (array de quatro numeros);
- source_crs_evidence: object obrigatorio contendo
  prj_epsg, ecw_projection_epsg e datum_text
  (string/integer ou null) e decisao (string);
- validation: object obrigatorio com status
  (PASS/FAIL), checked_at_utc (ISO8601),
  tool_versions (object) e checks (object);
- return_code: integer ou null;
- error_code: string ou null;
- error_message: string ou null;
- parent_job_id: string UUIDv4 ou null em retry.

Campos adicionais nao podem sobrescrever os nomes
ou alterar os tipos fixados sem revisao de schema.

Regras:
- SUCCESS exige output completo, validacao PASS,
  return_code 0, hash correto e READY atomico.
- ERROR exige error_code definido e NAO cria READY.
- source/output.ref sao referencias dentro de
  caminhos permitidos, nunca URLs publicas.
- Manifesto ECW nao e siter.drone.admissao.v1.
- Manifesto ECW nao e siter.drone.entrega.v1.
- Nao existe equivalencia automatica entre job_id,
  item_id Drone, run_id R5.5 e levantamento/versao
  Storage.

A admissao Drone cria seu proprio item_id.
A correlacao job_id -> item_id deve ficar em
registro de proveniencia autorizado, sem ECW
alterar o manifesto de admissao do Drone.

A relacao de proveniencia deve preservar:
ECW original -> GeoTIFF validado -> item_id Drone
-> derivado COG -> unidade de entrega do Drone.

## 6. Georreferenciamento e admissibilidade

Para o dataset de ensaio:
- formato ECW v2;
- PRJ reconhecido como EPSG:31983;
- CRS: SIRGAS 2000 / UTM zona 23S;
- dimensoes: 31648 x 49051;
- bandas: 3;
- resolucao: 0.016215 x -0.016215 metros;
- header ECW Projection: EPSG:31983;
- header ECW Datum textual: WGS84;
- EWW C/F: centro do primeiro pixel.

Precedencia proposta de evidencias:
1. CRS declarado em fonte externa de levantamento
   considerada confiavel e validada pelo projeto.
2. PRJ associado, interpretado pelo GDAL/PROJ e
   confrontado com o CRS esperado.
3. Codigo EPSG explicito no cabecalho ECW, usado
   como verificacao cruzada.
4. Datum textual do cabecalho apenas informativo:
   nao determina sozinho o CRS final.

A divergencia Datum=WGS84 x EPSG:31983 e registrada.
Para este dataset, PRJ e EPSG explicito do ECW
concordam; eventual aceite exige rastreabilidade
da decisao. Outra divergencia real entre codigos
EPSG confiaveis bloqueia a operacao.

Ausencia do PRJ, quando necessario para resolver
o CRS, ou conflito sem origem confiavel:
ERROR / CRS_UNRESOLVED ou CRS_CONFLICT.

EWW com A, D, B, E, C, F:
X0 = C - (A+B)/2
Y0 = F - (D+E)/2

Para o ensaio norte-acima B=D=0.
Rotacao nao nula requer tratamento e teste
especificos; nao aceitar silenciosamente.

Tolerancias CANDIDATAS no dataset EPSG:31983:
- coordenada de canto: ate 0.000001 metro;
- resolucao por pixel: ate 0.0000001 metro;
- dimensoes e numero de bandas: igualdade exata;
- CRS EPSG: igualdade exata;
- sem NoData ou canal faltante nao justificado.

Limites de tolerancia para outros CRSs ou dados
dependem de unidade e precisao e exigem aceite.

Atribuir CRS (sem transformar pixels) nao e
reprojetar. O ECW deve incorporar corretamente o
CRS no GeoTIFF, em etapa futura de R3.5, com
evidencia, sem reprojecao silenciosa.

Validacao independente com GDAL:
- CRS realmente incorporado e reconhecido;
- geotransform, extensao e dimensoes;
- bandas, tipo e raster legivel integralmente;
- hash/tamanho finais;
- consistencia com evidencia original.

GeoTIFF sem CRS ou com conflito nao e entregue.

## 7. Conversao integral e criterios de qualidade

O escopo inicial e conversao integral do ECW v2
representativo, sem recorte ou reducao de escala.

Parametros candidatos:
- ecw2tiff v0.1.1;
- --scale 1;
- --compress none;
- --threads limitado a 2 inicialmente;
- tiles 256 ou 512 conforme medicao e validação.

O sucesso da CLI nao prova qualidade nem
fidelidade. Exigir:
- leitura de todas as linhas, colunas e bandas;
- ausencia de regioes ausentes nao justificadas;
- dimensoes/bandas exatas;
- geotransform e CRS dentro das tolerancias;
- GDAL capaz de ler o TIFF completo;
- evidencias de checksums e amostras distribuidas;
- comparacao com fonte ou decoder independente,
  se disponivel, ou registrar essa limitacao.

Nao aceitar nova perda JPEG por padrao.
Compressao sem perdas pode ser avaliada em R3.5.

Os ensaios regionais R3.2 nao homologam a
conversao integral. Os limites juridicos de R3.3
permanecem aplicaveis.

## 8. Recursos, falhas e retomada

LIMITES CANDIDATOS PARA TESTE, NAO HOMOLOGADOS:
- threads <= 2 por job;
- no maximo um job ECW de conversao simultaneo
  na mesma VM na PoC;
- timeout de conversao de 7200 segundos;
- RAM maxima pretendida de 2048 MiB por processo,
  condicionada a medicao real da VM;
- disco livre antes do inicio >= duas vezes a
  estimativa do output integral + 5 GiB de reserva.

Se o volume nao comportar essa margem, falhar
antes de iniciar. Nao ampliar volume sem medicao.

A medicao de recursos e a coordenacao com execucao
ativa do Drone precedem qualquer job longo.

Job potencialmente superior a cinco minutos:
executar sob screen conforme padrao SITER,
preservando logs e encerramento controlado.

Codigos de erro propostos:
INVALID_INPUT, UNSUPPORTED_ECW_VERSION,
CRS_UNRESOLVED, CRS_CONFLICT,
GEOTRANSFORM_MISMATCH, LIMIT_EXCEEDED,
ENOSPC, TIMEOUT, INTERRUPTED,
DECODE_FAILED, TIFF_INVALID, SHA_MISMATCH,
COLLISION, PARTIAL_OUTPUT, HANDOFF_FAILED,
INTERNAL_ERROR.

Falha:
- guardar diagnostico e identificador sem segredos;
- manter originais inalterados;
- nao criar READY;
- nao admitir output parcial;
- parar processamento e aplicar limpeza segura
  apenas na area ECW do proprio job;
- nunca apagar arquivos do Drone;
- em ENOSPC, suspender retry ate saneamento;
- em timeout/interrupcao, revalidar antes de retry.

Retry candidato: uma tentativa adicional para falha
transitoria, com novo ID de tentativa e parent_job_id.
Nao reutilizar caminho parcial e nao sobrescrever.

Politica de retencao e limpeza sera aceita por Drone
e governanca, sem atingir Storage ou OGC.

## 9. Testes de aceite e isolamento

Antes de permitir integracao real:
- ECW integral de amostra v2;
- GeoTIFF valido com CRS incorporado;
- confronto PRJ/EWW/header e geotransform;
- hash e tamanho final verificaveis;
- saida sem CRS: rejeitada;
- EPSG conflitante: rejeitado;
- Symlink, traversal e destino ocupado: rejeitados;
- duas tentativas concorrentes no mesmo destino:
  uma unica entrega ou falha segura sem sobrescrita;
- crash/timeout/ENOSPC: nenhum READY parcial;
- manifesto incompleto/invalido: nao admitir;
- repeticao de job igual: idempotencia verificavel;
- entrada invalida: status ERROR com evidencias;
- ausencia do modulo ECW: GeoTIFF nativo intacto;
- nenhuma alteracao no codigo/estado Drone sem aceite;
- nenhum acesso direto do ECW ao Storage/OGC.

A admissao deve ser testada por responsavel Drone
em etapa propria. R3.4 nao executa estes testes.

## 10. Rastreabilidade e versoes

Origem:
v0.1 — SHA256:
f3c67439a96398d7c24398a00d2f770fd30213ab3bc4228fc23cd66f9fd36fae

Pareceres da v0.1:
Drone AAACIlhe8ek: AJUSTES SOLICITADOS.
Transversal AAACIlhe8eo: AJUSTES SOLICITADOS.

Referencias:
- Controle SITER, R3.4, Roadmap_ID 165;
- SITER Drone R4.1 contrato funcional v1.0;
- SITER Drone R4.2 admissao (codigo em main);
- SITER Drone R4.5 workspace;
- SITER Drone R4.8 entrega;
- SITER Storage/OGC, contratos proprios.

Revisao do contrato: proposta v0.2.
Revisoes esperada/observada do Controle SITER
so serao reconciliadas com aceite bilateral
registrado e validado pela governanca.

SINCRONIZACAO=PENDENTE.
CONTRATO_HOMOLOGADO=NAO.

## 11. Alteracoes v0.1 -> v0.2

1. Fronteiras corrigidas:
   Drone prepara/encaminha; Storage persiste/publica;
   OGC serve; ECW somente converte/valida.

2. Integracao proposta por interface de admissao
   existente no Drone, sem substituir seus schemas.

3. Diretorio de staging candidato e permissoes
   descritos, aguardando concordancia.

4. Protocolo atomico/idempotente com O_EXCL,
   fsync, sem sobrescrita e READY apos validacao.

5. JSON com schema, tipos, campos obrigatorios,
   semantica SUCCESS/ERROR e ID correlacionado.

6. Politica de evidencia e precedencia de CRS,
   geotransform e tolerancias por dataset.

7. Requisitos de conversao integral e qualidade.

8. Limites iniciais candidatos de recursos,
   interrupcao, retry, ENOSPC e logs.

9. Casos de teste de falha e isolamento ampliados.

10. Preservados limites de licenciamento, autoridade,
    gates de roadmap e independência GeoTIFF nativo.

## 12. Decisoes pendentes de revisores

DRONE deve aceitar/ajustar expressamente:
- diretorio/canal, posse e acesso;
- interface de admissao e identificadores;
- manifesto/status READY;
- regras de validacao e limites operacionais;
- relacao com R4.8 e implementacao vigente.

TRANSVERSAL deve aceitar/ajustar:
- isolamento e responsabilidades;
- protocolo de sincronizacao contratual;
- revisoes esperada/observada;
- criterios de aceite e riscos residuais.

Se houver divergencia, elaborar nova revisao
sem tratar v0.2 como aprovada.

O R3.4 permanece EM EXECUÇÃO.
R1.6.5 e R3.5 permanecem bloqueados.
NENHUMA integracao, publicacao, distribuicao
ou homologacao foi autorizada.
