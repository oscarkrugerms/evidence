"""Independent checks for a signed report and its external media."""
import json, os, uuid, html, shutil
from datetime import datetime
from pathlib import Path
from core import digest, hashfile, parse_log, safe, canonical
WEB_KINDS={"web_remota","web_verificacao","web_certificado","web_importada","web_tls","web_http"}
MAX_EMBED=48*1024*1024

def clock_findings(events,threshold=2.0):
    rows=[]
    for a,b in zip(events,events[1:]):
        if a["epoca_monotonica"]!=b["epoca_monotonica"]:
            rows.append({"seq":b["seq"],"estado":"epoca_alterada"});continue
        try:
            local=(datetime.fromisoformat(b["utc"])-datetime.fromisoformat(a["utc"])).total_seconds()
            mono=(b["monotonico_ns"]-a["monotonico_ns"])/1e9
            delta=local-mono
            if mono<0 or abs(delta)>threshold:rows.append({"seq":b["seq"],"estado":"divergencia_relogio","delta_s":round(delta,3)})
        except (ValueError,TypeError,KeyError):rows.append({"seq":b.get("seq"),"estado":"relogio_indeterminado"})
    return rows

def web_rows(events):
    rows=[]
    for e in events:
        d=e["dados"];typ=e["tipo"]
        if typ not in WEB_KINDS|{"falha_web","web_aviso"}:continue
        fields=[str(d[k]) for k in ("url","arquivo","formato","estado","status","motivo") if k in d]
        if "timestamp_independente" in d:fields.append("Carimbo integral independente: "+("conferido" if d["timestamp_independente"] else "não conferido"))
        if typ=="web_verificacao":fields.append("Resultado registrado na consulta de aquisição; não substitui nova verificação.")
        if typ=="web_http":
            fields.append("Navegador local · URL final: "+d["url_final"] if d.get("url_final") else
                          "Navegador local" if "rolagem" in d else "Consulta HEAD local, independente da captura remota")
        if typ=="web_importada":fields.append("Somente o arquivo selecionado. Recursos externos não foram buscados.")
        if typ=="web_http" and isinstance(d.get("rolagem"),dict):
            scroll=d["rolagem"]
            fields.append("Rolagem: "+("fundo estável observado" if scroll.get("estado")=="fundo_estavel_observado" else "limite atingido")+f"; {scroll.get('passos',0)} passos; imagens pendentes ou com falha: {scroll.get('imagens_pendentes_ou_com_falha','não informado')}; completude não garantida.")
        if typ=="web_remota":fields.append("PDF produzido por serviço externo; preservado sem alteração. Renderização pode diferir da captura local.")
        if typ=="web_solicitada" and d.get("provedor"):fields.append("Provedor: "+d["provedor"])
        if typ in ("web_remota","web_importada"):fields.append("SHA-256 "+d["sha256"])
        rows.append((str(e["seq"]),typ," · ".join(fields)))
    return rows

def embed_web(root,events,attachments,limit=MAX_EMBED):
    root=Path(root);mapping={};external=[]
    for e in events:
        if e["tipo"] not in WEB_KINDS:continue
        d=e["dados"];n=safe(d["arquivo"]);p=root/n
        if p.is_symlink() or hashfile(p)!=d["sha256"]:raise ValueError("Web divergente: "+n)
        if p.stat().st_size>limit or e["tipo"]=="web_importada":external.append(n);continue
        raw=p.read_bytes()
        if len(raw)>limit or digest(raw)!=d["sha256"]:raise ValueError("Web divergente: "+n)
        label="Web-original-"+str(e["seq"]).zfill(6)+p.suffix.lower()
        mapping[n]=label;attachments[label]=raw;limit-=len(raw)
    return mapping,external

def verify_web(events,manifest,context,attachments,one):
    import web_evidence as web
    mapping=context.get("web_incorporados",{});external=context.get("web_externos",[])
    expected={e["dados"]["arquivo"] for e in events if e["tipo"] in WEB_KINDS}
    if not expected and not mapping and not external:return []
    if set(mapping)&set(external) or set(mapping)|set(external)!=expected or len(set(mapping.values()))!=len(mapping):
        raise ValueError("Inventário web incompleto")
    if {n for n in attachments if n.startswith("Web-original-")}!=set(mapping.values()):raise ValueError("Anexo web sem referência")
    def read(n):
        if n not in mapping:return None
        data=one(mapping[n])
        if digest(data)!=manifest.get(n):raise ValueError("Hash web divergente: "+n)
        return data
    for n in mapping:read(n)
    results=[]
    for e in events:
        if e["tipo"]!="web_remota":continue
        d=e["dados"];raw=read(d["arquivo"]);certs={}
        for c in events:
            if c["tipo"]=="web_certificado" and c["dados"].get("referencia_seq")==e["seq"]:
                certs[c["dados"]["papel"]]=read(c["dados"]["arquivo"])
        result=web.verify_remote(raw,certs.get("raiz.pem"),certs.get("tsa.pem")) if raw else {"estado":"original_externo_necessario"}
        results.append({"seq":e["seq"],"arquivo":d["arquivo"],**result})
    return results

def verify_all(pdf,archive=None,mp4=None,online=False):
    from finalizacao import verify_embedded
    from pypdf import PdfReader
    result=verify_embedded(pdf,online,archive)
    result["verificacao_utc"]=__import__("core").now()["utc"]
    at=PdfReader(pdf).attachments
    manifest={}
    for line in at["SHA256SUMS.txt"][0].decode().splitlines():
        h,n=line.split("  ",1);manifest[safe(n)]=h
    ev,_=parse_log(at["Eventos.jsonl"][0])
    result["inconsistencias_temporais"]=clock_findings(ev)
    if archive and result.get("web"):
        import zipfile,web_evidence as web
        with zipfile.ZipFile(archive) as z:
            for e in ev:
                if e["tipo"]!="web_remota":continue
                name=e["dados"]["arquivo"];info=z.getinfo(name)
                if info.file_size>web.MAX_PDF:raise ValueError("PDF remoto excessivo")
                raw=z.read(name);certs={}
                for c in ev:
                    if c["tipo"]=="web_certificado" and c["dados"].get("referencia_seq")==e["seq"]:
                        n=c["dados"]["arquivo"]
                        if z.getinfo(n).file_size>262144:raise ValueError("Certificado remoto excessivo")
                        certs[c["dados"]["papel"]]=z.read(n)
                result.setdefault("web_via_zip",[]).append({"seq":e["seq"],**web.verify_remote(raw,certs.get("raiz.pem"),certs.get("tsa.pem"))})
    expected=manifest.get("Video/Gravacao-consolidada.mp4")
    if mp4:
        if not expected or hashfile(mp4)!=expected:raise ValueError("MP4 não corresponde ao manifesto assinado")
        result["mp4"]="SHA-256 conferido com manifesto assinado"
    elif expected and archive:result["mp4"]="SHA-256 do MP4 interno ao ZIP conferido com manifesto assinado"
    elif expected:result["mp4"]="Arquivo MP4 não selecionado para conferência"
    else:result["mp4"]="Não consta MP4 no manifesto"
    return result

def export_verification(result,directory):
    from core import now
    p=Path(directory)/("Verificacao-"+uuid.uuid4().hex[:12]+".html")
    text=html.escape(json.dumps(result,ensure_ascii=False,indent=2))
    body='<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Evidence | Verificação independente</title><style>body{font:15px/1.5 Arial;color:#18354c;margin:40px}h1{border-bottom:3px solid #a66a42;padding-bottom:12px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:12px/1.5 monospace} @media print{body{margin:0}} @page{size:A4;margin:15mm}</style><h1>Evidence — Verificação independente</h1><p>Consulta '+html.escape(now()["utc"])+' UTC. Registro da verificação, sem assinatura própria.</p><pre>'+text+'</pre></html>'
    with p.open("x",encoding="utf-8") as f:f.write(body)
    return p


def verification_summary(result):
    if "verificacao_local" in result:
        local=result["verificacao_local"]
        if isinstance(local,dict):
            # Legacy transport ZIPs contain a signed PDF and its media;
            # preserve their individual verification results and scope.
            return verification_summary(local)
        # core.verify / organized.verify_presentation return a scoped,
        # human-readable result, not a signature-validation result.
        return ("Conferência local de integridade: "+str(local)
                +"\nAssinatura criptográfica: não conferida nesta modalidade."
                +"\nCertificação temporal externa: não conferida nesta modalidade.")
    rows=["Assinatura criptográfica: "+("conferida" if result.get("assinatura",{}).get("assinatura_criptografica") else "não conferida"),
          "Manifesto e cadeia: "+str(result.get("manifesto_e_cadeia_incorporados","não conferidos")),
          "Originais: "+str(result.get("arquivos_originais","não conferidos")),
          "MP4: "+str(result.get("mp4","não conferido")),
          "RFC 3161 coleta: "+str(result.get("rfc3161_coleta",{}).get("estado","não conferido")),
          "Confiança ICP-Brasil/revogação do certificado pessoal: consulte ITI VALIDAR e o resultado técnico."]
    if result.get("dossie_transporte"):rows.append(str(result["dossie_transporte"]))
    return "\n".join(rows)

def export_verification_pdf(result,directory):
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.pagesizes import A4
    import io
    styles=getSampleStyleSheet();buf=io.BytesIO()
    story=[Paragraph("Evidence — Verificação independente",styles["Title"]),
           Paragraph("Resultado de conferência; este relatório não possui assinatura própria.",styles["Normal"]),Spacer(1,12)]
    for line in verification_summary(result).splitlines():story.append(Paragraph(html.escape(line),styles["BodyText"]))
    story.append(Paragraph("Detalhes técnicos",styles["Heading2"]))
    for line in json.dumps(result,ensure_ascii=False,indent=2).splitlines():
        story.append(Paragraph(html.escape(line),styles["BodyText"]))
    SimpleDocTemplate(buf,pagesize=A4).build(story)
    p=Path(directory)/("Verificacao-"+uuid.uuid4().hex[:12]+".pdf")
    with p.open("xb") as f:f.write(buf.getvalue())
    return p
