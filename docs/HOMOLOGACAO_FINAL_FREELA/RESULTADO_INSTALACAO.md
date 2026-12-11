# Distribuição Windows — 11/12/2026

O pacote disponível é o candidato congelado **2.3.2**, tag v2.3.2, commit **856d266b0352e04e4ad38ea527401909cdeef186**. Ele não incorpora as correções desta homologação.

| Arquivo | Bytes | SHA-256 conferido localmente |
|---|---:|---|
| Instalador NSIS x64 | 104.385.263 | 3CB3EEE5656872277BC5AB01F464B1EEE0720BCC008F1262AE7A46FB478D059C |
| ZIP portátil x64 | 149.781.489 | D3E8AA2F7700EBFE5C4FF2BD8769165033C558343F5C2AB7CFEACF05F9348843 |

O [artefato GitHub](https://github.com/Mayconxzdev/4Agents/actions/runs/48556737678/artifacts/16411490379) foi baixado; continha manifestos, SBOM CycloneDX e inventário de licenças. O SHA-256 do arquivo externo é A094F67E2D2148A5E1423DF893B58540F9FA92192D80B4B3C2EBC08AB6042ED6. O [job Windows x64](https://github.com/Mayconxzdev/4Agents/actions/runs/48556737678) confirma execução do portátil extraído, instalação, abertura, desinstalação e preservação de dados no runner. O pedido integrado desse job foi exercitado a partir do código em passo separado.

Neste PC, extraiu-se o portátil em pasta de QA. O Authenticode retornou **NotSigned**. Ao tentar abrir com perfil QA dedicado, o Windows retornou **“A operação foi cancelada pelo usuário”**; nenhuma janela ou captura do pacote foi produzida. O retorno, por si, não identifica a proteção ou o diálogo que originou o cancelamento. Nenhuma proteção foi alterada, e não houve instalação local. Não houve ensaio de atualização em Windows limpo, sem Python/Office, para as correções atuais.

Reprodução: use Get-FileHash -Algorithm SHA256 e Get-AuthenticodeSignature; abra o portátil em VM/usuária padrão autorizada com --data-dir apontando para pasta QA. Para o instalador, use scripts/homologar_instalador_nsis.ps1 em perfil descartável sem instalação prévia. Não reduza a proteção do Windows para forçar aprovação.

## Novo candidato local do código atualizado — 11/12/2026

O build abaixo partiu da `main` local (base `2eba1e1` mais as alterações desta homologação), não da tag congelada. Foi compilado em Windows Server 2025, Python 3.12.10, PyInstaller 6.22.3, Pillow 13.0.0 e NSIS 3.x. Nenhum instalador foi executado ou publicado.

| Artefato de QA | Bytes | SHA-256 | Evidência |
|---|---:|---|---|
| Payload onedir | 364.752.311 (651 arquivos) | manifesto `ENTREGA/Distribuicao-2.3.2/manifesto-integridade-2.3.2.json` | Integridade válida; SBOM CycloneDX com 64 componentes; sem Qt Virtual Keyboard. |
| `PYZ-00.pyz` | 18.965.890 | `D0C38B821B884CD8663E1DB5235053ED389ABAC03D4CF30759513A774D2CF5BB` | `.build/PortalSGI/PYZ-00.pyz`; quatro contratos exigidos encontrados (`valid=true`). |
| CArchive `native_main` | 182.914 bytes extraídos | EXE SHA-256 `74439C9B21157BD7794DA8F375A36F730D3971DD5EE9AA520326DCEA0070DC73` | Inspeção estática confirmou `JOB_STAGE_LABELS`, `concluido` e `Concluído`; [evidência sanitizada](evidencias/carchive-native-ui.json). Não houve execução do EXE. |
| Instalador NSIS x64 | 110.465.817 | `E5736BEA8AEB3014A81FD07986087BCA6D6EC93E75DEF80252F1353B6591AEC0` | `.qa_tmp/Portal_SGI_Setup_2.3.2_manifest.json`; Authenticode `NotSigned`; `qa=true`. |
| ZIP portátil x64 | 158.741.361 | `97A02CEF57A810C64DCEA559285BF82C0253475E554BE0CFFEBBA6E71A749A56` | `ENTREGA/Portal_SGI_2.3.2_Portatil_manifest.json`; hash e CRC válidos; `signed=false`, `tested=false`. |

`verificar_pyz_contrato.py` valida somente os contratos dos módulos `sgi.delivery_acceptance`, `sgi.operation_intake`, `sgi.native_service` e `sgi.enterprise_readiness`; não valida a camada visual. Separadamente, `PyInstaller.archive.readers.CArchiveReader` extraiu `native_main` e confirmou os literais de localização no bytecode compilado, sem executar o aplicativo. O payload teve 651/651 arquivos validados contra o manifesto; o ZIP passou por CRC e hash, tem 653 entradas sem duplicatas e contém a licença e o LEIA-ME. O Authenticode do executável e do instalador retorna `NotSigned`. Essas verificações não validam instalação, remoção, atualização ou abertura em conta Windows comum. O portátil continua com `tested=false`, preservando o cancelamento do ensaio local anterior sem alterar proteções.

O candidato final é exclusivamente evidência de build e não foi enviado como artefato de release. Não há certificado Authenticode do titular disponível neste ambiente; permanece bloqueada a assinatura e, por consequência, a homologação de distribuição comercial. A build anterior à correção visual foi preservada em `.qa-final/pre-ui-label-rebuild-20261211/`; os artefatos mais antigos permanecem em `.qa-final/pre-rebuild-artifacts-20261211/`. Nenhum deles foi apagado.
