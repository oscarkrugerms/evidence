"""Editorial report. Only derived views are selected; original media never change."""
import html, json, shutil, statistics
from pathlib import Path
from xml.sax.saxutils import escape
from core import VERSION, LIMIT, atomic, manifest, verify
from presentation import model, br, acquisition, duration, MODES
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer, Image, PageBreak, NextPageTemplate, Table, TableStyle
from PIL import Image as PILImage
from editorial import narrative
from audit import web_rows, clock_findings
NAVY="#18354c";COPPER="#a66a42"
LABELS={"web_solicitada":"Solicitação de captura web","captura_cancelada":"Captura cancelada pelo operador","web_remota":"PDF remoto preservado","web_certificado":"Certificado externo preservado","web_verificacao":"Verificação de PDF remoto","web_importada":"Arquivo web importado","web_tls":"Certificado TLS observado","web_http":"Metadados HTTP observados","falha_web":"Falha na captura web","web_aviso":"Ocorrência web","inicio":"Início da sessão","captura":"Captura direta","gravacao_solicitada":"Gravação solicitada","gravacao_processo_iniciado":"Processo de gravação iniciado",
"segmento_video":"Segmento de vídeo preservado","gravacao_encerrada":"Gravação encerrada","encerramento":"Encerramento administrativo",
"encerramento_recuperado":"Encerramento por recuperação","interrupcao":"Interrupção","falha_gravacao":"Falha de gravação","observacao":"Observação do operador",
"artefato_recuperado":"Artefato recuperado","diario_parcial":"Diário parcial preservado","falha_captura":"Falha/cancelamento de captura",
"fim_coleta":"Fim da coleta","selecao_relatorio":"Seleção de registros no relatório","video_parcial":"MP4 parcial recuperado","video_derivado":"MP4 derivado dos segmentos","falha_mp4":"Falha na consolidação MP4","log_gravacao":"Log da gravação preservado","selagem_planejada":"Opções de selagem registradas"}
def duration_seconds(value):
    import math
    try:
        n=float(value)
        if math.isfinite(n) and n>=0:return f"{n:.2f} s".replace(".",",")
    except (ValueError,TypeError,OverflowError):pass
    return "não informada"

def clock_text(item):
    text={"epoca_alterada":"O contador de tempo reiniciou. Não é possível medir o intervalo entre os registros por esse contador.",
          "divergencia_relogio":f"Diferença entre o relógio local e o contador de tempo ({item.get('delta_s')} s)."}
    return f"Evento {item['seq']} — "+text.get(item["estado"],"Comparação de horários inconclusiva.")

def description(e,labels):
    d=e["dados"];typ=e["tipo"]
    if typ.startswith("web_") or typ=="falha_web":return " · ".join(str(d[k]) for k in ("url","arquivo","estado","motivo") if k in d)
    if typ=="inicio":return MODES.get(d.get("modo"),d.get("modo",""))
    if typ=="captura":return labels.get(e["seq"],"Tela integral de contexto")+" — aquisição: "+br(acquisition(e))+(" — "+d["url"]+(" — destino: "+d["url_final"] if d.get("url_final",d["url"])!=d["url"] else "") if d.get("origem")=="web_local" else "")+(" — "+d["aviso_http"] if d.get("aviso_http") else "")
    if typ=="selecao_relatorio":return ", ".join(labels.get(i,str(i)) for i in d["capturas_seq"]) or "Sem imagens destacadas (originais preservados)"
    if typ=="observacao":
        scope={"sessao":"Sessão","ultima":"Última captura","proxima":"Próxima captura"}.get(d.get("vinculo"),"Sessão")
        return scope+": "+d.get("texto","")
    return " · ".join([str(d[k]) for k in ("arquivo","motivo","observacao") if k in d]+(["Duração: "+duration_seconds(d["duracao_s"])] if "duracao_s" in d else [])+(["Leitura FFprobe: "+("conferida" if d["legivel_ffprobe"] else "não conferida")] if "legivel_ffprobe" in d else []))
def temporal_fields(root,events):
    marks=root.with_name(root.name+"-Integridade")/"Marcos"
    rows=[];receipts=0;attempts=0;tsa_ok=0;tsa_attempts=0
    for path in sorted(marks.glob("*.resultado.json")):
        try:
            data=json.loads(path.read_bytes())
            ntps=data.get("ntp",[])
            offsets=[float(x["offset_ms"]) for x in ntps if "offset_ms" in x]
            kind="Início" if "-inicio-" in path.name else "Fim" if "-fim-" in path.name else "Marco intermediário"
            if ntps:
                value=f"{len(offsets)}/{len(ntps)} servidor(es) responderam"
                if offsets:
                    offset=statistics.median(offsets)
                    value+=f"; diferença mediana (externo − computador): {offset/1000:+.3f} s"
                rows.append(("Referência NTP — "+kind,value))
            if "rfc3161" in data:
                tsa_attempts+=1
                if data["rfc3161"].get("estado")=="verificado_rfc3161":tsa_ok+=1
            if data.get("ots",{}).get("estado")!="desativado":
                attempts+=1
                target=path.with_name(path.name.replace(".resultado.json",".json.ots"))
                if data.get("ots",{}).get("estado")=="solicitado_nao_verificado" and target.is_file():receipts+=1
        except (ValueError,OSError,KeyError,TypeError):
            rows.append(("Referência temporal","Registro auxiliar indisponível ou inválido."))
    if not rows:rows.append(("Referência de horário","Sem respostas externas registradas nesta coleta."))
    if tsa_attempts:rows.append(("FreeTSA durante a coleta",f"{tsa_ok}/{tsa_attempts} comprovante(s) conferidos na consulta; {tsa_attempts-tsa_ok} sem confirmação nesta etapa. Verificação independente na emissão."))
    if attempts:rows.append(("OpenTimestamps durante a coleta",f"{receipts}/{attempts} comprovante(s) recebido(s); confirmação blockchain independente não verificada."))
    else:rows.append(("OpenTimestamps durante a coleta","Sem solicitações registradas."))
    plan=next((e["dados"] for e in reversed(events) if e["tipo"]=="selagem_planejada"),{})
    rows.append(("Assinatura digital","Solicitada; confira a assinatura incorporada ao PDF e o manifesto complementar." if plan.get("assinatura") else "Não solicitada neste encerramento; selagem posterior possível."))
    rows.append(("Selo final","Consulte a seção de finalização, quando emitida, para os resultados das verificações posteriores à coleta."))
    return rows
def publish(s, pdf_only=None, final_fields=None, emission_mode=None, executive=None, html_path=None, html_base=None):
    s.check_registered()
    if s.events[-1]["tipo"] not in ("encerramento","encerramento_recuperado"):raise RuntimeError("Sessão ainda aberta")
    root=s.root; start=s.events[0];end=s.events[-1];d=start["dados"]
    stop=next((e for e in reversed(s.events) if e["tipo"]=="fim_coleta"),end)
    images,selected,general=model(s.events)
    videos=[e for e in s.events if e["tipo"]=="segmento_video"]
    derived=[e for e in s.events if e["tipo"] in ("video_derivado","video_parcial")]
    contexts=[e for e in s.events if e["tipo"]=="captura" and e["dados"].get("papel")=="contexto"]
    warnings=[e for e in s.events if e["tipo"] in ("interrupcao","falha_gravacao","falha_captura","artefato_recuperado","diario_parcial","falha_mp4","falha_web","web_aviso") or e["tipo"]=="segmento_video" and not e["dados"].get("legivel_ffprobe")]
    labels={x["event"]["seq"]:f'Captura {x["number"]:02d}' for x in images}
    labels.update({x["context"]["seq"]:f'Contexto da captura {x["number"]:02d}' for x in images if x["context"]})
    selected_ids={x["event"]["seq"] for x in selected}
    note_targets={n["seq"]:labels[x["event"]["seq"]] for x in images for n in x["notes"]}
    dur=duration(stop["monotonico_ns"]-start["monotonico_ns"]) if start["epoca_monotonica"]==stop["epoca_monotonica"] else "Indeterminada (interrupção)"
    state="Recuperada após interrupção" if end["tipo"]=="encerramento_recuperado" else "Encerrada com ocorrências" if warnings else "Coleta encerrada sem ocorrências de aquisição registradas"
    fields=[("Identificador",root.name),("Responsável pela coleta",d["operador"]),("Caso / processo",d["caso"] or "Não informado"),("Finalidade",d["finalidade"] or "Não informada"),
            ("Modalidade",MODES.get(d["modo"],d["modo"])),("Início",br(start["local"])),("Recuperação concluída (fim da coleta desconhecido)" if stop["tipo"]=="encerramento_recuperado" else "Fim da coleta",br(stop["local"])),
            ("Duração registrada",dur),("Estado",state)]
    def count(n,one,many):return f"{n} "+(one if n==1 else many)
    regions=sum(bool(x['event']['dados'].get('regiao_px')) for x in images)
    summary=", ".join((count(len(images),"captura principal","capturas principais")+" ("+count(regions,"região","regiões")+")",count(len(contexts),"imagem de contexto","imagens de contexto"),count(len(videos),"segmento de vídeo","segmentos de vídeo"),count(len(warnings),"ocorrência de aquisição","ocorrências de aquisição")))+"."
    web=web_rows(s.events);clock=clock_findings(s.events)
    if any(e["tipo"]=="video_parcial" for e in derived):
        summary+=" Vídeo parcial. A continuidade após a interrupção não foi confirmada."
    if web:summary+=f" {sum(e['tipo'] in ('web_remota','web_importada') or (e['tipo']=='captura' and e['dados'].get('origem')=='web_local') for e in s.events)} registro(s) web preservado(s)."
    selection=f"{len(selected)} de {len(images)} "+("captura principal destacada." if len(images)==1 and len(selected)==1 else "capturas principais destacadas.")+" Todos os originais e observações continuam disponíveis no dossiê integral."
    lim=LIMIT+" Horários do diário são os registrados pelo equipamento; consultas NTP não são carimbos de tempo autenticados. O vídeo, quando produzido, não possui áudio."
    time_fields=final_fields if final_fields is not None else temporal_fields(root,s.events)
    E=lambda x:html.escape(str(x))
    def detail(e):
        desc=description(e,labels)
        if e["seq"] in note_targets:desc=note_targets[e["seq"]]+": "+e["dados"].get("texto","")
        return desc
    def metadata(x):
        e=x["event"];dd=e["dados"];dim=dd.get("dimensoes_px")
        label="Região selecionada" if dd.get("regiao_px") else "Tela integral"
        if dd.get("origem")=="web_local":
            label=dd.get("aviso_http") or "Página web integral (modo de captura local) · Completude não garantida."
        return label+" · "+(" × ".join(map(str,dim))+" px · " if dim else "")+br(acquisition(e))
    def note_text(n):return f'Observação declarada ({n["time"]}): {n["text"]}'
    h=['''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Relatório de coleta</title><style>
h2,h3{break-after:avoid;page-break-after:avoid}
    *{box-sizing:border-box}body{font:15px/1.55 'Segoe UI',Arial,sans-serif;color:#18354c;background:#edf1f4;margin:0}
    main{max-width:960px;margin:26px auto;background:white;padding:42px}header{background:#18354c;color:white;border-top:5px solid #a66a42;padding:25px 30px}h1{font-size:27px;line-height:1.2;margin:0}header p{margin-bottom:0;color:#dce7ef}
    h2{font-size:19px;border-bottom:1px solid #a66a42;padding-bottom:7px;margin-top:28px}h3{font-size:16px}
    .summary{background:#f3f6f8;border-left:4px solid #a66a42;padding:16px;margin-top:20px}dl{display:grid;grid-template-columns:175px 1fr;gap:8px 16px}dt{font-weight:600}dd{margin:0;overflow-wrap:anywhere;white-space:pre-wrap}
    table{border-collapse:collapse;width:100%;font-size:12px;table-layout:fixed}td,th{padding:8px;border-bottom:1px solid #d9e0e5;text-align:left;vertical-align:top;overflow-wrap:anywhere;white-space:pre-wrap}th{background:#18354c;color:white}
    figure{margin:20px 0;break-inside:avoid}img{max-width:100%;max-height:680px;object-fit:contain;border:1px solid #d9e0e5}figcaption{font-size:13px}.note{background:#fbf3eb;padding:10px;border-left:3px solid #a66a42;white-space:pre-wrap}.fine{font-size:12px;color:#516575;overflow-wrap:anywhere}a{color:#18354c}
    @page{size:A4;margin:14mm}@page wide{size:A4 landscape;margin:12mm}@media print{body{background:white}main{margin:0;padding:0;max-width:none}header{print-color-adjust:exact}thead{display:table-header-group}figure.wide{page:wide;break-before:page}.capture{break-before:page}.capture img{max-height:175mm}.wide img{max-height:135mm}tr{break-inside:avoid}}
    </style><main>''',f'<header><h1>{E("Relatório de aquisição e preservação de evidências digitais" if executive else "Relatório de coleta de evidências digitais")}</h1><p>Evidence {VERSION}{E(" | Cópia de consulta da emissão assinada" if executive else " | Registro de coleta")}</p></header><div class="summary"><strong>{E(state)}</strong><br>{E(summary)}<br>{E(selection)}</div><h2>{E("1. Identificação da coleta" if executive else "Identificação e finalidade")}</h2><dl>']
    for k,v in fields:h.append(f'<dt>{E(k)}</dt><dd>{E(v)}</dd>')
    h.append('</dl>')
    if web:
        h.append('<h2>Preservação web</h2><p>Resultados observados na aquisição; arquivos originais no dossiê.</p><ul>')
        for seq,kind,value in web:h.append(f'<li>{E(seq)} — {E(LABELS.get(kind,kind))}: {E(value)}</li>')
        h.append('</ul>')
    if clock:h.append('<h2>Consistência do relógio</h2><p>'+E(" ".join(map(clock_text,clock)))+'</p>')
    if not executive:
        h.append('<h2>Integridade e referência temporal</h2><dl>')
        for k,v in time_fields:h.append(f'<dt>{E(k)}</dt><dd>{E(v)}</dd>')
        h.append('</dl>')
    if executive:
        for obj in (executive.get("package"),executive.get("video")):
            if obj:
                h.append(f'<p><strong>{E(obj["arquivo"])}</strong> · {E(obj["bytes"])} bytes<br>SHA-256: {E(obj["sha256"])}'+(f' · Duração: {E(obj["duracao_s"])} s' if obj.get("duracao_s") else "")+'</p>')
        for title,body in narrative(executive,s.events,warnings,html=True):h.append(f'<h2>{E(title)}</h2><p>{E(body)}</p>')
        h.append('<h2>Resultado da preservação</h2><div class="summary"><strong>Integridade dos registros conferida por SHA-256</strong><br>'+E(f'{executive["eventos"]} eventos conferidos · {executive["tsa_ok"]}/{executive["tsa_total"]} compromissos com carimbo RFC 3161 conferido · {executive["incorporadas"]} capturas originais incorporadas ao PDF')+'</div>')
        if executive['bitcoin']:h.append('<p>OpenTimestamps / Bitcoin: compromisso final conferido em duas fontes públicas.</p>')
        h.append('<p>'+E('Signatário do compromisso: '+executive['signatario']+' · '+executive['crl_text'])+'</p>')
        h.append('<h2>Referências temporais externas</h2><table><tr><th>Marco</th><th>Horário local</th><th>UTC</th></tr>')
        for title,local,utc in executive["marcos"]:h.append(f'<tr><td>{E(title)}</td><td>{E(local)}</td><td>{E(utc)}</td></tr>')
        h.append('</table><h2>Conferência independente</h2>')
        for label,url in executive["links"]:h.append(f'<p><a href="{E(url)}">{E(label)}</a></p>')
        h.append('<p class="fine">Versão de consulta HTML; a assinatura digital e os comprovantes estão no PDF correspondente.</p>')
    if general:h.append('<h2>Observações gerais</h2>')
    for n in general:h.append(f'<p class="note">{E(note_text(n))}</p>')

    if selected:h.append('<h2>Registros visuais destacados</h2>')
    def html_image(e,title,meta):
        name=e["dados"]["arquivo"]
        with PILImage.open(root/name) as im:w,hh=im.size
        cls="capture wide" if w>hh else "capture"
        if html_path:
            from urllib.parse import quote
            import os
            name_url=quote(os.path.relpath(root/name,Path(html_base or Path(html_path).parent)).replace(os.sep,"/"))
        else:name_url=name
        return f'<figure class="{cls}"><h3>{E(title)}</h3><img src="{E(name_url)}" alt="{E(title)}"><figcaption>{E(meta)}<br>Arquivo: {E(name)}</figcaption></figure>'
    for x in selected:
        e=x["event"];h.append(html_image(e,labels[e["seq"]],metadata(x)))
        for n in x["notes"]:h.append(f'<p class="note">{E(note_text(n))}</p>')
        if x["context"]:h.append(html_image(x["context"],labels[x["context"]["seq"]],"Tela integral da mesma aquisição; recorte identificado no diário."))

    if videos or derived:h.append('<h2>Gravação de vídeo</h2>')
    for e in videos+derived:
        name=e["dados"]["arquivo"];link=name
        if html_path:
            from urllib.parse import quote
            import os
            link=quote(os.path.relpath(root/name,Path(html_base or Path(html_path).parent)).replace(os.sep,"/"))
        h.append(f'<p><a href="{E(link)}">{E(name)}</a> — {E(LABELS[e["tipo"]])}</p>')

    h.append('<h2>Anexo técnico — cronologia</h2><table><thead><tr><th style="width:27%">Horário do evento</th><th style="width:27%">Evento</th><th>Detalhes</th></tr></thead><tbody>')
    for e in s.events:h.append(f'<tr><td>{E(br(e["local"]))}</td><td>{E(LABELS.get(e["tipo"],e["tipo"]))}</td><td>{E(detail(e))}</td></tr>')
    h.append('</tbody></table><h2>Inventário de arquivos</h2><table><thead><tr><th>Arquivo / apresentação</th><th>SHA-256</th></tr></thead><tbody>')
    for e in s.events:
        dd=e["dados"]
        if "arquivo" not in dd:continue
        label=labels.get(e["seq"],LABELS.get(e["tipo"],e["tipo"]))
        if e["tipo"]=="captura" and dd.get("papel")!="contexto":label+=" — "+("destacada" if e["seq"] in selected_ids else "não destacada")
        h.append(f'<tr><td>{E(label)}<br>{E(dd["arquivo"])}</td><td class="fine">{E(dd["sha256"])}</td></tr>')
    h.append(f'</tbody></table><p class="fine">Hash final da cadeia: {E(s.prev)}</p><h2>Metodologia e verificação</h2><p>{E(lim if not executive else 'Os comprovantes técnicos e a assinatura digital integram o PDF correspondente.')}</p><p>Consulte Eventos.jsonl e SHA256SUMS.txt. O MP4, se produzido, é um derivado; os MKV originais permanecem preservados.</p></main></html>')
    if html_path:atomic(Path(html_path),"".join(h).encode())
    elif pdf_only is None:atomic(root/"Relatorio.html","".join(h).encode())
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Navy",fontName="Helvetica-Bold",fontSize=24,leading=29,textColor=colors.HexColor(NAVY),spaceAfter=12))
    styles.add(ParagraphStyle(name="Section",fontName="Helvetica-Bold",fontSize=13,leading=16,textColor=colors.HexColor(COPPER),spaceBefore=8,spaceAfter=5,keepWithNext=True))
    styles.add(ParagraphStyle(name="Small",fontName="Helvetica",fontSize=8.5,leading=11,textColor=colors.HexColor(NAVY),wordWrap="CJK"))
    styles.add(ParagraphStyle(name="Note",fontName="Helvetica",fontSize=10,leading=14,backColor=colors.HexColor("#fbf3eb"),borderPadding=8,spaceBefore=10,spaceAfter=10,wordWrap="CJK"))
    styles["BodyText"].fontSize=10;styles["BodyText"].leading=14;styles["BodyText"].wordWrap="CJK"
    def p(t,style="BodyText"):return Paragraph(escape(str(t)).replace("\n","<br/>"),styles[style])
    def table(rows,widths):
        t=Table(rows,colWidths=widths,repeatRows=1,hAlign="LEFT",splitByRow=1,splitInRow=1)
        t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#e5edf2")),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#f5f7f8")]),("VALIGN",(0,0),(-1,-1),"TOP"),("TOPPADDING",(0,0),(-1,-1),2),("BOTTOMPADDING",(0,0),(-1,-1),2)]))
        return t
    pw,ph=A4;lw,lh=landscape(A4);width=pw-84
    story=[p("Relatório de coleta de evidências digitais","Navy"),p("Evidence "+VERSION+(" | Emissão imediata — FreeTSA" if emission_mode=="imediato" else " | Emissão complementar — Bitcoin" if emission_mode=="bitcoin" else " | Emissão assinada" if final_fields is not None else " | Registro de coleta"),"Small"),Spacer(1,12),p(state,"Section"),p(summary),p(selection),p("Identificação e finalidade","Section"),
           table([[p("Campo","Small"),p("Registro","Small")]]+[[p(k,"Small"),p(v)] for k,v in fields],[145,width-145]),p("Integridade e referência temporal","Section"),table([[p("Campo","Small"),p("Registro","Small")]]+[[p(k,"Small"),p(v)] for k,v in time_fields],[145,width-145]), ]
    if executive:
        # Compact executive cover precedes the media; no conclusion is inferred
        # from missing or pending confirmations.
        from reportlab.graphics.barcode.qr import QrCodeWidget
        from reportlab.graphics.shapes import Drawing
        def qr(url):
            w=QrCodeWidget(url);x,y,X,Y=w.getBounds();d=Drawing(50,50,transform=[50/(X-x),0,0,50/(Y-y),0,0]);d.add(w);return d
        story=[p("Relatório de aquisição e preservação de evidências digitais","Navy"),p("Evidence "+VERSION+" | "+("Emissão imediata — FreeTSA" if emission_mode=="imediato" else "Emissão complementar — Bitcoin"),"Small"),
          p("Integridade dos registros conferida","Section"),p(state),
          table([[p("SHA-256","Small"),p("Eventos conferidos","Small"),p("Certificação temporal","Small")],
              [p("Arquivos e cadeia"),p(str(executive["eventos"])),p(f'{executive["tsa_ok"]}/{executive["tsa_total"]} compromissos RFC 3161 conferidos' if executive["tsa_ok"] else "Bitcoin conferido" if executive["bitcoin"] else "Sem carimbo externo conferido")]], [width/3]*3),
          p("1. Identificação da coleta","Section"),table([[p("Campo","Small"),p("Registro","Small")]]+[[p(k,"Small"),p(v)] for k,v in fields if k!="Estado"],[145,width-145])]
        hashes=[]
        for obj in (executive.get("package"),executive.get("video")):
            if obj:
                hashes.extend([p(obj["arquivo"]+" · "+str(obj["bytes"])+" bytes"+(" · "+str(obj["duracao_s"])+" s" if obj.get("duracao_s") else ""),"Small"),p("SHA-256: "+obj["sha256"],"Small")])
        story[5:5]=hashes
        for title,body in narrative(executive,s.events,warnings):story.extend([p(title,"Section"),p(body)])
        story.extend([p("Referências temporais e validação","Section"),p(f"{len(selected)} de {len(images)} capturas destacadas; {len(videos)} segmentos de vídeo; {len(warnings)} ocorrências."),
          p("Cadeia do certificado: "+("validada na consulta Windows" if executive["cadeia"] else "não confirmada nesta consulta; use ITI VALIDAR"),"Small"),
          *([p("FreeTSA: "+executive.get("crl_text","Revogação não consultada"),"Small")] if executive["tsa_ok"] else []),p("Capturas originais no PDF: "+str(executive["incorporadas"])+("; demais no dossiê: "+str(executive["externas"]) if executive["externas"] else ""),"Small"),
          p("Conferência independente","Section"),
          table([[qr(executive["links"][0][1]),p("ITI VALIDAR — acesse o endereço pelo QR Code e selecione o PDF digital assinado. O QR abre o portal institucional.\n"+executive["links"][0][1],"Small")]], [72,width-72])])
        if executive["marcos"]:
            story.extend([p("Linha do tempo certificada","Section"),table([[p("Marco","Small"),p("Horário local","Small"),p("UTC","Small")]]+[[p(k,"Small"),p(l,"Small"),p(u,"Small")] for k,l,u in executive["marcos"]],[115,(width-115)/2,(width-115)/2]),p("Os horários certificados referem-se aos compromissos; os horários de captura são registrados pelo equipamento.","Small")])
    if web:
        story.extend([p("Preservação web","Section"),p("Resultados registrados na aquisição; originais no dossiê. Consulte também o PDF remoto preservado.")])
        for seq,kind,value in web:story.append(p(seq+" — "+LABELS.get(kind,kind)+": "+value,"Small"))
    if clock:
        story.append(p("Consistência do relógio","Section"))
        for item in clock:story.append(p(clock_text(item),"Small"))
    if general:
        story.append(p("Observações gerais","Section"))
        for n in general:story.append(p(note_text(n),"Note"))
    def image_page(e,title,meta,notes):
        path=root/e["dados"]["arquivo"]
        with PILImage.open(path) as im:w,hh=im.size
        wide=w>hh;W,H=(lw,lh) if wide else (pw,ph)
        story.extend([NextPageTemplate("wide" if wide else "portrait"),PageBreak(),p(title,"Navy"),p(meta),p("Arquivo: "+e["dados"]["arquivo"],"Small"),Spacer(1,12)])
        scale=min((W-84)/w,(H-205)/hh)
        story.append(Image(str(path),width=w*scale,height=hh*scale))
        for n in notes:story.append(p(note_text(n),"Note"))
    if not executive:
        for x in selected:
            e=x["event"];image_page(e,labels[e["seq"]],metadata(x),x["notes"])
            if x["context"]:image_page(x["context"],labels[x["context"]["seq"]],"Tela integral da mesma aquisição. A região selecionada está identificada no diário.",[])
    if not executive:story.extend([NextPageTemplate("portrait"),PageBreak(),p("Anexo técnico","Navy")])
    story.append(p("Cronologia de eventos","Section"))
    for e in s.events:story.append(p(f'{e["seq"]:03d} | {br(e["local"])} | {LABELS.get(e["tipo"],e["tipo"])} | {detail(e)}',"Small"))
    story.append(p("Inventário e integridade","Section"))
    for e in s.events:
        if "arquivo" not in e["dados"]:continue
        dd=e["dados"];label=labels.get(e["seq"],LABELS.get(e["tipo"],e["tipo"]))
        if e["tipo"]=="captura" and dd.get("papel")!="contexto":label+=" — "+("destacada" if e["seq"] in selected_ids else "não destacada")
        story.extend([p(label+" · "+dd["arquivo"]),p("SHA-256: "+dd["sha256"],"Small"),Spacer(1,5)])
    story.extend([p("Hash final da cadeia: "+s.prev,"Small"),p("Metodologia e verificação","Section"),p(lim if not executive else "Os registros e os comprovantes técnicos são apresentados nas páginas de validação. A integridade é conferida em relação ao manifesto e aos compromissos."),p("Consulte Eventos.jsonl e SHA256SUMS.txt."+(" O MP4 é derivado dos segmentos MKV." if derived else ""))])
    if executive:
        for x in selected:
            e=x["event"];image_page(e,labels[e["seq"]],metadata(x),x["notes"])
            if x["context"]:image_page(x["context"],labels[x["context"]["seq"]],"Tela integral da mesma aquisição. A região selecionada está identificada no diário.",[])
    target=Path(pdf_only) if pdf_only is not None else root/"Relatorio.pdf"
    tmp=target.with_suffix(".pdf.tmp")
    def footer(c,doc):
        W,H=c._pagesize
        c.setStrokeColor(colors.HexColor(COPPER));c.line(42,H-29,W-42,H-29);c.line(42,38,W-42,38)
        c.setFont("Helvetica",8);c.setFillColor(colors.HexColor(NAVY));c.drawString(42,26,root.name);c.drawRightString(W-42,26,str(doc.page))
    doc=BaseDocTemplate(str(tmp),pagesize=A4,title="Relatório de aquisição e preservação de evidências digitais",author=str(d.get("operador","Não informado")),creator="Evidence "+VERSION,subject="Sessão "+root.name)
    for name,(W,H) in (("portrait",A4),("wide",landscape(A4))):
        doc.addPageTemplates(PageTemplate(id=name,frames=[Frame(42,52,W-84,H-100,leftPadding=0,rightPadding=0,topPadding=0,bottomPadding=0)],pagesize=(W,H),onPage=footer))
    doc.build(story);tmp.replace(target)
    if pdf_only is not None:return target
    atomic(root/"Sessao.json",json.dumps({"versao":VERSION,"inicio":start,"fim":end,"fim_coleta":stop,"hash_final_eventos":s.prev,"capturas_relatorio":sorted(selected_ids),"limitacoes":LIMIT,"referencias_temporais":dict(time_fields)},ensure_ascii=False,indent=2).encode())
    shutil.copyfile(Path(__file__).with_name("Verificar.ps1"),root/"Verificar.ps1")
    shutil.copyfile(Path(__file__).with_name("Verificar.sh"),root/"Verificar.sh")
    manifest(root);return verify(root)
