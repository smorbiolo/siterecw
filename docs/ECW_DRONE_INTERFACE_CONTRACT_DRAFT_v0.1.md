# SITER ECW -> SITER Drone
## Proposta de contrato local de handoff - versao 0.1

ROADMAP: R3.4
RESPONSAVEL PELA PROPOSTA: ECW
INTEGRACOES: ECW, Drone, Transversal
CONTRATO_AFETADO: ECW->Drone
ESTADO: RASCUNHO / SINCRONIZACAO PENDENTE
DATA: 2026-10-11
IMPLANTACAO: NAO AUTORIZADA NESTA ETAPA

### 1. Fronteira de responsabilidade

ECW recebe o ECW de origem e seus metadados, valida
a entrada, converte para GeoTIFF intermediario e informa
sucesso ou falha com evidencias verificaveis.

Drone controla a admissao da entrega e permanece
responsavel por GeoTIFF->COG, publicacao em Storage
e disponibilizacao via OGC.

ECW nao modifica o repositorio Drone, nao publica
diretamente no Storage e nao expoe endpoint publico.

### 2. Entrada proposta

- Arquivo .ecw regular, legivel e de versao suportada.
- Arquivos .prj e .eww quando necessarios para estabelecer
  georreferenciamento de forma inequivoca.
- Identificador unico do trabalho.
- Caminho de entrada autorizado, sem seguir symlinks.
- Limites de recursos e janela de execucao.
- Identidade e versao do decodificador.
- Referencia ao CRS esperado, quando conhecido.

Ausencia ou conflito irresolvevel do CRS bloqueia a
entrega ao Drone. Nao presumir WGS84 pelo texto do
cabecalho sem confronto com a fonte espacial.

### 3. Comando e saida intermediaria

Decoder avaliado: ecw2tiff v0.1.1.
Consulta de metadados: ecw2tiff --info <entrada.ecw>.
Conversao: ecw2tiff [OPCOES] <entrada.ecw> <saida.tif>.

Opcao proposta de qualidade: --compress none ou outro
modo sem perdas aprovado no contrato; nao introduzir
compressao JPEG adicional por padrao.

Escala original: --scale 1.
Ajustes de threads, tiles e limites sao parametros
operacionais a validar, nao constantes homologadas.

O output fica em area temporaria exclusiva do trabalho,
separada de quaisquer arquivos previamente existentes.

A ferramenta usa File::create no destino; portanto,
o wrapper deve criar diretorio exclusivo, verificar a
ausencia do nome de saida e nunca reutilizar caminho
de trabalho alheio. Arquivo parcial nao e entrega valida.

### 4. Georreferenciamento obrigatorio

Validar com ferramentas independentes:
- dimensoes, bandas e tipo do GeoTIFF;
- geotransform e extensao;
- CRS incorporado e identificado;
- consistencia com PRJ, EWW e evidencia da origem.

No EWW, C/F sao o centro do primeiro pixel.
O canto do GeoTransform deve usar:
X0 = C - (A+B)/2
Y0 = F - (D+E)/2

No dataset testado, a origem do cabeçalho ECW corresponde
ao canto e concorda com o EWW dentro do arredondamento.

O PRJ do dataset testado indica EPSG:31983,
SIRGAS 2000 / UTM 23S. O campo textual Datum=WGS84
do cabecalho e uma divergencia semantica registrada.

A escolha e eventual atribuicao de CRS exigem fonte
validada e trilha de auditoria. Atribuir CRS nao significa
reprojetar; nunca realizar reprojecao silenciosa.

GeoTIFF sem CRS incorporado nao pode ser admitido
pelo Drone. A correção operacional sera R3.5, nao R3.4.

### 5. Resultado do trabalho proposto

Proposta de manifesto local JSON com:
- contract_version, job_id, status;
- decoder_version e parametros utilizados;
- source_ref e output_ref;
- return_code e error_code, quando houver;
- source_sha256, output_sha256 e output_bytes;
- width, height, bands, dtype;
- crs_epsg, geotransform e bounds;
- source_crs_evidence;
- validation_status e avisos.

status = SUCCESS somente se o processo e as validacoes
independentes terminarem com sucesso.

status = ERROR em qualquer falha. Nao interpretar
--help com retorno 2 como conversao bem-sucedida.

Os nomes de campos, formato do manifesto e caminhos
fisicos continuam propostas sujeitas a aceite conjunto.

### 6. Falha segura e publicacao

Em caso de erro, preservar entrada original e logs.
Nao entregar output parcial, sem CRS, invalido ou sem
integridade verificada. Nao sobrescrever arquivos.

Somente Drone pode aceitar o produto para seu pipeline.
O recebimento nao equivale a publicacao nem homologacao.
Ausencia do modulo ECW nao deve impedir GeoTIFF nativo.

### 7. Seguranca

Execucao local com usuario sig, sem root e sem SDK
proprietario obrigatorio. Caminhos estritamente
permitidos, sem symlinks e com controle de propriedade.
Sem endpoint publico, segredos em log ou operacoes
unilaterais em repositorios/servicos de outros modulos.

### 8. Testes de aceite planejados

- Entrada ECW v2 representativa.
- Validacao de geotransform e EPSG real.
- Saida sem CRS: rejeicao.
- PRJ/EWW ausentes, inconsistentes ou invalidos: rejeicao.
- Destino ja existente: nao sobrescrever.
- Falha, interrupcao, timeout e saida parcial: rejeicao.
- Checagem de hash/tamanho/GeoTIFF na admissao.
- Ausencia de ECW: pipeline GeoTIFF nativo inalterado.
- Verificacao de independencia do Drone/Storage/OGC.

### 9. Limites e pendencias

R3.2 demonstrou decodificacao regional e nao integral.
R3.3 homologou apenas auditoria local restrita da PoC.
Nenhuma aprovacao para redistribuicao, producao,
publicacao ou integracao foi concedida.

PENDENTE:
- acordo de nomes/caminhos e manifesto com Drone;
- validacao do contrato por Drone e Transversal;
- mecanismo de atribuicao de CRS no GeoTIFF;
- criterios de qualidade e tolerancias finais;
- implementacao em R3.5 e aceite R1.6.5;
- homologacao propria de R3.4.

SINCRONIZACAO: PENDENTE
