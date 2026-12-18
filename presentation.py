"""Pure model for the editorial report; the evidence journal stays unchanged."""
from datetime import datetime
MODES={"prints":"Capturas de tela","video":"Gravação de vídeo","hibrido":"Sessão híbrida","web":"Captura de páginas web"}
def br(value):
    try:
        d=datetime.fromisoformat(value)
        offset=d.strftime("%z")
        return d.strftime("%d/%m/%Y às %Hh%Mmin%Ss")+(" (UTC"+offset[:3]+":"+offset[3:]+")" if offset else " (fuso não informado)")
    except (ValueError,TypeError):return str(value or "Não informado")
def acquisition(e):return e["dados"].get("captura",{}).get("local",e["local"])
def duration(ns):
    sec=max(0,round(ns/1e9));h,r=divmod(sec,3600);m,s=divmod(r,60)
    return (f"{h} h " if h else "")+f"{m} min {s:02d} s"
def captures(events):return [e for e in events if e["tipo"]=="captura" and e["dados"].get("papel")!="contexto"]
def model(events):
    main=captures(events); byseq={e["seq"]:e for e in events if e["tipo"]=="captura"}
    ordered=[{"event":e,"number":i,"context":byseq.get(e["dados"].get("contexto_seq")),"notes":[]} for i,e in enumerate(main,1)]
    notes_general=[]
    for e in events:
        if e["tipo"]!="observacao":continue
        d=e["dados"];scope=d.get("vinculo","sessao");target=None
        if scope=="ultima":target=next((x for x in ordered if x["event"]["seq"]==d.get("captura_seq") and x["event"]["seq"]<e["seq"]),None)
        elif scope=="proxima":target=next((x for x in ordered if x["event"]["seq"]>e["seq"]),None)
        text=d.get("texto","")
        note={"seq":e["seq"],"time":br(e["local"]),"text":text,"scope":scope}
        if target:target["notes"].append(note)
        else:
            if scope=="proxima":note["text"]=text+" [Próxima captura não realizada.]"
            elif scope=="ultima":note["text"]=text+" [Captura vinculada não localizada.]"
            notes_general.append(note)
    selection=next((e["dados"]["capturas_seq"] for e in reversed(events) if e["tipo"]=="selecao_relatorio"),None)
    ids={x["event"]["seq"] for x in ordered}
    if selection is not None and (not isinstance(selection,list) or any(x not in ids for x in selection)):raise ValueError("Seleção de relatório inválida")
    selected=[x for x in ordered if selection is None or x["event"]["seq"] in selection]
    return ordered,selected,notes_general


def tsa_timing(gen_time, reference):
    """Compare externally signed UTC with the locally recorded reference.
    The 60 s classification is descriptive, not proof of the local clock.
    """
    try:
        t=datetime.fromisoformat(gen_time);r=datetime.fromisoformat(reference)
        if t.tzinfo is None or r.tzinfo is None:raise ValueError("Fuso ausente")
        from datetime import timezone
        delta=(t-r).total_seconds()
        kind=("Horário externo anterior à referência local (conferir relógio)" if delta<0 else
              "Certificação próxima à referência local (até 60 s)" if delta<=60 else
              "Certificação posterior à referência local (mais de 60 s)")
        return {"utc":t.astimezone(timezone.utc).isoformat(timespec="milliseconds"),
                "local":t.astimezone(r.tzinfo).isoformat(timespec="milliseconds"),
                "intervalo_s":round(delta,3),"classificacao":kind}
    except (TypeError,ValueError,OverflowError):
        return {"utc":str(gen_time or ""),"local":"Não determinado","intervalo_s":None,"classificacao":"Intervalo indeterminado"}
