"""Two-stage finalization: immutable collection, later signed PDF.
Proof of the signed PDF itself is always detached (no self-reference).
"""
import argparse, io, json, os, shutil, tempfile, uuid, concurrent.futures
from pathlib import Path
from core import VERSION, hashfile, parse_log, verify, canonical, now, Lock, export_zip
from temporal import supplement, record, write_new, ots, ots_label
from blockchain import verify_proof, DEPTH
import rfc3161 as tsa
import editorial
KEY="Finalizacao/Compromisso-coleta.json"
from organized import outer, original, put, clean_verified_copies
READY="verificado_duas_fontes"
def location(root):return supplement(root)/"Finalizacao"
def plan(root):
    root=Path(root);events,_=parse_log((root/"Eventos.jsonl").read_bytes())
    return next((e["dados"] for e in reversed(events) if e["tipo"]=="selagem_planejada"),{})
def collection(root):
    root=Path(root);verify(root)
    events,head=parse_log((root/"Eventos.jsonl").read_bytes())
    if not events or events[-1]["tipo"] not in ("encerramento","encerramento_recuperado"):raise ValueError("Sessão não encerrada")
    refs={}
    for p in sorted((supplement(root)/"Marcos").glob("*.json")):
        if p.is_symlink():raise ValueError("Marco é link simbólico")
        refs["Marcos/"+p.name]=hashfile(p)
        if p.name.endswith(".resultado.json"):continue
        m=json.loads(p.read_bytes());seq=m["seq"]
        if m["sessao"]!=root.name or not isinstance(seq,int) or not 1<=seq<=len(events):raise ValueError("Marco não pertence à sessão")
        if parse_log(b"\n".join((root/"Eventos.jsonl").read_bytes().splitlines()[:seq]))[1]!=m["hash_evento"]:raise ValueError("Marco não corresponde à cadeia de eventos")
    return {"schema":2,"sessao":root.name,"manifesto_sha256":hashfile(root/"SHA256SUMS.txt"),"hash_final_eventos":head,"marcos":refs}
def prepare(root,online=True,bitcoin=False,tsa_enabled=True):
    root=Path(root);data=collection(root);folder=location(root);folder.mkdir(parents=True,exist_ok=True)
    with_guard=Lock(folder/".finalizacao.lock")
    try:
        p=folder/"Compromisso-coleta.json"
        if not p.exists():record(p,{**data,"preparado":now(),"nonce":uuid.uuid4().hex})
        else:
            old=json.loads(p.read_bytes())
            if any(old.get(k)!=v for k,v in data.items()):raise ValueError("Compromisso de coleta divergente")
        proof=p.with_suffix(".json.ots")
        if online and tsa_enabled:
            record(folder/("FreeTSA-"+uuid.uuid4().hex+".json"),{"hora":now(),"arquivo":p.name,"resultado":tsa.stamp(p)})
        if online and bitcoin and not proof.exists():
            record(folder/("Envio-"+uuid.uuid4().hex+".json"),{"hora":now(),"arquivo":p.name,"resultado":ots("stamp",p)})
        return p
    finally:with_guard.close()
def targets(root):
    root=Path(root);folder=location(root)
    return [*sorted((supplement(root)/"Marcos").glob("*.json")) ,folder/"Compromisso-coleta.json",*sorted(folder.glob("Emissao-*/Relatorio-definitivo-assinado.pdf"))]
def refresh(root,online=True,bitcoin=False):
    root=Path(root);folder=location(root);prepare(root,False)
    lock=Lock(folder/".finalizacao.lock");result={};cache={}
    try:
        previous=latest(root) if not bitcoin else {}
        for p in targets(root):
            if p.name.endswith(".resultado.json"):continue
            proof=p.with_suffix(p.suffix+".ots");actions=[]
            if online and bitcoin:
                if not proof.exists():actions.append({"novo_envio_em":now(),"resultado":ots("stamp",p)})
                if proof.is_file():
                    with tempfile.TemporaryDirectory() as td:
                        tmp=Path(td)/proof.name;shutil.copyfile(proof,tmp)
                        a=ots("upgrade",tmp);actions.append(a)
                        if a["estado"]=="solicitado_nao_verificado" and tmp.read_bytes()!=proof.read_bytes():
                            from core import atomic
                            write_new(proof.with_name(proof.name+".bak-"+uuid.uuid4().hex),proof.read_bytes());atomic(proof,tmp.read_bytes())
                r=verify_proof(p,proof,cache=cache)
            else:
                k=p.relative_to(supplement(root)).as_posix()
                r=dict(previous.get(k,{}))
                if r.get("sha256")!=hashfile(p) or (proof.is_file() and r.get("sha256_ots")!=hashfile(proof)) or (not proof.is_file() and r.get("sha256_ots")):
                    r={}
                r.setdefault("estado","nao_consultado" if proof.is_file() else "sem_comprovante" if plan(root).get("ots") else "nao_solicitado")
                r["sha256"]=hashfile(p)
                if proof.is_file():r["sha256_ots"]=hashfile(proof)
                actions=r.get("operacoes",[])
            t=tsa.verify(p)
            if online and t["estado"]=="sem_comprovante" and (p.name=="Compromisso-coleta.json" or p.suffix==".pdf"):
                t=tsa.stamp(p)
            result[p.relative_to(supplement(root)).as_posix()]={**r,"operacoes":actions,"rfc3161":t}
        record(folder/("Consulta-"+uuid.uuid4().hex+".json"),{"data":now(),"resultados":result})
        return result
    finally:lock.close()
def immediate_results(root):
    """Fresh local RFC3161 verification; no Bitcoin network wait."""
    p=prepare(root,False);result={}
    for target in targets(root):
        if target.name.endswith(".resultado.json"):continue
        t=tsa.verify(target)
        if target==p and t["estado"]=="sem_comprovante":t=tsa.stamp(target)
        proof=target.with_suffix(target.suffix+".ots")
        result[target.relative_to(supplement(root)).as_posix()]={"estado":"nao_consultado" if proof.is_file() else "sem_comprovante" if plan(root).get("ots") else "nao_solicitado","sha256":hashfile(target),"rfc3161":t}
        if proof.is_file():result[target.relative_to(supplement(root)).as_posix()]["sha256_ots"]=hashfile(proof)
    return result

def latest(root):
    folder=location(root);files=list(folder.glob("Consulta-*.json"))
    if not files:return {}
    return json.loads(max(files,key=lambda p:p.stat().st_mtime_ns).read_bytes())["resultados"]
def collection_progress(root):
    """Presentation only. Never authorize issuance based on cached status."""
    root=Path(root);folder=location(root);p=folder/"Compromisso-coleta.json"
    proof=p.with_suffix(".json.ots")
    if not p.is_file():return {"estado":"sem_compromisso","texto":"Compromisso integral ainda não preparado."}
    result=latest(root).get("Finalizacao/Compromisso-coleta.json",{})
    state=result.get("estado","nao_consultado")
    if not proof.is_file() and not plan(root).get("ots") and state=="nao_consultado" and plan(root).get("rfc3161"):state="nao_solicitado"
    if state=="nao_solicitado" and proof.is_file():state="nao_consultado"
    if state==READY and (not proof.is_file() or result.get("sha256")!=hashfile(p) or result.get("sha256_ots")!=hashfile(proof)):
        state="nao_consultado"
    messages={
        "nao_solicitado":"Não solicitado (opcional).",
        "sem_comprovante":"Envio sem comprovante recebido; tente atualizar.",
        "aguardando_bloco":"Comprovante recebido; aguardando inclusão em bloco Bitcoin.",
        "aguardando_profundidade":f"Bloco localizado; {result.get('confirmacoes','?')}/{DEPTH} confirmações mínimas.",
        READY:"Coleta conferida em duas fontes; pronta para assinar (sujeita a nova conferência).",
        "fontes_nao_concordantes_ou_indisponiveis":"Fontes Bitcoin indisponíveis ou divergentes; tente atualizar.",
        "prova_invalida_ou_indisponivel":"Não foi possível ler ou conferir o comprovante.",
        "nao_consultado":"Comprovante presente; consulta ainda não concluída." if proof.is_file() else "Nenhum comprovante registrado; atualize para solicitar.",
    }
    text=messages.get(state,"Estado não reconhecido; atualize.")
    if not proof.is_file() and state not in ("sem_comprovante","nao_consultado","nao_solicitado"):
        state="sem_comprovante";text=messages[state]
    details=[]
    if result.get("consultado",{}).get("utc"):details.append("Última consulta UTC: "+result["consultado"]["utc"])
    if result.get("detalhe"):details.append(str(result["detalhe"])[:800])
    for attempt in result.get("tentativas",[]):
        for source in attempt.get("fontes",[]):
            if source.get("erro"):details.append(str(source.get("fonte","Fonte"))+": "+str(source["erro"])[:800])
    for op in result.get("operacoes",[]):
        op=op.get("resultado",op)
        if op.get("estado") in ("erro","nao_confirmado") and op.get("detalhe"):details.append("OTS: "+str(op["detalhe"])[:1000])
    if not result:
        sent=sorted(folder.glob("Envio-*.json"),key=lambda q:q.stat().st_mtime_ns)
        if sent:
            try:
                op=json.loads(sent[-1].read_bytes()).get("resultado",{})
                if op.get("detalhe"):details.append("Último envio OTS: "+str(op["detalhe"])[:1000])
            except (ValueError,OSError):pass
    t=tsa.verify(p)
    if t["estado"]==tsa.READY:
        timing=collection_timing(root,t)
        details.insert(0,"FreeTSA: SHA-256, nonce, assinatura e cadeia conferidos.\n"+timing_text(timing)+"\nRevogação atual não consultada nesta verificação do compromisso. Consultas históricas, quando existentes, integram o PDF emitido.")
        text="FreeTSA conferido; emissão imediata disponível. Bitcoin: "+text
    elif t["estado"]!="sem_comprovante":details.insert(0,"FreeTSA: "+str(t.get("detalhe",t["estado"])))
    return {"estado":state,"texto":text,"detalhes":"\n".join(details),"rfc3161":t["estado"],"bitcoin_texto":messages.get(state,text),"tempo":collection_timing(root,t) if t["estado"]==tsa.READY else {}}
def collection_timing(root,t):
    from presentation import tsa_timing
    ev,_=parse_log((Path(root)/"Eventos.jsonl").read_bytes())
    stop=next((e for e in reversed(ev) if e["tipo"]=="fim_coleta"),ev[-1])
    return tsa_timing(t.get("gen_time_utc"),stop.get("local"))
def target_timing(root,k,t):
    from presentation import tsa_timing
    if k==KEY:return collection_timing(root,t)
    try:
        p=supplement(root)/k
        if k.startswith("Marcos/"):ref=json.loads(p.read_bytes())["horario_local"]["local"]
        elif k.endswith(".pdf"):ref=json.loads(p.with_name("Emissao.json").read_bytes())["data"]["local"]
        else:ref=None
    except (OSError,ValueError,KeyError,TypeError):ref=None
    return tsa_timing(t.get("gen_time_utc"),ref)
def timing_text(t):
    return f'{t["classificacao"]} | UTC {t["utc"]} | Local {t["local"]} | Intervalo desde a referência local: {t["intervalo_s"] if t["intervalo_s"] is not None else "indeterminado"} s'
def session_versions(root):
    ev,_=parse_log((Path(root)/"Eventos.jsonl").read_bytes())
    acquired=ev[0]["dados"].get("ambiente",{}).get("versao_evidence","Não registrada")
    emissions=[]
    for p in location(root).glob("Emissao-*/Emissao.json"):
        try:
            d=json.loads(p.read_bytes())
            pdf=p.with_name("Relatorio-definitivo-assinado.pdf")
            if pdf.is_file():
                if not d.get("versao_emissao"):
                    try:
                        import re
                        from pypdf import PdfReader
                        m=re.search(r"Evidence (\d+\.\d+\.\d+)\s*\|",PdfReader(pdf).pages[0].extract_text())
                        if m:d["versao_emissao"]=m[1]+" (relatório)"
                    except Exception:pass
                emissions.append(d)
        except (OSError,ValueError):pass
    return acquired,emissions
def precision_text(value):
    import re
    units={"seconds":"s","millis":"ms","micros":"microssegundos"}
    fields=[]
    for part in value.lower().split(","):
        if part.strip().startswith("unspecified"):continue
        match=re.fullmatch(r"\s*(0x[0-9a-f]+|\d+) (seconds|millis|micros)\s*",part)
        if not match:return value
        number,unit=match.groups()
        fields.append(f"{int(number,16 if number.startswith('0x') else 10)} {units[unit]}")
    return " + ".join(fields) or "Não especificada pelo serviço"


def remote_pages(raw,limit):
    import pypdfium2 as pdfium
    from reportlab.platypus import Image
    with pdfium.PdfDocument(raw) as doc:
        for i in range(min(len(doc),limit)):
            page=doc[i]
            try:
                w,h=page.get_size()
                scale=min(480/w,590/h)
                bitmap=page.render(scale=scale*2)
                try:
                    data=io.BytesIO()
                    bitmap.to_pil().save(data,format="PNG")
                    data.seek(0)
                    yield i+1,len(doc),Image(data,width=w*scale,height=h*scale)
                finally:bitmap.close()
            finally:page.close()


def append_remote(story,events,attachments,p):
    from reportlab.platypus import PageBreak
    import hashlib
    remaining=24
    for e in events:
        if e["tipo"]!="web_remota":continue
        d=e["dados"]
        label=f"Web-original-{e['seq']:06d}.pdf"
        raw=attachments.get(label)
        story.extend([p("Captura remota FreeTSA","Copper"),p(d.get("url","")),p("Original no ZIP: "+d["arquivo"]+" | SHA-256 "+d["sha256"])])
        if not raw or not remaining:
            story.append(p("Prévia indisponível ou limite atingido. Consulte o original no ZIP."))
            continue
        if hashlib.sha256(raw).hexdigest()!=d["sha256"]:raise ValueError("PDF remoto divergente")
        try:
            for number,total,image in remote_pages(raw,remaining):
                remaining-=1
                story.extend([PageBreak(),p(f"FreeTSA · página {number} de {total}","Copper"),
                    p("Reprodução visual. Para conferir a assinatura, abra o anexo "+label+" ou o original no ZIP."),image])
                if not remaining and number<total:story.append(p("Prévia limitada. Demais páginas no original."))
        except Exception:
            story.append(p("Renderização incompleta. Consulte o PDF original no ZIP."))


def ocsp_explanation(result):
    state=result.get("estado")
    if state=="bom_na_consulta":return "A resposta OCSP indicou situação regular no período informado. Esta consulta é histórica."
    if state=="revogado":return "A resposta OCSP indicou revogação."
    expired="fora da janela" in str(result.get("detalhe","")).lower()
    return ("A resposta estava fora do período válido e foi descartada. " if expired else "")+(
        "A consulta OCSP foi inconclusiva. Isso não indica revogação nem confirma regularidade. "
        "A lista de revogação (CRL) e a verificação do carimbo são avaliadas separadamente.")


def status(root):
    folder=location(root);results=latest(root)
    if any(folder.glob("Emissao-*/Relatorio-definitivo-assinado.pdf")):
        pdfs=[r for k,r in results.items() if k.endswith("Relatorio-definitivo-assinado.pdf")]
        modes=[]
        for p in folder.glob("Emissao-*/Emissao.json"):
            try:modes.append(json.loads(p.read_bytes()).get("modo","bitcoin"))
            except (OSError,ValueError):pass
        return ("PDF complementar emitido" if "bitcoin" in modes else "PDF imediato emitido")+"; "+("ancoragem Bitcoin dos PDFs conferida" if pdfs and all(x.get("estado")==READY for x in pdfs) else "Bitcoin em acompanhamento" if any(p.with_suffix(p.suffix+".ots").exists() for p in targets(root)) else "Bitcoin opcional, não solicitado")
    return collection_progress(root)["texto"]
def label(r):
    return {"nao_solicitado":"Não solicitado (opcional)",READY:"Conferida em duas fontes públicas", "aguardando_bloco":"Aguardando inclusão em bloco", "aguardando_profundidade":"Aguardando profundidade mínima", "sem_comprovante":"Sem comprovante", "fontes_nao_concordantes_ou_indisponiveis":"Fontes indisponíveis ou divergentes","prova_invalida_ou_indisponivel":"Comprovante inválido ou leitura indisponível","nao_consultado":"Não consultado"}.get(r.get("estado"),"Não consultado")
def build_pdf(root,dest,attachment_data,results,cert,manifest_sig,commit,mode="bitcoin",prior=None,executive=None,html_path=None):
    from pypdf import PdfReader,PdfWriter
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
    from xml.sax.saxutils import escape
    from presentation import br
    from reports import duration_seconds
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Navy",fontName="Helvetica-Bold",fontSize=22,leading=27,textColor=colors.HexColor("#18354c"),spaceAfter=12))
    styles.add(ParagraphStyle(name="Copper",fontName="Helvetica-Bold",fontSize=13,leading=17,textColor=colors.HexColor("#a66a42"),spaceBefore=9,spaceAfter=4,keepWithNext=True))
    styles.add(ParagraphStyle(name="Audit",fontName="Helvetica",fontSize=9,leading=11,wordWrap="CJK",spaceAfter=3))
    def p(t,s="Audit"):return Paragraph(escape(str(t)).replace("\n","<br/>"),styles[s])
    def table(rows):
        t=Table([[p(k),p(v)] for k,v in rows],colWidths=[160,351],hAlign="LEFT",splitByRow=1,splitInRow=1)
        t.setStyle(TableStyle([("ROWBACKGROUNDS",(0,0),(-1,-1),[colors.HexColor("#eaf0f4"),colors.white]),("VALIGN",(0,0),(-1,-1),"TOP"),("TOPPADDING",(0,0),(-1,-1),2),("BOTTOMPADDING",(0,0),(-1,-1),2)]));return t
    events,head=parse_log((root/"Eventos.jsonl").read_bytes())
    data=events[0]["dados"];env=data.get("ambiente",{})
    rows=[("Identificador",root.name),("Verificação do dossiê",verify(root)),("Encadeamento SHA-256",f"{len(events)} eventos conferidos"),("SHA-256 do manifesto",commit["manifesto_sha256"]),("Hash final de eventos",head),("Versão de aquisição",env.get("versao_evidence","Não registrada")),("Versão de emissão",VERSION),("Área da tela",str(env.get("display","Não registrada"))),("Emissão",br(now()["local"])),("Modalidade",mode)]
    story=[p("Validação técnica e formalização","Navy"),p("Emissão imediata — FreeTSA" if mode=="imediato" else "Emissão complementar — Bitcoin (e FreeTSA quando disponível)."),table(rows),p("Referências temporais externas","Copper")]
    for k,r in results.items():
        
        from reportlab.platypus import KeepTogether
        rows=[("SHA-256",r.get("sha256",""))]
        if mode=="bitcoin" or r.get("sha256_ots"):rows.append(("Bitcoin (opcional)",label(r)))
        if "altura" in r:rows.extend([("Altura do bloco",r["altura"]),("Hash do bloco",r["bloco"]),("Horário do cabeçalho UTC",r["horario_bloco_utc"]),("Confirmações (mínimo)",r["confirmacoes"]),("Fontes","blockstream.info e mempool.space")])
        t=r.get("rfc3161",{})
        if t.get("estado")==tsa.READY:
            rows.extend([("FreeTSA / RFC 3161","Carimbo temporal validado criptograficamente: hash, nonce, CMS e cadeia fixada"),("genTime UTC",t["gen_time_utc"]),("Horário local / intervalo",timing_text(target_timing(root,k,t))),("Serial / política",t.get("serial","")+" / "+t.get("politica","")),("Precisão declarada",precision_text(t.get("precisao_declarada",""))),("SHA-256 certificado TSA",t["tsa_sha256"]),("SHA-256 raiz",t["raiz_sha256"]),("Revogação",executive.get("crl_text","Não consultada") if executive else "Não consultada")])
        else:rows.append(("FreeTSA",{"sem_comprovante":"Sem comprovante","erro":"Falha na consulta","invalido_ou_indisponivel":"Comprovante inválido ou indisponível"}.get(t.get("estado"),"Não conferido ou não solicitado")))
        story.append(KeepTogether([p(k),table(rows)]))
    if "Pacote-evidencias.json" in attachment_data:
        z=json.loads(attachment_data["Pacote-evidencias.json"])
        story.extend([p("Pacote de evidências para juntada","Copper"),table([("Arquivo",z["arquivo"]),("Tamanho",str(z["bytes"])+" bytes"),("SHA-256 do ZIP",z["sha256"])]),p("O hash do ZIP é incorporado à assinatura digital deste PDF. O ZIP contém o dossiê original; este PDF contém os comprovantes técnicos da emissão. Confira os dois em conjunto; não é uma assinatura CMS separada do ZIP.")])
    if prior:
        story.append(p("Vinculação a emissões anteriores","Copper"))
        for k,h in prior.items():story.append(p(k+" | SHA-256 "+h))
    story.append(p("Conferência do relógio - NTP","Copper"))
    for name in sorted(commit["marcos"]):
        if not name.endswith(".resultado.json"):continue
        data_ntp=json.loads(attachment_data[name.replace("/","__")])
        if not data_ntp.get("ntp"):continue
        story.append(p(name+" | consulta "+str(data_ntp.get("hora_consulta",{}).get("utc",""))))
        story.append(table([(x.get("servidor",""), ("Desvio externo - equipamento: "+str(x["offset_ms"])+" ms; RTT "+str(x.get("rtt_ms","não registrado"))+" ms; recebido "+str(x.get("recebido_utc","não registrado")) if "offset_ms" in x else "Sem resposta válida: "+str(x.get("erro","não informado")))) for x in data_ntp["ntp"]]))
    story.extend([p("Formalização digital","Copper"),table([("Signatário do compromisso",editorial.signer_name(cert)),("Emissor",cert.get("issuer","Não informado")),("Número de série",cert.get("serial","Não informado")),("Impressão digital",cert.get("thumbprint","Não informado")),("Assinatura do compromisso","Conferida criptograficamente"),("Cadeia do certificado","Válida na consulta Windows" if cert.get("cadeia_windows") else "Não confirmada: "+str(cert.get("status"))),("Assinatura do PDF","Incorporada no campo de assinatura na publicação; consultar o validador de PDF.")]),p("Proveniência e arquivos incorporados","Copper")])
    for name,h in env.get("codigo_sha256",{}).items():story.append(p(name+" - "+h))
    for e in events:
        d=e["dados"]
        if "arquivo" in d:story.append(p(f'{d["arquivo"]} | {d["bytes"]} bytes | SHA-256 {d["sha256"]}'+(f' | duração {duration_seconds(d["duracao_s"])}' if "duracao_s" in d else "")+(f" | dimensões {d.get('dimensoes_px')} | região {d.get('regiao_px') or 'não aplicável'} | método {d.get('metodo','não registrado')}" if e["tipo"]=="captura" else "")))
    story.append(p("Conferência independente","Copper"))
    for title,url in (executive or {}).get("links",[]):
        story.append(Paragraph('<link href="'+escape(url)+'" color="#18354c">'+escape(title)+'</link> — '+escape(url),styles["Audit"]))
    story.extend([p("Assinatura PDF: use ITI VALIDAR com o arquivo digital original, se certificado ICP-Brasil. O QR Code leva ao site institucional, não constitui resultado de validação."),
        p("FreeTSA: na seção Online Signature > Verify, selecione o par requisicao.tsq e resposta.tsr correspondente nos anexos. Para conferir o vínculo com o compromisso, calcule seu SHA-256 e compare com o imprint da solicitação; alternativamente execute OpenSSL ts -verify com -queryfile e com -digest, usando os certificados fixados, conforme instruções do provedor."),
        p("O carimbo externo comprova a existência do compromisso até o genTime informado, não autentica a origem remota. O horário local é uma referência registrada pelo equipamento; NTP é comparação do relógio, não carimbo autenticado. O serviço FreeTSA não é ICP-Brasil. O comprovante do PDF assinado é emitido posteriormente e permanece externo na auditoria.")])
    if executive and any("opentimestamps.org" in url for _,url in executive["links"]):
        story.append(p("OpenTimestamps: extraia o compromisso e o .ots correspondente e use o verificador oficial. Se já conferido, os links dos exploradores permitem consultar o bloco, mas não substituem a verificação do comprovante. A confirmação por duas fontes públicas não equivale à validação de consenso por nó Bitcoin próprio."))
    if "FreeTSA-CRL-consulta.json" in attachment_data:
        c=json.loads(attachment_data["FreeTSA-CRL-consulta.json"])
        story.extend([p("Consulta de revogação FreeTSA","Copper"),p((executive or {}).get("crl_text","Consulte o comprovante anexo.")+" | "+str(c.get("consulta_utc",""))),p("A CRL assinada é conferida na data registrada de consulta, não constitui prova retroativa nem comprovação de revogação atual em verificações futuras.")])
    if "FreeTSA-OCSP-consulta.json" in attachment_data:
        c=json.loads(attachment_data["FreeTSA-OCSP-consulta.json"]);story.extend([p("Consulta complementar OCSP do certificado FreeTSA","Copper"),p(ocsp_explanation(c)),p("Dados técnicos em FreeTSA-OCSP-consulta.json. Esta consulta não avalia o certificado pessoal.")])
    story.append(p("Os arquivos de captura incorporados são cópias byte a byte; o manifesto permite verificar também os originais externos. Vídeo permanece no dossiê."))
    names=set(attachment_data)|{"Compromisso-coleta.json.p7s"}
    if html_path:names.add("Relatorio-consulta.html")
    story.extend([p("Índice de anexos do PDF","Copper"),table([(str(i),n) for i,n in enumerate(sorted(names),1)])])
    append_remote(story,events,attachment_data,p)
    appendix=io.BytesIO()
    def footer(c,doc):
        w,h=A4;c.setStrokeColor(colors.HexColor("#a66a42"));c.line(42,38,w-42,38);c.setFont("Helvetica",8);c.drawString(42,26,root.name);c.drawRightString(w-42,26,"Validação "+str(doc.page))
    SimpleDocTemplate(appendix,pagesize=A4,leftMargin=42,rightMargin=42,topMargin=40,bottomMargin=52).build(story,onFirstPage=footer,onLaterPages=footer)
    # Re-render the immutable journal and selected images, with actual final
    # verification status on the first page; original report remains unchanged.
    from reports import publish, temporal_fields
    from types import SimpleNamespace
    final_rows=[(k,v) for k,v in temporal_fields(root,events) if k.startswith("Referência")]
    a=results.get("Finalizacao/Compromisso-coleta.json",{})
    final_rows.extend([("Integridade SHA-256","Conferida: arquivos e cadeia de eventos"),
         ("Modalidade da emissão","Imediata — FreeTSA" if mode=="imediato" else "Complementar — Bitcoin"),
         ("FreeTSA",("RFC 3161 conferido | "+timing_text(collection_timing(root,a["rfc3161"]))+" | "+(executive["crl_text"] if executive else "revogação não consultada")) if a.get("rfc3161",{}).get("estado")==tsa.READY else "Sem comprovante conferido"),

         ("Versão de aquisição",env.get("versao_evidence","Não registrada")),("Versão de emissão",VERSION),
         ("Formalização digital","Compromisso assinado; assinatura incorporada ao PDF na publicação."),
         ("Certificado",editorial.signer_name(cert)),
         ("Verificação detalhada","Consulte as páginas de validação técnica e os anexos internos.")])
    if mode=="bitcoin" or a.get("sha256_ots"):final_rows.append(("Bitcoin (opcional)",label(a)))
    if executive:final_rows.append(("FreeTSA — revogação",executive["crl_text"]))
    with tempfile.TemporaryDirectory() as td:
        main=Path(td)/"principal.pdf"
        publish(SimpleNamespace(root=root,events=events,prev=head,check_registered=lambda:verify(root)),pdf_only=main,final_fields=final_rows,emission_mode=mode,executive=executive,html_path=html_path,html_base=html_path.parent if html_path else root.parent)
        writer=PdfWriter(clone_from=PdfReader(io.BytesIO(main.read_bytes())))
    writer.append(PdfReader(appendix))
    writer.add_metadata({"/Title":"Relatório de aquisição e preservação de evidências digitais",
                         "/Author":str(data.get("operador","Não informado")),
                         "/Creator":"Evidence "+VERSION,"/Producer":"Evidence "+VERSION,
                         "/Subject":"Sessão "+root.name,"/EvidenceSession":root.name,
                         "/EvidenceVersion":VERSION})
    if html_path:attachment_data["Relatorio-consulta.html"]=Path(html_path).read_bytes()
    for name,b in attachment_data.items():writer.add_attachment(name,b)
    writer.add_attachment("Compromisso-coleta.json.p7s",manifest_sig)
    with open(dest,"xb") as f:writer.write(f)
def finalize(root,thumb,online=True,mode="imediato"):
    import assinatura
    root=Path(root);folder=location(root);commitpath=prepare(root,False)
    if not thumb:raise ValueError("Selecione o certificado")
    if not online:raise ValueError("A emissão definitiva exige nova consulta externa")
    if mode not in ("imediato","bitcoin"):raise ValueError("Modo inválido")
    results=immediate_results(root) if mode=="imediato" else refresh(root,True,bitcoin=True)
    if mode=="imediato" and results[KEY].get("rfc3161",{}).get("estado")!=tsa.READY:
        raise ValueError("FreeTSA não conferido: "+str(results[KEY].get("rfc3161",{}).get("detalhe","sem comprovante")))
    if mode=="bitcoin" and results[KEY]["estado"]!=READY:raise ValueError("Compromisso integral ainda não conferido nas duas fontes com seis confirmações")
    lock=Lock(folder/".finalizacao.lock")
    try:
        commit=json.loads(commitpath.read_bytes());collection(root)
        # Freeze the exact inputs checked in this emission.
        attachments={n:(root/n).read_bytes() for n in ("Eventos.jsonl","Sessao.json","SHA256SUMS.txt")}
        for name,h in commit["marcos"].items():
            p=supplement(root)/name
            if hashfile(p)!=h:raise ValueError("Marco alterado")
            attachments[name.replace("/","__")]=p.read_bytes()
        attachments[commitpath.name]=commitpath.read_bytes()
        prior={}
        for p in targets(root):
            if p.name.endswith(".resultado.json"):continue
            k=p.relative_to(supplement(root)).as_posix();r=results[k]
            if p.suffix==".pdf":prior[k]=hashfile(p)
            if hashfile(p)!=r["sha256"]:raise ValueError("Compromisso alterado durante a consulta")
            proof=p.with_suffix(p.suffix+".ots")
            if proof.exists():
                if hashfile(proof)!=r.get("sha256_ots"):raise ValueError("Comprovante alterado durante a consulta")
                attachments[k.replace("/","__")+".ots"]=proof.read_bytes()
            t=r.get("rfc3161",{})
            if t.get("estado")==tsa.READY:
                parts=tsa.read_parts(p)
                if any(__import__("core").digest(b)!=t["comprovantes"][n] for n,b in parts.items()):raise ValueError("Comprovante RFC3161 alterado durante consulta")
                for n,b in parts.items():attachments[k.replace("/","__")+".rfc3161__"+n]=b
        attachments["Verificacao-blockchain.json"]=(canonical(results)+"\n").encode()
        events,_=parse_log(attachments["Eventos.jsonl"])
        from presentation import model
        _,selected,_=model(events)
        allowed={e["seq"] for x in selected for e in (x["event"],x["context"]) if e is not None}
        mapping,omitted=editorial.embed_images(root,events,attachments,allowed=allowed)
        import audit
        web_mapping,web_external=audit.embed_web(root,events,attachments)
        crl=None
        if results[KEY].get("rfc3161",{}).get("estado")==tsa.READY:
            crl,raw=tsa.consult_crl(tsa.read_parts(commitpath))
            if crl["estado"]=="revogado_na_crl":raise ValueError("Certificado FreeTSA consta como revogado na CRL consultada.")
            if raw is not None:attachments["FreeTSA-CRL.crl"]=raw
            attachments["FreeTSA-CRL-consulta.json"]=(canonical(crl)+"\n").encode()
            ocsp,raw_ocsp=tsa.consult_ocsp(tsa.read_parts(commitpath))
            if ocsp["estado"]=="revogado":raise ValueError("Certificado FreeTSA revogado na resposta OCSP conferida.")
            if raw_ocsp is not None:attachments["FreeTSA-OCSP-diagnostico.der" if ocsp["estado"]=="indisponivel" else "FreeTSA-OCSP.der"]=raw_ocsp
            attachments["FreeTSA-OCSP-consulta.json"]=(canonical(ocsp)+"\n").encode()

        attachments["Emissao-contexto.json"]=(canonical({"modo":mode,"versao_emissao":VERSION,"emissoes_anteriores":prior,"capturas_incorporadas":mapping,"capturas_externas":omitted,"web_incorporados":web_mapping,"web_externos":web_external})+"\n").encode()
        sig=assinatura.sign(attachments[commitpath.name],thumb)
        cert=assinatura.check(attachments[commitpath.name],sig)
        if not cert.get("assinatura_criptografica"):raise ValueError("Assinatura do compromisso não conferida")
        attachments["Certificado-consulta.json"]=(canonical(cert)+"\n").encode()
        emission=folder/("Emissao-"+uuid.uuid4().hex[:12]);emission.mkdir()
        out=outer(root) or root.parent
        name=editorial.new_package_name()
        while (out/name).exists():name=editorial.new_package_name()
        # Snapshot only certification material already checked, before the ZIP is hashed.
        certification={n:b for n,b in attachments.items() if n not in ("Eventos.jsonl","Sessao.json","SHA256SUMS.txt") and not n.startswith(("Captura-original-","Web-original-")) and n not in mapping.values() and n not in web_mapping.values()}
        certification["Compromisso-coleta.json.p7s"]=sig
        archive=export_zip(root,emission/name,certification=certification)
        package={"arquivo":name,"bytes":archive.stat().st_size,"sha256":hashfile(archive)}
        attachments["Pacote-evidencias.json"]=(canonical(package)+"\n").encode()
        unsigned=emission/"Relatorio-definitivo.pdf"
        html_path=emission/"Relatorio-consulta.html"
        executive=editorial.summary(events,results,cert,mapping,omitted,mode,crl)
        executive["package"]=package
        video=root/"Video"/"Gravacao-consolidada.mp4"
        if video.is_file():
            e=next((e for e in events if e["tipo"] in ("video_derivado","video_parcial") and e["dados"]["arquivo"]=="Video/Gravacao-consolidada.mp4"),None)
            if e is not None:
                label="no ZIP, parcial após interrupção" if e["tipo"]=="video_parcial" else "no ZIP"
                executive["video"]={"arquivo":f"Video/Gravacao-consolidada.mp4 ({label})","bytes":video.stat().st_size,"sha256":e["dados"]["sha256"],"duracao_s":e["dados"].get("duracao_s")}
            else:
                # Recovery proves the bytes found, not continuity or origin of the remux.
                executive["video"]={"arquivo":"Video/Gravacao-consolidada.mp4 (no ZIP; recuperado; derivação e continuidade não confirmadas)","bytes":video.stat().st_size,"sha256":hashfile(video),"duracao_s":None}
        build_pdf(root,unsigned,attachments,results,cert,sig,commit,mode,prior,executive,html_path)
        signed=assinatura.sign_pdf(unsigned,lambda b:assinatura.sign(b,thumb))
        a,b=assinatura.pdf_parts(signed);check=assinatura.check(a,b)
        if not check.get("assinatura_criptografica") or check.get("thumbprint")!=cert.get("thumbprint"):raise ValueError("Assinatura PDF não conferida ou certificado divergente")
        pdf=emission/"Relatorio-definitivo-assinado.pdf";write_new(pdf,signed)
        record(emission/"Emissao.json",{"modo":mode,"versao_emissao":VERSION,"emissoes_anteriores":prior,"pdf_sha256":hashfile(pdf),"compromisso_sha256":hashfile(commitpath),"assinatura":check,"data":now()})
        out=outer(root) or root.parent
        # The external signed PDF references this exact, already-closed ZIP.
        # Never insert the signed PDF into it or create another transport ZIP.
        put(out/name,source=archive,exact=True)
        target=put(out/"Relatorio-assinado.pdf",source=pdf)
        # Only retire exact presentation copies after successful signed publication.
        clean_verified_copies(root)
        # Publish before requesting detached stamps. Submission is bounded
        # and parallel; no wait for blockchain inclusion or confirmations.
        jobs={}
        if mode=="bitcoin":
            jobs["ots_pdf"]=lambda:ots("stamp",pdf)
            if not commitpath.with_suffix(".json.ots").exists():
                jobs["ots_coleta"]=lambda:ots("stamp",commitpath)
        if results[KEY].get("rfc3161",{}).get("estado")==tsa.READY:
            jobs["rfc3161_pdf"]=lambda:tsa.stamp(pdf)
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            pending={k:pool.submit(fn) for k,fn in jobs.items()}
            sent={}
            for k,job in pending.items():
                try:sent[k]=job.result()
                except Exception as e:sent[k]={"estado":"erro","detalhe":str(e)}
        record(emission/"Envio-PDF.json",{"hora":now(),"resultado":sent})
        return target
    finally:lock.close()
def after_collection(root,tsa_enabled,bitcoin,sign_requested,choose,run):
    """Offer the certificate in the UI thread after preserving the collection.
    Network and signing operations are delegated to the provided worker runner.
    Exceptions leave the immutable collection available for later completion.
    """
    if tsa_enabled or bitcoin:
        run(lambda:prepare(root,True,bitcoin=bitcoin,tsa_enabled=tsa_enabled))
    if tsa_enabled and sign_requested:
        thumb=choose()
        if not thumb:return {"estado":"adiado","pdf":None}
        return {"estado":"emitido","pdf":run(lambda:finalize(root,thumb,mode="imediato"))}
    return {"estado":"preservado","pdf":None}

def verify_pair(archive, package, manifest_bytes):
    import zipfile
    archive=Path(archive)
    if archive.stat().st_size!=package["bytes"] or hashfile(archive)!=package["sha256"]:raise ValueError("ZIP divergente do hash assinado no PDF")
    result=verify(archive)
    with zipfile.ZipFile(archive) as z:
        if z.read("SHA256SUMS.txt")!=manifest_bytes:raise ValueError("Manifesto ZIP divergente do PDF")
    return result
def verify_embedded(pdf,online=False,archive=None):
    import assinatura
    from pypdf import PdfReader
    from core import digest, safe
    pdf=Path(pdf);a,b=assinatura.pdf_parts(pdf.read_bytes());s=assinatura.check_portable(a,b)
    if not s.get("assinatura_criptografica"):raise ValueError("Assinatura PDF não válida")
    rd=PdfReader(pdf);at=rd.attachments
    def one(n):
        vals=at[n]
        if len(vals)!=1:raise ValueError("Anexo duplicado: "+n)
        return vals[0]
    commit=json.loads(one("Compromisso-coleta.json"))
    if digest(one("SHA256SUMS.txt"))!=commit["manifesto_sha256"]:raise ValueError("Manifesto incorporado divergente")
    ev,head=parse_log(one("Eventos.jsonl"))
    if head!=commit["hash_final_eventos"]:raise ValueError("Cadeia incorporada divergente")
    manifest={}
    import re
    for line in one("SHA256SUMS.txt").decode().splitlines():
        h,n=line.split("  ",1);safe(n)
        if n in manifest or not re.fullmatch("[0-9a-f]{64}",h):raise ValueError("Manifesto inválido")
        manifest[n]=h
    for n in ("Eventos.jsonl","Sessao.json"):
        if manifest.get(n)!=digest(one(n)):raise ValueError("Arquivo incorporado não corresponde ao manifesto")
    for e in ev:
        d=e["dados"]
        if "arquivo" in d and manifest.get(d["arquivo"])!=d["sha256"]:raise ValueError("Arquivo do evento não corresponde ao manifesto")
    for n,h in commit["marcos"].items():
        safe(n)
        raw=one(n.replace("/","__"))
        if digest(raw)!=h:raise ValueError("Anexo de marco divergente")
        if not n.endswith(".resultado.json"):
            m=json.loads(raw);seq=m["seq"]
            if m["sessao"]!=commit["sessao"] or not 1<=seq<=len(ev) or parse_log(b"\n".join(one("Eventos.jsonl").splitlines()[:seq]))[1]!=m["hash_evento"]:raise ValueError("Marco incorporado não vinculado à cadeia")
    signed=assinatura.check_portable(one("Compromisso-coleta.json"),one("Compromisso-coleta.json.p7s"))
    if not signed.get("assinatura_criptografica") or signed.get("thumbprint")!=s.get("thumbprint"):raise ValueError("Certificado do compromisso divergente")
    out={"assinatura":s,"assinatura_compromisso":signed,"manifesto_e_cadeia_incorporados":"conferidos", "arquivos_originais":"exigem cópias externas para conferência"}
    context=json.loads(one("Emissao-contexto.json")) if "Emissao-contexto.json" in at else {}
    import audit
    if "web_incorporados" in context or any(e["tipo"] in audit.WEB_KINDS for e in ev):
        out["web"]=audit.verify_web(ev,manifest,context,at,one)
    count=editorial.verify_images(at,manifest,context,one)
    out["capturas_originais_incorporadas_conferidas"]=count
    if "capturas_incorporadas" in context:
        actual={e["dados"]["arquivo"] for e in ev if e["tipo"]=="captura"}
        mapping=context["capturas_incorporadas"];external=context.get("capturas_externas",[])
        if set(mapping)&set(external) or set(mapping)|set(external)!=actual:raise ValueError("Inventário de capturas incompleto")
    known={KEY:digest(one("Compromisso-coleta.json")),**{k:h for k,h in commit["marcos"].items() if not k.endswith(".resultado.json")}}
    for k,h in context.get("emissoes_anteriores",{}).items():
        safe(k)
        if not re.fullmatch(r"Finalizacao/Emissao-[0-9a-f]{12}/Relatorio-definitivo-assinado.pdf",k) or not re.fullmatch("[0-9a-f]{64}",h):raise ValueError("Referência de emissão anterior inválida")
        known[k]=h
    verified={}
    expected=set()
    for k,h in known.items():
        prefix=k.replace("/","__")+".rfc3161__"
        if any(n.startswith(prefix) for n in at):
            verified[k]=tsa.verify_bytes(h,{n:one(prefix+n) for n in tsa.FILES})
            expected.update(prefix+n for n in tsa.FILES)
    if {n for n in at if ".rfc3161__" in n}!=expected:raise ValueError("Comprovante RFC3161 sem referência conhecida")
    if context.get("modo")=="imediato" and KEY not in verified:raise ValueError("Emissão imediata sem comprovante FreeTSA")
    if verified:out["rfc3161_comprovantes"]=verified
    if KEY in verified:out["rfc3161_coleta"]=verified[KEY]
    if "FreeTSA-CRL-consulta.json" in at:
        c=json.loads(one("FreeTSA-CRL-consulta.json"))
        if "FreeTSA-CRL.crl" in at:
            prefix=KEY.replace("/","__")+".rfc3161__"
            actual=tsa.verify_crl(one("FreeTSA-CRL.crl"),one(prefix+"raiz.pem"),one(prefix+"tsa.pem"),c["consulta_utc"])
            if not tsa.equivalent_crl(actual,c):raise ValueError("Consulta CRL divergente")
            out["freetsa_crl"]=actual
        elif c.get("estado")!="indisponivel":raise ValueError("CRL referenciada ausente")
        else:out["freetsa_crl"]=c
    if "FreeTSA-OCSP-consulta.json" in at:
        c=json.loads(one("FreeTSA-OCSP-consulta.json"))
        diagnostic="FreeTSA-OCSP-diagnostico.der"
        if diagnostic in at or "sha256_diagnostico" in c:
            if c["estado"]!="indisponivel" or diagnostic not in at or __import__('hashlib').sha256(one(diagnostic)).hexdigest()!=c.get("sha256_diagnostico"):
                raise ValueError("Diagnóstico OCSP divergente")
        if "FreeTSA-OCSP.der" in at:
            prefix=KEY.replace("/","__")+".rfc3161__"
            actual=tsa.verify_ocsp(one("FreeTSA-OCSP.der"),one(prefix+"raiz.pem"),one(prefix+"tsa.pem"),c["consulta_utc"])
            if actual!=c or actual["estado"]=="revogado":raise ValueError("Consulta OCSP divergente ou revogada")
            out["freetsa_ocsp"]=actual
        elif c.get("estado")!="indisponivel":raise ValueError("Comprovante OCSP ausente")
        else:out["freetsa_ocsp"]=c
    if "Pacote-evidencias.json" in at:
        package=json.loads(one("Pacote-evidencias.json"))
        if not editorial.valid_package_name(package.get("arquivo")) or not re.fullmatch("[0-9a-f]{64}",package.get("sha256","")) or not isinstance(package.get("bytes"),int) or package["bytes"]<=0:raise ValueError("Referência ZIP inválida")
        out["pacote_evidencias"]=package
        if archive is not None:out["arquivos_originais"]=verify_pair(archive,package,one("SHA256SUMS.txt"))
    elif archive is not None:raise ValueError("PDF anterior sem referência assinada ao ZIP")
    if online:
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"Compromisso-coleta.json";p.write_bytes(one(p.name));proof=p.with_suffix(".json.ots")
            if "Finalizacao__Compromisso-coleta.json.ots" in at:proof.write_bytes(one("Finalizacao__Compromisso-coleta.json.ots"))
            out["ancoragem_coleta"]=verify_proof(p,proof)
    return out
def verify_final(root,pdf,online=False):
    from pypdf import PdfReader
    root=Path(root);verify(root);pdf=Path(pdf)
    out=verify_embedded(pdf,online)
    at=PdfReader(pdf).attachments
    for n in ("Eventos.jsonl","Sessao.json","SHA256SUMS.txt"):
        if at[n]!=[(root/n).read_bytes()]:raise ValueError("Anexo divergente: "+n)
    commit=json.loads(at["Compromisso-coleta.json"][0])
    if any(commit.get(k)!=v for k,v in collection(root).items()):raise ValueError("Compromisso incorporado divergente")
    out["arquivos_originais"]="conferidos"
    if "Emissao-contexto.json" in at:
        context=json.loads(at["Emissao-contexto.json"][0])
        prior=context.get("emissoes_anteriores",{})
        for k,h in prior.items():
            old=supplement(root)/k
            if not old.is_file() or hashfile(old)!=h:raise ValueError("PDF anterior ausente ou divergente: "+k)
        if prior:out["emissoes_anteriores"]="Hashes das cópias anteriores conferidos no dossiê"
    for p in location(root).glob("Emissao-*/Relatorio-definitivo-assinado.pdf"):
        if hashfile(p)==hashfile(pdf):
            proof=p.with_suffix(".pdf.ots")
            out["rfc3161_pdf"]=tsa.verify(p)
            out["ancoragem_pdf"]=verify_proof(p,proof) if online else {"estado":"nao_consultado","comprovante_presente":proof.exists()}
            break
    return out
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("acao",choices=["preparar","atualizar","emitir","verificar","verificar-pdf"]);p.add_argument("pasta",type=Path);p.add_argument("--pdf",type=Path);p.add_argument("--zip",type=Path);p.add_argument("--online",action="store_true");p.add_argument("--bitcoin",action="store_true",help="Consultar/solicitar Bitcoin explicitamente");p.add_argument("--modo",choices=["imediato","bitcoin"],default="imediato");a=p.parse_args();root=original(a.pasta)
    if a.acao=="verificar-pdf":print(json.dumps(verify_embedded(a.pasta,a.online,a.zip),ensure_ascii=False,indent=2))
    elif a.acao=="preparar":print(prepare(root,a.online,bitcoin=a.bitcoin))
    elif a.acao=="atualizar":print(json.dumps(refresh(root,True,bitcoin=a.bitcoin),ensure_ascii=False,indent=2))
    elif a.acao=="emitir":
        import assinatura
        print(finalize(root,assinatura.choose(),mode=a.modo))
    else:print(json.dumps(verify_final(root,a.pdf,a.online),ensure_ascii=False,indent=2))
