# Verificação de edições e vigência normativa — 10/12/2026

Conferência de fontes públicas, temporalidade e estados de triagem. Não cobre interpretação cláusula por cláusula nem certificação da empresa. Os ensaios não usaram documentos privados ou textos ISO/IEC licenciados.

| Referência | Resultado da conferência |
| --- | --- |
| [ISO 9001:2026](https://www.iso.org/standard/9001) | Publicada em 16/09/2026. [Global ACI](https://global-aci.org/en/news/global-aci-publishes-transition-requirements-for-iso-90012026/): transição de certificações de 2015 até 30/09/2029 no escopo aplicável do acordo; verificar o certificado e a certificadora. |
| [ISO 14001:2026](https://www.iso.org/standard/14001) | Publicada em 15/04/2026. [Global ACI](https://global-aci.org/en/news/global-aci-publishes-transition-requirements-for-iso-140012026/): transição de certificações de 2015 até 30/04/2029 no escopo aplicável do acordo. [Ofício Circular 17/2026 do Inmetro](https://www.gov.br/inmetro/pt-br/assuntos/acreditacao-reconhecimento-bpl/comunicados/dicor-alerta/2026/oficio-circular-17-orientacoes-para-transicao-da-norma-iso-14001-2026.pdf/@@download/file) orienta organismos acreditados no Brasil. |
| [ISO 45001:2018](https://www.iso.org/standard/45001) e [Amd 1:2024](https://www.iso.org/standard/88428.html) | Edição e emenda publicadas; o projeto de revisão não é nova edição publicada. A consulta histórica não atribui a emenda a períodos anteriores a 23/02/2024. |
| [ISO 19011:2026](https://www.iso.org/standard/19011) | Publicada em 27/05/2026; diretrizes de auditoria de sistemas de gestão, não requisito de certificação. |
| [ISO/IEC 80079-34:2018](https://www.iso.org/standard/70293.html) ([IEC](https://webstore.iec.ch/en/publication/34196)) | Aplicação de SGQ à fabricação de produtos Ex. O projeto DIS não substitui a edição publicada. Não presumir que uma empresa fabrica produtos Ex só pelo setor. |
| [Página oficial NR-10 do MTE](https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes/norma-regulamentadora-no-10-nr-10) e [Portaria MTE 737/2026](https://www.gov.br/trabalho-e-emprego/pt-br/assuntos/inspecao-do-trabalho/seguranca-e-saude-no-trabalho/sst-portarias/2026-1/portaria-mte-no-737-nova-nr-10.pdf/view) | Texto anterior até 31/05/2027 e nova redação, em geral, a partir de 01/06/2027. O art. 3º da portaria posterga por mais um ano especificamente 10.6.4(e) para instalações elétricas existentes na entrada em vigor. |
| [NR-02](https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes/norma-regulamentadora-no-2-nr-2) e [NR-27](https://www.gov.br/trabalho-e-emprego/pt-br/acesso-a-informacao/participacao-social/conselhos-e-orgaos-colegiados/comissao-tripartite-partitaria-permanente/normas-regulamentadora/normas-regulamentadoras-vigentes/norma-regulamentadora-no-27-nr-27) | Revogadas, respectivamente, pelas portarias SEPRT 915/2019 e MTE 262/2008. A matriz nativa as mostra sem propor obrigações; alertas de documento obsoleto continuam dependendo de uma referência encontrada no acervo. |

## Evidência de execução da NR-10

Às 14:35 UTC, chamada real de `sgi.official_nr.investigate(["NR-10"], max_pdfs_per_nr=2, use_cache=False)` com rede e sem credenciais. Nenhum erro de captura; a consulta priorizou o texto vigente e o futuro sobre portarias históricas. Não foram arquivados os PDFs.

| Captura | SHA-256 dos bytes | Classificação |
| --- | --- | --- |
| Página HTML oficial | `d453fd29b2581f85bf880b9bf9d87e23704ce4f8c9baf6be90de0fecdc3fbcbc` | Vigente: versão da Portaria SEPRT 915/2019 |
| PDF da redação vigente | `d0fdf095c415101ca4a577509fbd6cb34f548adbaa926c530f12e06d703f68ec` | Vigente até 31/05/2027; 37.861 caracteres extraídos |
| PDF da nova redação | `7eb75df47586ff18f362de7a5a5e2501a6e49c6b0058cad8e561121f2b8edd3d` | Vigência futura a partir de 01/06/2027; 78.297 caracteres extraídos |

Ensaios reproduzíveis em `tests/test_normative_temporality.py`: página MTE simulada com estrutura equivalente, virada de data offline, publicações ISO e transições, cobertura das 38 NRs na matriz e insuficiência de CNAE e efetivo isolados. A captura real acima é separada dos testes controlados. A indicação de vigência futura não autoriza aplicar requisitos antecipadamente; o conteúdo do checklist exige validação da redação, das condições locais e de profissional habilitado. O levantamento não prova vigência cláusula por cláusula das 38 NRs, nem cobertura jurídica de todas as exceções.
