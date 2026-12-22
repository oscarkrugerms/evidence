"""Presentation and embedded originals; never changes the sealed collection."""
import hashlib, re
from pathlib import Path
from core import safe, digest
from presentation import tsa_timing

ITI="https://validar.iti.gov.br/"
FREETSA="https://www.freetsa.org/index_en.php"
OTS="https://opentimestamps.org/"
RFC="https://www.rfc-editor.org/rfc/rfc3161"
LIMIT_IMAGES=48*1024*1024
KEY="Finalizacao/Compromisso-coleta.json"

def signer_name(cert):
    # Preserve the full DN in technical attachments; omit identifiers in the visual report.
    dn=str(cert.get("subject") or "Não identificado")
    m=re.search(r"(?:^|,\s*)CN=([^,]+)",dn,re.I)
    return re.sub(r":\s*\d{11,14}\s*$","",(m[1] if m else dn)).strip()

def embed_images(root,events,attachments,limit=LIMIT_IMAGES,allowed=None):
    root=Path(root)
    mapping={}; omitted=[];size=0
    for e in events:
        if e["tipo"]!="captura":continue
        d=e["dados"];name=d["arquivo"];safe(name)
        if allowed is not None and e["seq"] not in allowed:
            omitted.append(name);continue
        path=root/name
        if path.is_symlink() or not path.is_file():raise ValueError("Captura original indisponível: "+name)
        if path.stat().st_size>limit-size:
            omitted.append(name);continue
        raw=path.read_bytes()
        if len(raw)>limit-size or digest(raw)!=d["sha256"]:raise ValueError("Captura divergente: "+name)
        label=f"Original-captura-{e['seq']:06d}"+path.suffix.lower()
        if label in attachments:raise ValueError("Anexo duplicado: "+label)
        attachments[label]=raw;mapping[name]=label;size+=len(raw)
    return mapping,omitted

def verify_images(attachments,manifest,context,one):
    mapping=context.get("capturas_incorporadas",{})
    if not isinstance(mapping,dict) or len(set(mapping.values()))!=len(mapping):
        raise ValueError("Inventário de capturas incorporadas inválido")
    if {n for n in attachments if n.startswith("Original-captura-")}!=set(mapping.values()):
        raise ValueError("Anexo original sem referência conhecida")
    for name,label in mapping.items():
        safe(name)
        if not re.fullmatch(r"Original-captura-\d{6,}\.[a-z0-9]+",label) or name not in manifest or digest(one(label))!=manifest[name]:
            raise ValueError("Captura incorporada divergente: "+name)
    return len(mapping)

def summary(events,results,cert,mapping,omitted,mode,crl=None):
    rows=[];good=0
    for k,r in results.items():
        if k!=KEY and not k.startswith("Marcos/"):continue
        t=r.get("rfc3161",{})
        if t.get("estado")!="verificado_rfc3161":continue
        good+=1
        if k==KEY:
            title="Selagem do conjunto"
            ref=next((e for e in reversed(events) if e["tipo"]=="fim_coleta"),events[-1])["local"]
        else:
            title="Início" if "-inicio-" in k else "Fim da coleta" if "-fim-" in k else "Captura" if "-captura-" in k else "Marco intermediário"
            ref=events[0]["local"]
        timing=tsa_timing(t.get("gen_time_utc"),ref)
        rows.append((title,timing["local"],timing["utc"]))
    rows.sort(key=lambda x:x[2])
    final=results.get(KEY,{})
    expected=sum(1 for k in results if k==KEY or k.startswith("Marcos/"))
    btc=final.get("estado")=="verificado_duas_fontes"
    signer=signer_name(cert)
    links=[("ITI VALIDAR — assinatura digital",ITI),("FreeTSA — Online Signature / Verify (TSQ + TSR)",FREETSA)]
    if mode=="bitcoin" or btc or any(r.get("sha256_ots") for r in results.values()):links.append(("OpenTimestamps — comprovante e arquivo correspondente",OTS))
    if btc and re.fullmatch(r"[a-fA-F0-9]{64}",str(final.get("bloco",""))):
        links.extend([("Bloco Bitcoin — Blockstream","https://blockstream.info/block/"+final["bloco"]),("Bloco Bitcoin — mempool.space","https://mempool.space/block/"+final["bloco"])])
    crl_text={"sem_revogacao_na_crl":"Certificado TSA sem revogação na CRL assinada consultada","revogado_na_crl":"Certificado TSA revogado na CRL consultada","indisponivel":"Consulta CRL indisponível"}.get((crl or {}).get("estado"),"Revogação do certificado TSA não consultada nesta emissão")
    return {"crl_text":crl_text,"marcos":rows,"tsa_ok":good,"tsa_total":expected,"eventos":len(events),"signatario":signer,
            "cadeia":bool(cert.get("cadeia_windows")),"bitcoin":btc,"incorporadas":len(mapping),"externas":len(omitted),"links":links}


def new_package_name():
    import secrets
    return "EvidenciasID"+secrets.token_hex(8)+".zip"

def valid_package_name(name):
    return isinstance(name,str) and bool(re.fullmatch(r"Evidencias(?:ID[a-f0-9]{16})?\.zip",name))

def narrative(executive,events,warnings,html=False):
    """Evidence-based prose shared by PDF and its HTML consultation copy."""
    recovered=any(e["tipo"] in ("encerramento_recuperado","artefato_recuperado","diario_parcial") for e in events)
    direct=any(e["tipo"] in ("captura","segmento_video","web_remota","web_importada") for e in events)
    if recovered:
        acquisition="A sessão de coleta foi recuperada após interrupção. Os registros disponíveis foram preservados, com identificação dos artefatos recuperados no diário de eventos."
    elif warnings:
        acquisition="A sessão de coleta foi encerrada com ocorrências registradas no diário de eventos. Os arquivos disponíveis foram preservados."
    elif direct:
        acquisition="As evidências apresentadas neste relatório foram adquiridas durante sessão de coleta realizada por meio do Evidence, com registro cronológico das operações executadas e preservação dos arquivos originais."
    else:
        acquisition="A sessão foi encerrada e seus registros foram preservados. Não há capturas, segmentos de vídeo ou arquivos web registrados."
    acquisition+=" Os registros produzidos foram submetidos à identificação criptográfica individual mediante SHA-256 e organizados em cadeia sequencial de eventos, cuja integridade foi conferida em relação ao manifesto."
    sections=[("2. Aquisição e preservação",acquisition)]
    good,total=executive["tsa_ok"],executive["tsa_total"]
    temporal=[]
    if good:
        temporal.append(f"Dos {total} compromissos da coleta analisados, {good} tiveram seus carimbos temporais FreeTSA conferidos criptograficamente, mediante o protocolo RFC 3161. Os comprovantes estabelecem a existência dos respectivos compromissos até as datas e horários certificados pelo serviço externo.")
    elif not executive["bitcoin"]:
        temporal.append("Não há carimbo temporal externo conferido para esta emissão.")
    if executive["bitcoin"]:
        temporal.append("O compromisso integral da coleta também foi conferido por OpenTimestamps em duas fontes públicas da rede Bitcoin." if good else "O compromisso integral da coleta foi conferido por OpenTimestamps em duas fontes públicas da rede Bitcoin.")
    if good and total>good:temporal.append(f"{total-good} compromisso(s) sem carimbo FreeTSA conferido nesta emissão; a aquisição dos arquivos e a certificação temporal são resultados distintos.")
    sections.append(("3. Certificação temporal independente"," ".join(temporal)))
    formal="O relatório PDF correspondente encontra-se assinado digitalmente" if html else "O presente relatório encontra-se assinado digitalmente"
    formal+=" pelo titular do certificado "+executive["signatario"]+", permitindo a conferência da autoria da assinatura e da integridade do documento mediante ferramentas independentes de validação."
    sections.append(("4. Formalização digital",formal))
    package=executive.get("package")
    if package:
        sections.append(("5. Preservação dos arquivos originais",f"Os arquivos originais da coleta encontram-se reunidos no pacote eletrônico {package['arquivo']}, cuja impressão digital SHA-256 integra "+("o relatório PDF assinado correspondente." if html else "este documento assinado.")+" A correspondência criptográfica entre o pacote eletrônico e o relatório permite identificar eventuais alterações posteriores à sua formalização."))
    video=executive.get("video")
    if video:
        name="Video/Gravacao-consolidada.mp4"
        where=f"no interior do pacote eletrônico {package['arquivo']}" if package else "entre os arquivos preservados"
        text=f"O arquivo eletrônico {name} encontra-se preservado {where}, e sua impressão digital SHA-256 integra "+("o relatório PDF assinado correspondente." if html else "este documento assinado.")
        derived=any(e["tipo"]=="video_derivado" and e.get("dados",{}).get("arquivo")==name and e["dados"].get("sha256")==video.get("sha256") for e in events)
        partial=any(e["tipo"]=="video_parcial" and e["dados"].get("arquivo")==name and e["dados"].get("sha256")==video.get("sha256") for e in events)
        if partial:
            text+=" O MP4 é parcial. O diário identifica os segmentos utilizados após a interrupção. Não há confirmação de continuidade ou de cobertura integral da sessão."
        elif derived:
            text+=" A derivação do vídeo a partir dos segmentos originais está registrada no diário de eventos."
        else:
            text+=" O arquivo foi recuperado; a derivação a partir de segmentos originais, a procedência e a continuidade da gravação não foram confirmadas. A conferência de integridade identifica os bytes recuperados."
        sections.append(("6. Gravação de tela",text))
    return sections
